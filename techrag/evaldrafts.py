"""Evaluation questions drafted by the chat model from the library's own text, for an expert to check.

The automatic set (techrag.evallibrary) only asks for table values. What a standard requires, forbids or leaves open stands
in its sentences, and questions about these need a person who knows the subject. Writing 50 of them from nothing takes days;
judging a draft with the page open beside it takes a minute. So:

1. Passages with a rule in them are picked, spread over the documents, never the same one twice.
2. The model writes one question for a passage, the expected answer, the sentence it rests on and the words a right answer
   must contain. A draft is dropped unless the sentence stands word for word in the passage, the key words and every number
   of the expected answer stand in that sentence, and the question does not give the answer away.
3. The expert corrects, approves or rejects each one. Only approved questions are ever measured (``status:
   expert_verified``); a draft is a proposal and never counts.

Kept per user in the user data folder (eval_questions.json), never in the library; exported as YAML to be shared.
"""

from __future__ import annotations

import hashlib
import logging
import re
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

import yaml

from techrag.evallibrary import _document_names
from techrag.feedback import FeedbackStore, _lock
from techrag.geometry import norm_tokens
from techrag.ingest.metadata import AMENDING_TYPES
from techrag.ingest.quality import scrub
from techrag.llm import parse_json_object
from techrag.units import find_quantities

log = logging.getLogger("techrag.evaldrafts")

DRAFT, APPROVED, REJECTED = "draft", "expert_verified", "rejected"
MAX_DRAFTS = 100                # per run
TRIES = 3                       # passages looked at per wanted draft
_RULE = re.compile(r"\b(?:shall|must|should|may not|required|prohibited|not (?:allowed|permitted|supported)|only (?:if|when)|at least|"
                   r"defined as|is used to|optional|mandatory|supports?)\b", re.I)
_LIMITS = {"question": 600, "note": 1500, "keywords": 12}

PROMPT = """You write one examination question for engineers about a passage of a hardware standard. The answer must be a rule, a condition, a mode, a sequence or a definition that ONE sentence of the passage states.

Rules:
- "question": in Turkish, one sentence, understandable without seeing the passage: name the standard ("{name}") and the subject. Never write "this passage", "this section" or "according to the text". Do not give the answer away. Keep signal, register and parameter names in their original form.
- "answer": in Turkish, one short sentence, only what the sentence states.
- "quote": the sentence of the passage the answer rests on, copied word for word.
- "keywords": 1 to 3 words or values that a right answer in any language must contain, copied from the quote: numbers with their unit, signal, register, mode or parameter names. No ordinary words.
- When no sentence is suitable (a list of references, a table of contents, only table values, a figure's labels), give empty texts and an empty list.

Return ONLY JSON: {"question": "...", "answer": "...", "quote": "...", "keywords": ["..."]}"""

SCHEMA = {"type": "object", "properties": {"question": {"type": "string"}, "answer": {"type": "string"}, "quote": {"type": "string"},
                                           "keywords": {"type": "array", "items": {"type": "string"}, "maxItems": 3}},
          "required": ["question", "answer", "quote", "keywords"], "additionalProperties": False}


