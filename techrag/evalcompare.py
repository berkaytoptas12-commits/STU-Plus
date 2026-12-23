"""Two evaluation reports side by side: what got better, what got worse, and what was different between the runs.

Only like is compared with like. A question counts when both reports hold it with the same expectation and neither run
failed on it; the rates of both sides are computed again over exactly these questions (a report's own summary covers
its whole set). What was left out is listed, never dropped silently.

A changed question is judged by its outcome: wrong < no answer < correct. A wrong answer is the worst outcome of this
application, so "no answer" that became wrong is a step back, and new wrong answers are counted on their own.

With few questions a difference is easily chance: ``p`` is the exact two-sided sign test over the questions that got
better or worse (how often a coin would split them at least this unevenly)."""

from __future__ import annotations

import hashlib
from dataclasses import fields, is_dataclass
from math import comb
from typing import Optional

from techrag import __version__
from techrag.evaluation import EvalResult, summarize

# ------------------------------------------------------------------------------ what a run was made with

_SECTIONS = ("llm", "answer", "retrieval", "reranker", "embedding", "vision")
# Where and how a server is reached, not what it answers - and never a key. (min_results_for_filter: not used.)
_NOT_RECORDED = {"api_key", "base_url", "timeout", "verify_ssl", "max_retries", "max_retry_wait", "concurrency",
                 "batch_size", "min_results_for_filter"}


def run_setup(engine) -> dict:
    """What can change an evaluation's result, saved with its report: the application version, the settings of
    answering and search (no server addresses, no keys) and the library's content."""
    settings: dict = {}
    for section in _SECTIONS:
        cfg = getattr(engine.cfg, section, None)
        if is_dataclass(cfg):
            settings.update({f"{section}.{f.name}": getattr(cfg, f.name) for f in fields(cfg)
                             if f.name not in _NOT_RECORDED})
    out = {"version": __version__, "settings": settings}
    try:
        docs = engine.store.documents()
        digest = hashlib.sha256("\n".join(sorted(f"{d.sha256}:{d.n_chunks}" for d in docs)).encode()).hexdigest()
        out["library"] = {"documents": len(docs), "chunks": sum(d.n_chunks or 0 for d in docs), "content": digest[:12]}
    except Exception:       # the report matters more than this note about it
        pass
    return out


# ------------------------------------------------------------------------------ comparison

# Metric -> the direction that is better; "" says something changed, not whether that is good.
METRICS = {
    "recall@1": "up", "recall@3": "up", "recall@5": "up", "recall@8": "up", "mrr": "up",
    "fact_accuracy_of_all_answerable": "up", "fact_accuracy_of_answered": "up",
    "wrong_answer_rate_of_all": "down", "wrong_answer_rate_of_answered": "down",
    "unnecessary_abstention_rate": "down", "correct_abstention_rate": "up",
    "clarification_rate": "up", "unexpected_clarification_rate": "down",
    "source_accuracy": "up", "page_accuracy": "up", "evidence_location_accuracy": "up",
    "answered_rate": "", "internal_verification_pass_rate": "", "avg_seconds": "down",
}
SLOWER = 0.1            # the average time counts as changed from a tenth on: servers are never equally busy
CHANCE = 0.05
WRONG, NO_ANSWER, CORRECT = 0, 1, 2


def _outcome(r: dict, retrieval_only: bool) -> Optional[int]:
    """How good a question's outcome is; None when it is not scored (the item expects nothing)."""
    if retrieval_only:
        return CORRECT if r.get("first_hit_rank") else WRONG
    if r.get("clarified"):
        return CORRECT if (r.get("expected") or {}).get("clarify") else NO_ANSWER
    if r.get("answerable") is False:
        return WRONG if r.get("answered") else CORRECT
    if r.get("correct"):
        return CORRECT
    if r.get("wrong"):
        return WRONG
    return None if r.get("answered") else NO_ANSWER


def _expectation(r: dict) -> dict:
    """What decides right or wrong; the note for the reader and the item's kind do not."""
    e = r.get("expected") or {}
    return {k: v for k, v in e.items() if k not in ("note", "kind") and v not in (None, "", [], False)}


def _by_question(report: dict) -> dict[tuple[str, str], dict]:
    return {(str(r.get("id")), " ".join(str(r.get("question", "")).split())): r for r in report.get("results") or []}


def _result(r: dict) -> EvalResult:
    names = {f.name for f in fields(EvalResult)}
    base = {"id": "", "question": "", "status": "", "answerable": True, "first_hit_rank": None}
    return EvalResult(**{**base, **{k: v for k, v in r.items() if k in names}})