class QuestionStore(FeedbackStore):
    """The drafts and the approved questions; a passage that was used or gave nothing is remembered by its key."""

    def __init__(self, folder: Path):
        super().__init__(folder)
        self.path = Path(folder) / "eval_questions.json"

    def questions(self, status: Optional[str] = None) -> list[dict]:
        return [d for d in self.items() if d.get("question") and d.get("status") in ((status,) if status else (DRAFT, APPROVED))]

    def extend(self, new: list[dict]) -> None:
        with _lock:
            self._save(self._read() + new)

    def update(self, qid: str, change: dict) -> Optional[dict]:
        """An expert's decision or correction. A corrected question is what counts, not the model's wording."""
        with _lock:
            items = self._read()
            item = next((d for d in items if d.get("id") == qid and d.get("question")), None)
            if item is None:
                return None
            for k in ("question", "note"):
                if isinstance(change.get(k), str) and change[k].strip():
                    item[k] = " ".join(change[k].split())[:_LIMITS[k]]
            if isinstance(change.get("keywords"), list):
                item["keywords"] = _keywords(change["keywords"])
            if change.get("pages"):
                item["pages"] = sorted({int(p) for p in change["pages"] if int(p) > 0})[:10]
            if change.get("status") in (DRAFT, APPROVED):
                if change["status"] == APPROVED and not item.get("keywords"):
                    raise ValueError("keywords")
                item["status"] = change["status"]
                item["decided_at"] = _now()
            elif change.get("status") == REJECTED:      # only its key stays: the passage is not used again
                kept = {k: item[k] for k in ("id", "key") if k in item}
                item.clear()
                item.update(kept, status=REJECTED)
            self._save(items)
            return dict(item)

    def counts(self) -> dict:
        qs = self.questions()
        return {"approved": sum(d["status"] == APPROVED for d in qs), "drafts": sum(d["status"] == DRAFT for d in qs)}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _keywords(raw: list) -> list:
    """Each keyword a text, or a list of alternatives of which one is enough (as in the question files)."""
    out: list = []
    for k in raw[:_LIMITS["keywords"]]:
        alts = [" ".join(str(x).split())[:120] for x in (k if isinstance(k, list) else [k]) if str(x).strip()]
        if alts:
            out.append(alts if len(alts) > 1 else alts[0])
    return out


def _inside(part: str, whole: str) -> bool:
    a, b = norm_tokens(part), norm_tokens(whole)
    return bool(a) and any(b[i:i + len(a)] == a for i in range(len(b) - len(a) + 1))


def check(obj: Optional[dict], passage: str, name: str) -> tuple[Optional[dict], str]:
    """A usable draft, or why it is none. Everything that can be checked without understanding it is."""
    if not isinstance(obj, dict) or not all(isinstance(obj.get(k), str) for k in ("question", "answer", "quote")):
        return None, "form"
    question, answer, quote = (" ".join(obj[k].split()) for k in ("question", "answer", "quote"))
    if not (question and answer and quote):
        return None, "nothing suitable"
    if len(norm_tokens(quote)) < 5 or not _inside(quote, passage):
        return None, "quote not in the passage"
    keywords = [k for k in _keywords(obj.get("keywords") or []) if isinstance(k, str) and _inside(k, quote)]
    if not keywords:
        return None, "no key word of the quote"
    stated = {q.number for q in find_quantities(quote)} | set(re.findall(r"\d+(?:[.,]\d+)?", quote))
    if any(n not in stated and n.replace(",", ".") not in stated for n in re.findall(r"\d+(?:[.,]\d+)?", answer.replace(name, " "))):
        return None, "a number of the answer is not in the quote"
    asked = question.replace(name, " ")
    if all(_inside(k, asked) for k in keywords):
        return None, "the question gives the answer away"
    if len(question) > 300 or not question.endswith("?"):
        return None, "no question"
    if name.lower() not in question.lower():
        question = f"{name}: {question}"
    return {"question": question, "note": f"{answer} — “{quote}”"[:_LIMITS["note"]], "keywords": keywords, "quote": quote}, ""


def passages(store, used: set[str]) -> dict[int, list[tuple[str, int, str]]]:
    """{document: [(key, page, text)]} of the passages that state a rule and were not used yet, in an order of their own
    that never changes (by hash), so that every run goes on where the last one ended."""
    docs = {d.id: d for d in store.documents() if not d.missing and d.superseded_by is None and d.doc_type not in AMENDING_TYPES}
    out: dict[int, list] = defaultdict(list)
    for doc_id, _title, page, text in store.iter_texts():
        if doc_id not in docs or not 200 <= len(text) <= 8000 or not _RULE.search(text):
            continue
        lines = [ln for ln in text.split("\n") if ln.strip()]
        if sum(ln.lstrip().startswith("|") for ln in lines) > 0.4 * len(lines):
            continue
        key = hashlib.sha256(f"{docs[doc_id].rel_path or docs[doc_id].path}|{text}".encode()).hexdigest()[:16]
        if key not in used:
            out[doc_id].append((key, page or 1, text))
    return {i: sorted(v) for i, v in sorted(out.items(), key=lambda kv: docs[kv[0]].path)}