def sign_test(better: int, worse: int) -> float:
    n = better + worse
    if not n:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(better, worse) + 1)) / 2 ** n)


def _metric(name: str, better: str, a: dict, b: dict) -> Optional[dict]:
    va, vb = a.get(name), b.get(name)
    if va is None and vb is None:
        return None
    change = ""
    if va is not None and vb is not None and va != vb:
        small = name == "avg_seconds" and abs(vb - va) < SLOWER * max(va, 0.01)
        if better and not small:
            change = "better" if (vb > va) == (better == "up") else "worse"
    return {"name": name, "a": va, "b": vb, "change": change,
            "counts": [a["counts"].get(name), b["counts"].get(name)]}


def _differences(a: dict, b: dict) -> list[dict]:
    """What the runs were made with, where it differs. A side that did not record a value (a report from before
    0.1.5) gives None for it, and only what both recorded is compared setting by setting."""
    sa, sb = a.get("setup") or {}, b.get("setup") or {}
    out = []

    def add(name, va, vb):
        if va != vb:
            out.append({"name": name, "a": va, "b": vb})
    add("version", sa.get("version"), sb.get("version"))
    ma, mb = a.get("model") or {}, b.get("model") or {}
    add("model", ma.get("name"), mb.get("name"))
    add("mode", ma.get("mode"), mb.get("mode"))
    if sa and sb:
        pa, pb = sa.get("settings") or {}, sb.get("settings") or {}
        for key in sorted(set(pa) & set(pb) - {"llm.model"}):    # a setting only one version knows is that version's
            add(key, pa[key], pb[key])
        la, lb = sa.get("library") or {}, sb.get("library") or {}
        if la and lb and la.get("content") != lb.get("content"):
            out.append({"name": "library", "a": [la.get("documents"), la.get("chunks")],
                        "b": [lb.get("documents"), lb.get("chunks")]})
    return out


def compare(a: dict, b: dict) -> dict:
    """``a``: the earlier run (before), ``b``: the later one (after)."""
    retrieval_only = bool(a.get("retrieval_only") or b.get("retrieval_only"))
    qa, qb = _by_question(a), _by_question(b)
    left_out: dict[str, list] = {"only_a": [k[0] for k in qa if k not in qb], "only_b": [k[0] for k in qb if k not in qa],
                                 "changed": [], "errors": []}
    pairs = []
    for key, ra in qa.items():
        rb = qb.get(key)
        if rb is None:
            continue
        known = ra.get("expected") and rb.get("expected")      # old reports did not keep what was expected
        if ra.get("answerable") != rb.get("answerable") or (known and _expectation(ra) != _expectation(rb)):
            left_out["changed"].append(key[0])
        elif ra.get("error") or rb.get("error"):
            left_out["errors"].append(key[0])
        else:
            pairs.append((ra, rb))
    questions, count = [], {"better": 0, "worse": 0, "same": 0}
    new_wrong = 0
    for ra, rb in pairs:
        oa, ob = _outcome(ra, retrieval_only), _outcome(rb, retrieval_only)
        change = "same" if oa is None or ob is None or oa == ob else ("better" if ob > oa else "worse")
        count[change] += 1
        wrong_now = not retrieval_only and ob == WRONG and oa != WRONG
        new_wrong += wrong_now
        questions.append({"id": ra.get("id"), "question": ra.get("question"), "change": change, "new_wrong": wrong_now,
                          "a": ra, "b": rb})
    order = {"worse": 0, "better": 1, "same": 2}
    questions.sort(key=lambda q: (order[q["change"]], not q["new_wrong"]))     # stable: the set's order within
    sums = [summarize([_result(p[i]) for p in pairs], retrieval_only) for i in (0, 1)]
    p = sign_test(count["better"], count["worse"])
    return {"a": _head(a), "b": _head(b), "retrieval_only": retrieval_only, "common": len(pairs), "left_out": left_out,
            **count, "new_wrong": new_wrong, "p": round(p, 4), "clear": p < CHANCE,
            "metrics": [m for name, up in METRICS.items() if pairs and (m := _metric(name, up, *sums))],
            "differences": _differences(a, b), "setup_known": bool(a.get("setup")) and bool(b.get("setup")),
            "questions": questions}


def _head(r: dict) -> dict:
    return {"timestamp": r.get("timestamp", ""), "set": r.get("set", ""), "model": r.get("model") or {},
            "version": (r.get("setup") or {}).get("version", ""), "retrieval_only": bool(r.get("retrieval_only"))}