def _page(store, doc_id: int, page: int, quote: str) -> int:
    """The page the sentence is printed on: a passage may reach over several."""
    for n in range(page, page + 6):
        geom = store.page_geom(doc_id, n)
        if geom is None:
            break
        if geom.locate_text(quote).words:
            return n
    return page


def make_drafts(store, llm, questions: QuestionStore, wanted: int, progress: Callable[[int, int], None] = lambda n, total: None,
                should_stop: Callable[[], bool] = lambda: False, workers: int = 4) -> dict:
    """Up to ``wanted`` new drafts; {made, tried, dropped: {reason: n}, failed}. What the model could not be asked for
    is tried again next time; an answer that is no usable question is not."""
    store = getattr(store, "shared", store)         # never questions about the user's personal files
    wanted = max(1, min(int(wanted), MAX_DRAFTS))
    names = _document_names([d for d in store.documents() if not d.missing])
    docs = {d.id: d for d in store.documents()}
    queues = {i: q for i, q in passages(store, {str(d.get("key")) for d in questions.items()}).items() if i in names}
    order = [(i, *q[n]) for n in range(max(map(len, queues.values()), default=0)) for i, q in queues.items() if n < len(q)]
    made, tried, failed, dropped = 0, 0, 0, defaultdict(int)
    error = ""

    def ask(doc_id: int, text: str):
        res = llm.chat([{"role": "system", "content": PROMPT.replace("{name}", names[doc_id])},
                        {"role": "user", "content": f"PASSAGE:\n{text}"}],
                       json_mode=True, schema=SCHEMA, temperature=0.0, thinking=False, max_tokens=700)
        if res.finish_reason == "length":
            return None, "form"
        return check(parse_json_object(res.content), text, names[doc_id])

    order = order[:wanted * TRIES]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for start in range(0, len(order), workers):
            if made >= wanted or should_stop():
                break
            asked = [(b[:3], pool.submit(ask, b[0], b[3])) for b in order[start:start + workers]]
            new = []
            for (doc_id, key, page), fut in asked:
                tried += 1
                try:
                    draft, why = fut.result()
                except Exception as exc:
                    failed += 1
                    error = f"{exc.__class__.__name__}: {scrub(exc, 160)}"
                    continue
                if draft is None or made >= wanted:
                    dropped[why or "enough"] += 1
                    if draft is None:
                        new.append({"id": uuid.uuid4().hex[:12], "key": key, "status": "none"})
                    continue
                doc = docs[doc_id]
                made += 1
                new.append({"id": f"ex-{uuid.uuid4().hex[:10]}", "key": key, "status": DRAFT, "kind": "design",
                            "question": draft["question"], "keywords": draft["keywords"], "note": draft["note"], "quote": draft["quote"],
                            "document": doc.rel_path or doc.path, "doc_title": doc.title,
                            "pages": [_page(store, doc_id, page, draft["quote"])], "created_at": _now()})
            if new:
                questions.extend(new)
            progress(made, wanted)
            if failed == tried:
                break       # the model server is not there: said below instead of trying on
    if failed and failed == tried:
        raise RuntimeError(error)
    log.info("%d question draft(s) from %d passage(s); dropped: %s; failed: %d", made, tried, dict(dropped), failed)
    return {"made": made, "tried": tried, "dropped": dict(dropped), "failed": failed, "left": max(0, sum(map(len, queues.values())) - tried)}


def items(questions: QuestionStore) -> list[dict]:
    """The approved questions, in the form of a question file."""
    keep = ("id", "status", "kind", "question", "document", "pages", "keywords", "note")
    return [{k: d[k] for k in keep if d.get(k)} for d in questions.questions(APPROVED)]


def export_yaml(questions: QuestionStore) -> str:
    out = items(questions)
    head = ("# Questions an expert approved in STU Plus (Admin > Değerlendirme). Drafted by the model from the documents,\n"
            "# checked and corrected by a person. Load this file as an own question file on another computer.\n")
    return head + (yaml.safe_dump(out, allow_unicode=True, sort_keys=False, width=110) if out else "[]\n")
