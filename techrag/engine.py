"""The answering engine.

plan (LLM) -> scope (named standards hard-filtered; a standard that is not loaded is reported, ambiguous
scope asks back) -> scoped retrieval + verified parameter rows + figure pages -> tool-using agent loop
(streamed draft = progress only) -> verification (deterministic + strict judge) -> one targeted correction of
the failed statements -> answer rebuilt from verified claims -> evidence locations for the citation highlights.

Events from ask_stream():
  plan, sources, sources_add, status, reasoning, tool, draft, draft_reset, clarify, final, error
"""

from __future__ import annotations

import copy
import json
import logging
import re
import threading
from contextlib import contextmanager
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Iterator, Optional, Sequence

from techrag import askctx, clarify, smalltalk
from techrag.config import Config, same_path, write_text_atomic
from techrag.domains import DomainRegistry
from techrag.embeddings import Embedder, create_embedder
from techrag.evidence import QUOTE_REASONS, EvidenceLocator
from techrag.figures import WANTED, page_of
from techrag.gaps import answer_gaps
from techrag.hints import hints
from techrag.ingest.metadata import AMENDING_TYPES
from techrag.ingest.quality import scrub
from techrag.ingest.vlm import render_page as _render
from techrag.library import LibraryView
from techrag.llm import LLMClient, LLMError, ToolsUnsupported, image_part, parse_json_object
from techrag.plain import readable
from techrag.prompts import (ANSWER_NOW, FIGURE_NOTE, JUDGE_SYSTEM, NOT_FOUND, QUOTE_SYSTEM, answer_system_prompt, correct_prompt,
                             answer_user_prompt, judge_user_prompt, message, quote_user_prompt,
                             search_before_not_found)
from techrag.query import QueryPlan, QueryPlanner, question_language
from techrag.reranker import Reranker, create_reranker
from techrag.retrieval import DocCatalog, RetrievalResult, Retriever, Scope
from techrag.store import Store
from techrag.tools import PAGE_TEXT_BELOW, TOOL_SCHEMAS, SourceRegistry, ToolExecutor, parameter_conflicts
from techrag.verify import (CITATION, FIGURE, NOT_CHECKED, SUPPORTED, UNSUPPORTED, UNVERIFIED, Claim, ParsedAnswer,
                            JUDGE_FAILURE_CODES, Verification, apply_verdict, deterministic_check, is_not_found,
                            judge_failed,
                            parse_answer, parse_citations, parse_verdicts, render, repair_citations, verdict_schema,
                            correction_schema, parse_quotes, quote_schema, read_from_figure)

log = logging.getLogger("techrag.engine")
_UNSET = object()
PAGE_DESCRIBE_PROMPT = ("Transcribe this page of a technical standard for an engineer. For figures, timing diagrams, "
                        "waveforms, pinouts and state diagrams: give the figure title, every label, signal/pin name, "
                        "timing parameter and value exactly as printed, and how the elements relate (which edge "
                        "a parameter is measured between, state transitions, pin numbering). Do not infer anything "
                        "that is not visible.")
MAX_FIGURES = 2
IMAGE_TOKENS = 2500                 # of a page image in a request, at most
MAX_RELATED_FIGURES = 4             # named beside an answer, to be opened
GAP_SOURCES = 6                      # without an answer: sources looked at for a standard that is not loaded
JUDGE_SOURCE_CHARS = 6000
JUDGE_MIN_SOURCE_CHARS = 700        # the shortest excerpt a source is cut to when a request must fit
JUDGE_REPLY_BASE, JUDGE_REPLY_PER_CLAIM = 300, 160
JUDGE_RETRY_REPLY = 2048            # a claim whose verdict was cut off is asked again with this much room
QUOTE_REPLY = 200                   # tokens for one sentence or table row
MAX_QUOTES = 12                     # statements the model is asked to name the source's sentence for, per answer
_CONTEXT_ERROR = re.compile(r"context length|context window|maximum context|max_model_len|too long|too many tokens|"
                            r"exceeds|prompt is too|input length", re.I)


_TOOL_TEXT = re.compile(r"<tool_call>.*?(?:</tool_call>|$)", re.S)


def _answer_text(result) -> str:
    """What the model wrote as its answer. A tool call written out as text (some models do that once the tools are
    used up) is no part of it."""
    text = (result.content if result else "") or ""
    return readable(_TOOL_TEXT.sub("", text) if "<tool_call>" in text else text)


class JudgeCutOff(RuntimeError):
    """The judge's reply ended at the token limit: its JSON is incomplete. ``thinking``: how many of those tokens
    the model spent thinking (the server did not turn thinking off)."""

    def __init__(self, tokens: int, thinking: int = 0):
        self.tokens, self.thinking = tokens, thinking
        why = f" ({thinking} of them thinking)" if thinking else ""
        super().__init__(f"the judge's reply was cut off at {tokens} tokens{why}")
_CLAUSE_REF = re.compile(r"(?:section|clause|§|sec\.)\s*(\d+(?:\.\d+)+)", re.I)


class _Activity:
    """Questions and searches running on an engine and its views (for_mode). A new copy of the library is switched
    to only when none runs, and those that start meanwhile wait for the switch: two copies' search vectors are
    never in memory together."""

    def __init__(self):
        self._n = 0
        self._switching = False
        self._cv = threading.Condition()

    @contextmanager
    def running(self) -> Iterator[None]:
        with self._cv:
            self._cv.wait_for(lambda: not self._switching)
            self._n += 1
        try:
            yield
        finally:
            with self._cv:
                self._n -= 1
                self._cv.notify_all()

    @contextmanager
    def exclusive(self) -> Iterator[None]:
        with self._cv:
            self._cv.wait_for(lambda: self._n == 0 and not self._switching)
            self._switching = True
        try:
            yield
        finally:
            with self._cv:
                self._switching = False
                self._cv.notify_all()


class _Libraries:
    """The libraries an engine answers from (shared, personal, the combined view and its catalog), kept in one object
    the engine shares with its views (for_mode, a shallow copy): when the app switches to a new local copy of the
    shared library (replace_shared) or creates the personal library (ensure_personal), every view - an evaluation
    running with the fast model, say - answers from the new one at once instead of keeping the old one open (and its
    search vectors in memory)."""

    __slots__ = ("shared", "personal", "store", "catalog")

    def __init__(self):
        self.shared = self.personal = self.store = self.catalog = None


def _library_attr(name: str) -> property:
    return property(lambda self: getattr(self._libs, name), lambda self, value: setattr(self._libs, name, value))


class RAGEngine:
    shared = _library_attr("shared")
    personal = _library_attr("personal")
    store = _library_attr("store")
    catalog = _library_attr("catalog")

    def __init__(self, cfg: Config, *, store: Optional[Store] = None, embedder: Optional[Embedder] = None,
                 reranker=_UNSET, llm: Optional[LLMClient] = None, vision: Optional[LLMClient] = _UNSET,
                 domains: Optional[DomainRegistry] = None, personal: Optional[Store] = None,
                 fast_llm: Optional[LLMClient] = None):
        self.cfg = cfg
        self.base_cfg = cfg      # the settings with the chat model ("Kapsamlı"); cfg.llm is the one answering
        self.mode = "deep"       # which chat model answers: deep (the chat model) | fast (see for_mode)
        self._fast_llm = fast_llm
        self._libs = _Libraries()   # shared with the views of for_mode
        # shared: the library (indexing of the shared library writes here); personal: the user's own index, when
        # one exists; store: what answering reads - both of them (techrag.library.LibraryView)
        self.shared = store or Store(cfg.db_path, read_only=cfg.read_only)
        self.personal = personal if personal is not None else self._open_personal()
        self.domains = domains or DomainRegistry.load(cfg.domains_file)
        self.llm = llm or LLMClient(cfg.llm)
        self._vision = vision
        self._embedder = embedder
        self._reranker = reranker
        self._lock = threading.Lock()
        self.activity = _Activity()   # shared with the views of for_mode (a shallow copy)
        self._set_view()
        self.planner = QueryPlanner(self.domains, self.llm, cfg.retrieval.query_rewrite, cfg.answer.history_turns, language=self.base_cfg.ui.language)

    # ------------------------------------------------------------------ libraries
    def _open_personal(self) -> Optional[Store]:
        path = self.cfg.personal_config().db_path
        if not path.exists():
            return None
        try:
            return Store(path)
        except Exception as exc:  # the shared library still works without it
            log.warning("the personal library cannot be opened (%s): %s", path, exc.__class__.__name__)
            return None

    def _set_view(self) -> None:
        self.store = (LibraryView(self.shared, self.personal, self.cfg.personal_config().sources_dir)
                      if self.personal is not None else self.shared)
        self.catalog = DocCatalog(self.store, self.domains)

    def replace_shared(self, store: Store) -> None:
        """Answer from another copy of the shared library's index from now on (the local copy of a network library
        was taken or renewed). Two copies' search vectors are never in memory together (on a computer with little
        free memory that failed with MemoryError): the switch waits until no question or search is running, lets
        go of the previous copy's vectors, switches, and loads the new copy's - a question asked meanwhile waits
        those few seconds instead of loading another set."""
        with self.activity.exclusive():
            with self._lock:
                old = self.shared
                self.shared = store
                self._set_view()
            if old is not store:
                old.release_vectors()
            try:
                store.vectors()
            except MemoryError as exc:   # the next question loads them again, and says so if it cannot
                log.warning("the search vectors of the new library copy could not be loaded now: %s", exc)

    def ensure_personal(self) -> tuple[Store, int]:
        """The personal library, created on first use: (its store, the id of the personal folder as its document
        folder)."""
        with self._lock:
            folder = self.cfg.personal_dir
            folder.mkdir(parents=True, exist_ok=True)
            if self.personal is None:
                self.personal = Store(self.cfg.personal_config().db_path)
                self._set_view()
            store = self.personal
        known = next((r for r in store.roots() if same_path(r["path"], folder)), None)
        return store, known["id"] if known else store.add_root(str(folder))

    # ------------------------------------------------------------------ services
    @property
    def embedder(self) -> Embedder:
        with self._lock:
            if self._embedder is None:
                self._embedder = create_embedder(self.cfg.embedding)
        return self._embedder

    @property
    def reranker(self) -> Optional[Reranker]:
        with self._lock:
            if self._reranker is _UNSET:
                self._reranker = create_reranker(self.cfg.reranker)
        return self._reranker

    @property
    def vision(self) -> Optional[LLMClient]:
        with self._lock:
            if self._vision is _UNSET:   # "same as the chat model" means the chat model ("Kapsamlı") in every mode
                c = self.base_cfg
                svc = c.vision_service()
                self._vision = LLMClient(c.llm, service=svc) if (c.vision.enabled and svc.model) else None
        return self._vision

    def for_mode(self, mode: str) -> "RAGEngine":
        """This engine answering one question with the chat model of the mode chosen for it in the chat. "fast": the
        fast model does everything the chat model does - planning the question, answering, the judge, citation
        repair - with its own thinking settings; the libraries, search, reranking and the vision model are this
        engine's. Anything else, or no fast model set: this engine itself."""
        if mode != "fast" or not self.cfg.llm_fast.model:
            return self
        llm_cfg = self.base_cfg.chat_config("fast")
        _ = (self.embedder, self.reranker, self.vision)   # created once, shared by every question
        with self._lock:
            if self._fast_llm is None:
                self._fast_llm = LLMClient(llm_cfg)
            client = self._fast_llm
        view = copy.copy(self)
        view.cfg = copy.copy(self.cfg)
        view.cfg.llm = llm_cfg
        view.mode = "fast"
        view.llm = client
        view.planner = QueryPlanner(self.domains, client, self.cfg.retrieval.query_rewrite,
                                    self.cfg.answer.history_turns, language=self.base_cfg.ui.language)
        return view

    def model_info(self) -> dict:
        """Which chat model answered (shown with the answer, written to the usage log)."""
        return {"mode": self.mode, "name": self.cfg.llm.model}

    @property
    def retriever(self) -> Retriever:
        return Retriever(self.cfg, self.store, self.embedder, self.reranker, self.catalog)

    def check_index_compatibility(self) -> None:
        stored = self.store.get_meta("embedding_model")
        if stored and stored != self.embedder.name:
            raise RuntimeError(f"The library was indexed with '{stored}' but the embedding setting is "
                               f"'{self.embedder.name}'. Change the setting back or re-index (ingest --rebuild).")

    # ------------------------------------------------------------------- pages
    def document_path(self, doc_id: int) -> Optional[Path]:
        doc = self.store.document(doc_id)
        if not doc:
            return None
        return self.store.source_path(doc, self.cfg.sources_dir)

    def render_page(self, doc_id: int, page: int, dpi: Optional[int] = None) -> Optional[bytes]:
        doc = self.store.document(doc_id)
        path = self.document_path(doc_id)
        if not doc or not path or not path.exists() or path.suffix.lower() != ".pdf":
            return None
        dpi = dpi or self.cfg.vision.dpi
        cache = self.cfg.page_cache_dir / f"{doc.sha256[:20]}_p{page}_{dpi}.png"
        if cache.exists():
            return cache.read_bytes()
        png = _render(path, page, dpi)
        try:
            write_text_atomic(cache, png)  # never a truncated image in the cache
        except OSError:
            pass
        return png

    @property
    def chat_sees_images(self) -> bool:
        """True when the chat model itself is the vision model (multimodal Qwen): images go to it directly.
        With a separate VLM, page images are transcribed by the VLM and the chat model gets text."""
        if not self.base_cfg.vision.enabled:
            return False
        svc = self.base_cfg.vision_service()   # the fast model gets images only when it is the vision model too
        return svc.base_url == self.cfg.llm.base_url and svc.model == self.cfg.llm.model

    def describe_page(self, doc_id: int, page: int) -> Optional[str]:
        """VLM transcription of a page (figures, timing diagrams, pinouts), cached next to the page renders."""
        doc = self.store.document(doc_id)
        if not doc or self.vision is None:
            return None
        cache = self.cfg.page_cache_dir / f"{doc.sha256[:20]}_p{page}_desc.txt"
        if cache.exists():  # same label as a fresh transcription: the model must know what it is reading
            return "(VLM transcription of the page image)\n" + cache.read_text(encoding="utf-8")
        png = self.render_page(doc_id, page)
        if not png:
            return None
        try:
            text = self.vision.chat([{"role": "user", "content": [
                {"type": "text", "text": PAGE_DESCRIBE_PROMPT}, image_part(png)]}],
                max_tokens=1500, temperature=0.0, thinking=False).content.strip()
        except askctx.Cancelled:
            raise
        except Exception as exc:        # the answer goes on with the page's text layer
            log.warning("the vision model could not transcribe page %s of %r: %s", page, doc.title[:60], scrub(exc, 200))
            return None
        if text:
            try:
                write_text_atomic(cache, text)
            except OSError:
                pass
        return "(VLM transcription of the page image)\n" + text if text else None

    # --------------------------------------------------------------- retrieval
    def retrieve(self, question: str, history: Optional[Sequence[dict]] = None,
                 domains: Optional[Sequence[str]] = None, doc_ids: Optional[Sequence[int]] = None,
                 top_k: Optional[int] = None, buckets: Optional[Sequence[str]] = None) -> RetrievalResult:
        with self.activity.running():
            return self._retrieve(question, history, domains, doc_ids, top_k, buckets)

    def _retrieve(self, question: str, history: Optional[Sequence[dict]] = None,
                  domains: Optional[Sequence[str]] = None, doc_ids: Optional[Sequence[int]] = None,
                  top_k: Optional[int] = None, buckets: Optional[Sequence[str]] = None) -> RetrievalResult:
        t = time.time()
        log.info("question: planning")
        with askctx.stage("plan"):
            plan = self.planner.plan(question, history)
        plan_time = time.time() - t
        log.info("question planned in %.1f s; searching", plan_time)
        askctx.check()
        self.check_index_compatibility()
        res = self.retriever.search(plan, domains=domains, doc_ids=doc_ids, top_k=top_k, buckets=buckets,
                                    budget_tokens=int(self.context_tokens() * 0.6))
        res.timings["plan"] = round(plan_time, 3)
        if plan.error:
            res.warnings.append("planner")
        log.info("search took %s (s)", {k: v for k, v in res.timings.items() if k != "plan"})
        askctx.check()
        return res

    def _read_by_ocr(self, doc_id: int, first: int, last: int) -> bool:
        d = self.catalog.docs().get(doc_id)
        pages = (d.metadata.get("ocr_pages") or []) if d is not None else []
        return any(first <= p <= last for p in pages)

    def _unreadable(self, scope: Scope) -> list[str]:
        """Documents the question may be about that hold no text (pictures nothing could be read on)."""
        ids = set(scope.doc_ids) if scope.doc_ids is not None else None
        return [d.title for d in self.catalog.docs().values() if not d.n_chunks and not d.missing and (ids is None or d.id in ids)]

    # --------------------------------------------------------------- relations
    def doc_meta(self, doc_id: int) -> dict:
        """Entities/type/revision + the precedence note shown in a source header."""
        docs = self.catalog.docs()
        d = docs.get(doc_id)
        if not d:
            return {}
        notes = []
        if d.doc_type in AMENDING_TYPES:
            targets = [docs[i] for i in self.catalog.amends(d.id) if i in docs]
            if targets:
                notes.append("Amends: " + "; ".join(f"'{t.title}'" + (f" rev {t.revision}" if t.revision else "")
                                                    for t in targets)
                             + " - only the clauses it addresses; for those it takes precedence")
            else:
                notes.append("Amended document not identified in the library - check applicability")
        if d.superseded_by and d.superseded_by in docs:
            n = docs[d.superseded_by]
            notes.append(f"SUPERSEDED revision (newer: '{n.title}'{' rev ' + n.revision if n.revision else ''})")
        fixes = [docs[i] for i in self.catalog.amended_by(d.id) if i in docs]
        if fixes:
            notes.append("Errata/ECN loaded for this document: " + "; ".join(f"'{f.title}'" for f in fixes))
        return {"entities": list(d.entities), "doc_type": d.doc_type, "revision": d.revision,
                "relation": " | ".join(notes), "doc_path": d.path}

    def _link_clauses(self, registry: SourceRegistry) -> None:
        """Tie errata/ECN passages to the base-document passages of the clauses they address."""
        for e in registry.items:
            if e.doc_id is None or e.doc_type not in AMENDING_TYPES:
                continue
            targets = set(self.catalog.amends(e.doc_id))
            for ref in dict.fromkeys(_CLAUSE_REF.findall(e.text)):
                for b in registry.items:
                    if b.doc_id in targets and re.search(r"(?:^|> )" + re.escape(ref) + r"\b", b.section or ""):
                        note_b = f"errata [{e.n}] addresses §{ref}"
                        if note_b not in b.relation:
                            b.relation = f"{b.relation} | {note_b}".strip(" |")
                        note_e = f"addresses §{ref} of [{b.n}]"
                        if note_e not in e.relation:
                            e.relation = f"{e.relation} | {note_e}".strip(" |")

    # ------------------------------------------------------------------ answer
    def _thinking(self, plan: QueryPlan) -> bool:
        mode = self.cfg.llm.thinking or "on"
        return mode == "on" or (mode == "auto" and plan.needs_reasoning)

    def _scope_note(self, s: Scope, conflicts: Sequence[str] = (), unknown: Sequence[str] = (),
                    lang: str = "en") -> str:
        lines = []
        if unknown:
            lines.append(f"CONDITIONS NOT KNOWN: the user does not know the {clarify.kind_labels('en', unknown)}. "
                         "Do not pick one value or version and do not give a yes/no compatibility verdict. Explain, "
                         "with citations, how the answer differs for each condition the sources state, and say "
                         "which information would settle it.")
        if s.reason == "entity":
            lines.append(f"Search scope: only documents tagged {', '.join(s.entities)} (named in the question). "
                         f"The tools stay inside this scope.")
        elif s.reason == "user":
            lines.append("Search scope: restricted to the documents the user selected.")
        if s.missing:
            lines.append(f"NOT LOADED: no document for {', '.join(s.missing)}. Say so; never answer about it from "
                         f"another standard's or version's sources.")
        for n in s.notes:
            lines.append(f"Scope note: {n}.")
        if conflicts:
            lines.append("CONFLICTING VALUES between sources (state the conflict with both citations, do not merge): "
                         + "; ".join(conflicts))
        return ("\n".join(lines) + "\n\n") if lines else ""

    def _history_messages(self, history: Sequence[dict]) -> list[dict]:
        out = []
        for m in list(history)[-2 * self.cfg.answer.history_turns:]:
            if m.get("role") not in ("user", "assistant"):
                continue
            content = re.sub(r"\[\d+(?:\s*[,–-]\s*\d+)*\]", "", str(m.get("content", ""))).strip()
            if m["role"] == "assistant" and len(content) > 1500:
                content = content[:1500] + " ..."
            out.append({"role": m["role"], "content": content})
        return out

    def _related_docs(self, scope: Scope) -> list[str]:
        doms = {self.domains.entity_domain(e) for e in scope.missing} - {None}
        out = []
        for d in self.catalog.docs().values():
            if d.domain in doms:
                out.append(f"{d.title}" + (f" [{', '.join(d.entities)}]" if d.entities else ""))
        return out[:8]

    def _clarification(self, plan: QueryPlan, res: RetrievalResult, history: Sequence[dict] = (),
                       answered: Sequence[str] = (), round_no: int = 1) -> Optional[dict]:
        """Ask back for conditions that change the answer (see techrag.clarify). Only value and compatibility
        questions; general questions are answered directly. Options come from the index only."""
        if not self.cfg.retrieval.clarify_ambiguous or round_no > clarify.MAX_ROUNDS:
            return None
        value_q = bool(plan.parameters) or plan.question_type in ("numeric", "comparison")
        compat_q = plan.compatibility
        if not (value_q or compat_q):
            return None
        lang = plan.language
        done = set(answered)
        recent = " ".join(str(m.get("content", "")) for m in list(history)[-4:] if m.get("role") == "user")
        known = f"{plan.question} {plan.standalone} {recent}"
        questions: list[clarify.Question] = []

        # 1. standard/version: the evidence comes from sibling standards of one collection. A named standard
        #    (or one carried over from the conversation) settles it; a selected bucket does not.
        if "standard_version" not in done and not plan.entities and res.scope.reason in ("all", "domain", "user"):
            docs = self.catalog.docs()
            by_domain: dict[str, dict[str, list[str]]] = {}
            doc_ids = [p.doc_id for p in res.passages[:5]] + [r.doc_id for r in res.parameters[:6]]
            for i in doc_ids:
                d = docs.get(i)
                if d and d.entities and d.doc_type == "base":
                    for e in d.entities:
                        titles = by_domain.setdefault(d.domain, {}).setdefault(e, [])
                        if d.title not in titles:
                            titles.append(d.title)
            named = set(plan.domains) - {"general"}
            for dom, ents in by_domain.items():
                # a compatibility question asks about versions only within a collection it points at
                if len(ents) >= 2 and (dom in named or (value_q and not named)):
                    questions.append(clarify.version_question(lang, ents))
                    break

        # 2. speed grade / density / operating condition: verified rows differ by a condition not named
        if value_q and not clarify.asks_all(plan.question):
            merged: dict[tuple, list[str]] = {}
            for kind, param, conds in clarify.varying_conditions(res.parameters, plan.parameters):
                if kind in done or any(clarify.mentions(known, c) for c in conds):
                    continue
                params = merged.setdefault((kind, tuple(conds)), [])
                if param not in params:
                    params.append(param)
            for (kind, conds), params in merged.items():
                if not any(q.kind == kind for q in questions):
                    questions.append(clarify.condition_question(lang, kind, ", ".join(params), list(conds)))

        # 3. electrical compatibility: voltage levels, TX/RX roles, termination
        if compat_q:
            for kind in plan.missing_conditions:
                if kind in clarify.COMPAT_KINDS and kind not in done and not clarify.stated(kind, known):
                    questions.append(clarify.compat_question(lang, kind))

        pending = {"question": plan.question, "answered": sorted(done), "round": round_no}
        return clarify.build(lang, questions, pending)

    def _unresolved(self, plan: QueryPlan, reply: Optional[clarify.Reply], pending: Optional[dict]) -> list[str]:
        """The conditions the user said they do not know and that the merged question still leaves open."""
        if not reply or not reply.unknown:
            return []
        opts = (pending or {}).get("options") or {}
        out = []
        for k in reply.unknown:
            if k == "standard_version" and plan.entities and len(plan.entities) == 1:
                continue
            values = opts.get(k) if isinstance(opts, dict) else None
            if k != "standard_version" and isinstance(values, list) and \
                    any(clarify.mentions(reply.question, str(v)) for v in values):
                continue
            out.append(k)
        return out

    def _final_short(self, answer: str, status: str, timings: dict, scope: Scope, **extra) -> dict:
        v = Verification(enabled=self.cfg.answer.verify, judge_enabled=self.cfg.answer.judge, status=status,
                         not_found=status == "not_found", clarify=status == "clarify")
        return {"type": "final", "answer": answer, "verification": v.summary(), "sources": [], "timings": timings,
                "cite_claims": [], "scope": scope.to_dict(), "model": self.model_info(), **extra}

    def _own_answer(self, question: str, history: Sequence[dict], domains: Optional[Sequence[str]], doc_ids: Optional[Sequence[int]],
                    buckets: Optional[Sequence[str]]) -> Optional[tuple[str, str]]:
        """(status, answer) to a message about the library itself or a greeting: no search, no model."""
        def docs() -> list:
            return [d for d in self.store.documents() if (not domains or d.domain in domains)
                    and (not (doc_ids or buckets) or d.id in (doc_ids or ()) or d.bucket_id in (buckets or ()))]
        return smalltalk.reply(question, docs, question_language(question, history, self.planner.language), scoped=bool(domains or doc_ids or buckets))

    def ask_stream(self, question: str, history: Optional[Sequence[dict]] = None,
                   domains: Optional[Sequence[str]] = None, doc_ids: Optional[Sequence[int]] = None,
                   top_k: Optional[int] = None, buckets: Optional[Sequence[str]] = None,
                   clarification: Optional[dict] = None) -> Iterator[dict]:
        """``clarification``: the pending clarifying question the user's message may answer (sent back by the
        UI). A short reply is merged into that question; a new question drops it."""
        with self.activity.running():
            yield from self._ask_stream(question, history, domains, doc_ids, top_k, buckets, clarification)

    def _ask_stream(self, question: str, history: Optional[Sequence[dict]] = None,
                    domains: Optional[Sequence[str]] = None, doc_ids: Optional[Sequence[int]] = None,
                    top_k: Optional[int] = None, buckets: Optional[Sequence[str]] = None,
                    clarification: Optional[dict] = None) -> Iterator[dict]:
        t0 = time.time()
        history = list(history or [])
        reply = clarify.merge_reply(question, clarification)
        if reply:
            question = reply.question
        own = None if reply else self._own_answer(question, history, domains, doc_ids, buckets)
        if own and not (clarification and own[0] == smalltalk.GREETING):        # ("tamam" may be a reply to what was asked)
            yield self._final_short(own[1], own[0], {"total": round(time.time() - t0, 3)}, Scope())
            return
        yield {"type": "status", "stage": "planning"}
        res = self.retrieve(question, history, domains, doc_ids, top_k, buckets)
        plan = res.plan
        lang = plan.language
        scope = res.scope
        thinking = self._thinking(plan)
        unknown = self._unresolved(plan, reply, clarification)
        yield {"type": "plan", "plan": plan.to_dict(), "scope": scope.to_dict(), "thinking": thinking,
               "planner_error": plan.error or None,
               "merged_question": reply.question if reply else None, "unknown_conditions": unknown}
        timings = dict(res.timings)

        if self.store.stats()["chunks"] == 0:
            yield self._final_short(f"{NOT_FOUND[lang]} {message(lang, 'empty_library')}", "not_found", timings, scope)
            return
        if scope.reason == "entity_missing":
            missing = ", ".join(scope.missing)
            if scope.buckets or doc_ids:
                # Loaded, but not in what the user selected: say so instead of "not loaded".
                outside = [f"{d.title}" for d in self.catalog.docs().values() if not d.missing and
                           {e.lower() for e in d.entities} & {m.lower() for m in scope.missing}][:6]
                text = f"{NOT_FOUND[lang]}\n\n{message(lang, 'missing_scope', missing=missing)}"
                if outside:
                    text += " " + message(lang, "outside_scope", docs="; ".join(outside))
                yield self._final_short(text, "not_found", timings, scope)
                return
            related = self._related_docs(scope)
            text = f"{NOT_FOUND[lang]}\n\n{message(lang, 'missing', missing=missing)}"
            if related:
                text += " " + message(lang, "missing_loaded", loaded="; ".join(related))
            yield self._final_short(text, "not_found", timings, scope)
            return
        clar = None
        if not (reply and reply.unknown):
            clar = self._clarification(plan, res, history, reply.answered if reply else (),
                                       reply.round if reply else 1)
        if clar:
            yield {"type": "clarify", **clar}
            yield self._final_short(clar["text"], "clarify", timings, scope, clarify=clar)
            return

        registry = SourceRegistry(self._read_by_ocr)
        for p in res.passages:
            registry.add_passage(p, self.doc_meta(p.doc_id))
        for r in res.parameters:
            registry.add_parameter(r, self.doc_meta(r.doc_id))

        # Figures referenced by top passages go to the (multimodal) model as page images, or are transcribed by the
        # vision model first - those transcriptions run side by side (each one is a slow model call).
        images = []
        if self.cfg.vision.enabled:
            t = time.time()
            figures = self._figure_pages(plan, res)
            descs: list = [None] * len(figures)
            if figures and not self.chat_sees_images:
                with askctx.stage("figure"), ThreadPoolExecutor(max_workers=len(figures)) as pool:
                    futs = [askctx.submit(pool, self.describe_page, doc_id, page) for doc_id, page in figures]
                    descs = [f.result() for f in futs]
            docs = self.catalog.docs()
            for (doc_id, page), desc in zip(figures, descs):
                title = docs[doc_id].title if doc_id in docs else ""
                page_text = "\n".join(c.text for c in self.store.page_chunks(doc_id, page))[:4000]
                if self.chat_sees_images:
                    png = self.render_page(doc_id, page)
                    if png:
                        src, _ = registry.add_page(doc_id, page, title, "(page image attached)\n" + page_text,
                                                   self.doc_meta(doc_id), evidence_text=page_text, image=True)
                        images.append((src.n, png))
                elif desc:
                    registry.add_page(doc_id, page, title, f"{desc}{PAGE_TEXT_BELOW}{page_text}",
                                      self.doc_meta(doc_id), evidence_text=page_text)
            if figures:
                timings["figures"] = round(time.time() - t, 3)
        images = [(n, png) for n, png in images if png]
        user_src = registry.add_user_input(question if plan.standalone == question
                                           else f"{question}\n{plan.standalone}")
        self._link_clauses(registry)
        yield {"type": "sources", "sources": [s.to_dict() for s in registry.items], "confidence": res.confidence}

        system = answer_system_prompt(lang)
        hints = self.domains.glossary_hints(plan.domains, f"{plan.question} {plan.standalone}")
        note = self._scope_note(scope, parameter_conflicts(registry), unknown, lang)
        user_text = answer_user_prompt(plan.standalone, "\n\n---\n\n".join(s.prompt_text() for s in registry.items),
                                       hints, note)
        if images:
            user_content: object = [{"type": "text", "text": user_text}] + [
                part for n, png in images for part in ({"type": "text", "text": f"Page image for source [{n}]:"},
                                                       image_part(png))]
        else:
            user_content = user_text
        messages = [{"role": "system", "content": system}, *self._history_messages(history),
                    {"role": "user", "content": user_content}]
        base_messages, initial_sources = list(messages), len(registry.items)   # what the correction builds on

        executor = ToolExecutor(self.store, self.retriever, registry, plan, self.render_page,
                                vision_input=self.chat_sees_images, scope=scope, expand=self.domains.expand_terms,
                                resolve_standard=self.domains.detect_entities, describe_page=self.describe_page,
                                doc_meta=self.doc_meta)
        tools = TOOL_SCHEMAS if (self.cfg.llm.tools != "off" and self.llm.tools_supported is not False) else None
        max_rounds = self.cfg.llm.max_tool_rounds
        result = None
        t = time.time()
        yield {"type": "status", "stage": "answering"}
        round_no = 0
        model_calls, tool_calls, tool_time = 0, 0, 0.0
        nudged = not self.cfg.answer.search_before_not_found
        think_now, asked_again, thought_away = thinking, False, False
        while True:
            askctx.check()
            use_tools = tools if round_no < max_rounds else None
            model_calls += 1
            result = None
            try:
                with askctx.stage("answer"):
                    for kind, value in self.llm.stream(messages, tools=use_tools, thinking=think_now,
                                                       max_tokens=self._reply_limit(messages, use_tools, think_now)):
                        if kind == "content":
                            yield {"type": "draft", "text": value}
                        elif kind == "reasoning":
                            yield {"type": "reasoning", "text": value}
                        elif kind == "result":
                            result = value
            except ToolsUnsupported:
                tools = None
                yield {"type": "status", "stage": "tools_unsupported"}
                continue
            except LLMError as exc:
                if not _CONTEXT_ERROR.search(str(exc)):
                    raise
                if len(messages) == len(base_messages):
                    raise LLMError(str(exc), "answer_context") from exc
                # What the tools returned made the request longer than the model's context: answer from the sources
                # the question started with instead of not at all.
                log.warning("the tool results do not fit the model's context; answering without them: %s", exc)
                messages, tools = list(base_messages), None
                yield {"type": "draft_reset"}
                yield {"type": "status", "stage": "context_full"}
                continue
            if result is not None and result.tool_calls and use_tools:
                round_no += 1
                messages.append({"role": "assistant", "content": result.content or "",
                                 "tool_calls": [tc.to_message() for tc in result.tool_calls]})
                pngs = []
                for tc in result.tool_calls:
                    askctx.check()
                    tt = time.time()
                    with askctx.stage("tools"):
                        out = executor.run(tc.name, tc.args())
                    tool_time += time.time() - tt
                    tool_calls += 1
                    messages.append({"role": "tool", "tool_call_id": tc.id, "content": out.text})
                    yield {"type": "tool", "name": tc.name, "args": tc.args(), "summary": out.summary}
                    if out.new_sources:
                        yield {"type": "sources_add", "sources": [s.to_dict() for s in out.new_sources]}
                    if out.image_png:
                        pngs.append(out.image_png)
                if pngs:
                    messages.append({"role": "user", "content": [{"type": "text", "text": "Requested page image(s):"}]
                                     + [image_part(p) for p in pngs]})
                yield {"type": "draft_reset"}
                continue
            content = _answer_text(result)
            if not content.strip():
                # No answer is a technical failure, never "not found in the documents". Thinking shares the reply's
                # token limit and may have used it up: once more without it (and, when the model simply stopped,
                # with the plain request to answer now).
                cut = result is not None and result.finish_reason == "length"
                log.warning("the model gave no answer (%s, thinking %s)", "cut off at the token limit" if cut else "empty",
                            "on" if think_now else "off")
                if asked_again or (cut and not think_now):
                    if cut:
                        raise LLMError(f"no answer within the reply's limit of {self.cfg.llm.max_tokens} tokens",
                                       "answer_cut_off")
                    raise LLMError("the model's reply was empty", "answer_empty")
                thought_away = thought_away or cut and think_now
                asked_again, think_now = True, False
                if not cut:
                    messages.append({"role": "user", "content": ANSWER_NOW})
                yield {"type": "draft_reset"}
                yield {"type": "status", "stage": "answering_again"}
                continue
            if not nudged and tools is not None and round_no < max_rounds and is_not_found(content):
                # One more chance: the standard may state the governing requirement in its own terms.
                nudged = True
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content": search_before_not_found(lang)})
                yield {"type": "draft_reset"}
                yield {"type": "status", "stage": "searching_more"}
                continue
            break
        draft = _answer_text(result).strip()
        cut_off = result.finish_reason == "length"      # the end of the answer is missing: said with the answer
        timings["generate"] = round(time.time() - t, 3)
        timings["model_calls"] = model_calls
        if tool_calls:
            timings["tool_calls"] = tool_calls
            timings["tools"] = round(tool_time, 3)

        # ------------------------------------------------------------ verification
        askctx.check()
        t = time.time()
        regen_time = 0.0
        if self.cfg.answer.verify and draft:
            yield {"type": "status", "stage": "verifying"}
        verification, parsed = self._verify(draft, registry)
        if verification.failing and self.cfg.answer.regenerate:
            askctx.check()
            yield {"type": "status", "stage": "regenerating", "failed": len(verification.failing)}
            tr = time.time()
            revised = self._correct(base_messages, registry, initial_sources, draft, parsed, verification)
            regen_time = time.time() - tr
            timings["regenerate"] = round(regen_time, 3)
            if revised:
                known = {c.key: (FIGURE if c.status == FIGURE else c.judge["verdict"], c.judge["reason"])
                         for c in verification.claims if c.status in (SUPPORTED, FIGURE)}
                yield {"type": "status", "stage": "verifying"}
                v2, parsed2 = self._verify(revised, registry, known)
                v2.regenerated = True
                v2.judge_called = v2.judge_called or verification.judge_called
                if len(v2.failing) <= len(verification.failing):
                    draft, verification, parsed = revised, v2, parsed2
        final = self._compose(verification, parsed, draft, lang)
        if self.cfg.answer.verify:
            timings["verify"] = round(time.time() - t - regen_time, 3)

        askctx.check()
        t = time.time()
        self._locate(verification.claims, registry)
        missing = self._unquoted(verification.claims, registry) if self.cfg.answer.source_quotes else []
        if missing:
            yield {"type": "status", "stage": "locating"}
            self._locate_by_quote(missing, registry)
        timings["locate"] = round(time.time() - t, 3)
        timings["total"] = round(time.time() - t0, 3)
        ctx = askctx.current()
        calls = ctx.summary() if ctx is not None else {}
        log.info("answer took %.1f s: %s; model calls (count, s, tokens): %s", timings["total"],
                 {k: v for k, v in timings.items() if k != "total"},
                 {k: (v["calls"], v["seconds"], v["completion_tokens"]) for k, v in calls.items()})
        cited = {n for c in verification.claims if c.outcome in ("kept", "flagged") for n in c.citations}
        cited.update(int(n) for n in re.findall(r"\[(\d+)\]", final))
        sources = []
        docs = self.catalog.docs()
        for s in registry.items:
            d = dict(s.to_dict(), cited=s.n in cited)
            if s.doc_id is not None:
                # a saved answer finds its document again by its content: numbers change with every indexing
                d["doc_sha"] = docs[s.doc_id].sha256 if s.doc_id in docs else ""
                g = self.store.page_geom(s.doc_id, s.page_start)
                d["page_label"] = g.label if g else ""
            sources.append(d)
        notices = [clarify.text(lang, "conditional", conditions=clarify.kind_labels(lang, unknown))] if unknown else []
        if cut_off:
            notices.append(message(lang, "cut_off", limit=self.cfg.llm.max_tokens))
        if thought_away:
            notices.append(message(lang, "thought_away"))
        failed = {*res.warnings, *executor.retriever.warnings}
        notices += [message(lang, key) for what, key in (("planner", "no_plan"), ("reranker", "no_rerank"))
                    if what in failed]
        scans = list(dict.fromkeys(s.doc_title for s in registry.items if s.n in cited and s.extra.get("ocr")))
        if scans:
            notices.append(message(lang, "read_by_ocr", docs="; ".join(scans[:3])))
        if verification.not_found and (dark := self._unreadable(scope)):
            notices.append(message(lang, "no_text_in", docs="; ".join(dark[:3]) + (" …" if len(dark) > 3 else "")))
        gaps = self._gaps(plan, registry, cited, verification.claims)
        if gaps:
            where = "; ".join(f"{g['name']} ([{g['n']}], {'s.' if lang == 'tr' else 'p.'} {g['page']})" for g in gaps)
            notices.append(message(lang, "not_loaded" if cited else "not_loaded_nothing_found", names=where))
        yield {"type": "final", "answer": final, "verification": verification.summary(), "sources": sources,
               "timings": timings, "calls": calls, "thinking": thinking and not thought_away,
               "cite_claims": cite_claims(final, verification.claims), "scope": scope.to_dict(),
               "user_input": user_src.n if user_src else None, "notice": "\n".join(notices), "missing_standards": gaps,
               "figures": self._related_figures(plan, scope, registry, cited, verification.claims),
               "merged_question": reply.question if reply else None, "model": self.model_info()}

    @staticmethod
    def _asked(plan: QueryPlan) -> list[str]:
        """The question in all its wordings, the standard's English terms included."""
        return [plan.question, plan.standalone, plan.english, *plan.search_queries, *plan.keywords]

    def _figure_pages(self, plan: QueryPlan, res: RetrievalResult) -> list[tuple[int, int]]:
        """(document, page) of the figures to look at for this question: when it asks for a figure, those whose captions
        it is about and those the passages refer to, wherever they are printed; else the ones next to the passages."""
        out: list[tuple[int, int]] = []
        try:
            index = self.catalog.figures()
            wanted = any(WANTED.search(t) for t in (plan.question, plan.standalone, plan.english) if t)
            if wanted:
                out += [(f.doc_id, page_of(f, self.store)) for f in
                        index.search(self._asked(plan), self.catalog.allowed(res.scope), MAX_FIGURES)]
            for p in res.passages:
                if p.figure_page:
                    out.append((p.doc_id, p.figure_page))
                elif wanted:
                    out += [(f.doc_id, page_of(f, self.store)) for f in index.referred(p.doc_id, p.text)[:1]]
        except Exception as exc:        # the answer goes on with the passages' own pages
            log.warning("the figures could not be looked up: %s", exc.__class__.__name__)
            out = [(p.doc_id, p.figure_page) for p in res.passages if p.figure_page]
        return list(dict.fromkeys(out))[:MAX_FIGURES]

    def _related_figures(self, plan: QueryPlan, scope: Scope, registry: SourceRegistry, cited: set[int],
                         claims: list[Claim]) -> list[dict]:
        """Figures to open beside the answer: those on the cited pages of figures, those the question's words name in
        their captions, and those the cited sentences refer to. Only where they are - nothing is stated about them."""
        try:
            index = self.catalog.figures()
            figs = [f for s in registry.items if s.n in cited and s.kind == "page"
                    for f in index.on_page(s.doc_id, s.page_start, self.store)[:1]]
            figs += index.search(self._asked(plan), self.catalog.allowed(scope), MAX_RELATED_FIGURES)
            for c in claims:
                for rec in c.evidence:
                    s = registry.get(rec.get("n") or 0)
                    if s is not None and s.doc_id is not None:
                        figs += index.referred(s.doc_id, "\n".join(rec.get("quotes") or []))
            docs = self.catalog.docs()
            return [{"doc_id": f.doc_id, "page": page_of(f, self.store), "label": f.label, "title": f.title,
                     "doc_title": docs[f.doc_id].title, "doc_sha": docs[f.doc_id].sha256} for f in dict.fromkeys(figs)
                    if f.doc_id in docs and not docs[f.doc_id].missing][:MAX_RELATED_FIGURES]
        except Exception as exc:
            log.warning("the related figures could not be looked up: %s", exc.__class__.__name__)
            return []

    def _gaps(self, plan: QueryPlan, registry: SourceRegistry, cited: set[int], claims: list[Claim]) -> list[dict]:
        """Standards the answer's sources defer to that are not loaded (techrag.gaps); without an answer, those of the
        sources that were found for the question. Never a reason for the answer itself to fail."""
        sources = [s for s in registry.items if s.n in cited] or [s for s in registry.items if s.kind != "user"][:GAP_SOURCES]
        try:
            return answer_gaps(self.catalog.names(), sources, self._asked(plan),
                               [q for c in claims for rec in c.evidence for q in rec.get("quotes") or []])
        except Exception as exc:
            log.warning("the sources' references could not be checked: %s", exc.__class__.__name__)
            return []

    # ------------------------------------------------------------ verification
    def _verify(self, answer: str, registry: SourceRegistry,
                known: Optional[dict] = None) -> tuple[Verification, ParsedAnswer]:
        parsed = parse_answer(answer)
        v = Verification(claims=parsed.claims, not_found=is_not_found(answer), enabled=self.cfg.answer.verify,
                         judge_enabled=self.cfg.answer.judge)
        if not v.enabled:
            for c in v.claims:
                c.status = NOT_CHECKED
            return v, parsed
        deterministic_check(v.claims, registry)
        if self.cfg.answer.repair_citations:
            v.citation_fixes = [c.id for c in repair_citations(parsed, registry)]
        pending = [c for c in v.claims if c.status == "pending"]
        if not self.cfg.answer.judge:
            for c in pending:
                c.status = NOT_CHECKED  # numbers/citations passed; the semantic check is switched off
            return v, parsed
        todo = []
        for c in pending:
            c.judge["required"] = True
            key = c.key
            if known and key in known and known[key][0] == FIGURE:
                c.judge.update(called=True, completed=True, verdict="unsupported", reason=known[key][1])
                read_from_figure(c)
            elif known and key in known:
                apply_verdict(c, *known[key])
            else:
                todo.append(c)
        if todo:
            v.judge_called = True
            self._judge(todo, registry, v)
            if self.cfg.answer.figure_statements:
                self._judge_figures(todo, registry)
        v.judge_completed = bool(pending) and all(c.judge["completed"] for c in pending)
        return v, parsed

    def context_tokens(self) -> int:
        """The prompt size the chat model can take: the setting, or less when the server reports a smaller
        context (vLLM max_model_len)."""
        server = None
        try:
            server = self.llm.context_window()
        except Exception:
            server = None
        own = max(2000, int(self.cfg.llm.context_tokens or 16000))
        return min(own, server) if server else own

    def _reply_limit(self, messages: Sequence[dict], tools: Optional[list], thinking: bool) -> Optional[int]:
        """The reply's token limit for this request, None = the setting. While the model thinks it is larger, as far as
        the context the server reports has room beside the request (unknown: the setting, a request that does not fit
        would be refused)."""
        cfg = self.cfg.llm
        if not thinking or cfg.thinking_tokens <= 0:
            return None
        try:
            window = self.llm.context_window()
        except Exception:
            window = None
        if not window:
            return None
        used = 300 + self._tokens(json.dumps(tools, ensure_ascii=False)) if tools else 300
        for m in messages:
            parts = m.get("content") if isinstance(m.get("content"), list) else [{"type": "text", "text": str(m.get("content") or "")}]
            used += sum(self._tokens(p.get("text") or "") if p.get("type") == "text" else IMAGE_TOKENS for p in parts)
            used += self._tokens(json.dumps(m["tool_calls"], ensure_ascii=False)) if m.get("tool_calls") else 0
        return max(cfg.max_tokens, min(cfg.max_tokens + cfg.thinking_tokens, window - used))

    @staticmethod
    def _tokens(text: str) -> int:
        return len(text) // 3 + 1   # conservative for technical text (numbers, symbols, Turkish)

    def _judge_item(self, c: Claim, registry: SourceRegistry, limit: int) -> dict:
        srcs = []
        for n in dict.fromkeys(c.citations):
            s = registry.get(n)
            if s is not None:
                srcs.append((n, f"{s.header()}\n{judge_excerpt(s.evidence(), c.text, limit)}"))
        look = [] if any(c.header) else hints(c.text, [s for s in map(registry.get, dict.fromkeys(c.citations)) if s is not None],
                                                      self.domains.detect_entities)
        return {"id": c.id, "type": c.kind, "claim": c.as_read(), "sources": srcs, "look": look}

    @staticmethod
    def _judge_reply(n: int, reply_min: int = 0) -> int:
        return max(reply_min, JUDGE_REPLY_BASE + JUDGE_REPLY_PER_CLAIM * n)

    def _figure_item(self, c: Claim, registry: SourceRegistry, limit: int) -> dict:
        """What the judge sees for a statement the text does not support: the transcription of the cited page's image in
        place of the page's text, the other cited sources as they are."""
        srcs = []
        for n in dict.fromkeys(c.citations):
            s = registry.get(n)
            if s is None:
                continue
            seen = self._page_transcription(s) if s.kind == "page" else ""
            text = f"{FIGURE_NOTE}\n{judge_excerpt(seen, c.text, limit)}" if seen else judge_excerpt(s.evidence(), c.text, limit)
            srcs.append((n, f"{s.header()}\n{text}"))
        return {"id": c.id, "type": c.kind, "claim": c.as_read(), "sources": srcs}

    def _page_transcription(self, s) -> str:
        """The vision model's transcription of a page source; asked for when the chat model got the image itself."""
        if s.extra.get("image"):
            return self.describe_page(s.doc_id, s.page_start) or ""
        return s.text.split(PAGE_TEXT_BELOW, 1)[0] if PAGE_TEXT_BELOW in s.text else ""

    def _judge_figures(self, claims: list[Claim], registry: SourceRegistry) -> None:
        """Statements the text of their sources does not support but that cite a figure's page: judged once more against
        what the vision model reads on the page. Confirmed there they are kept and marked (status ``figure``), never
        "supported". Their numbers passed the check against the page's text before, or they do not get here. A failure
        leaves them as they are."""
        todo = [c for c in claims if c.status == UNSUPPORTED and c.deterministic == "pass" and c.kind == "fact"
                and c.judge.get("completed") and any((s := registry.get(n)) is not None and s.kind == "page" for n in c.citations)]
        if not todo:
            return
        try:
            with askctx.stage("judge"):
                items = {c.id: self._figure_item(c, registry, JUDGE_SOURCE_CHARS) for c in todo}
                todo = [c for c in todo if any(FIGURE_NOTE in text for _, text in items[c.id]["sources"])]
                for batch, parts in self._judge_batches(todo, registry, max(1, self.cfg.answer.judge_batch), JUDGE_SOURCE_CHARS,
                                                        item=self._figure_item):
                    askctx.check()
                    verdicts = self._judge_batch(batch, registry, parts)
                    for c in batch:
                        if verdicts[c.id][0] == "supported":
                            read_from_figure(c)
        except askctx.Cancelled:
            raise
        except Exception as exc:
            log.warning("statements about a figure could not be judged: %s", scrub(exc, 200))

    def _judge_batches(self, claims: list[Claim], registry: SourceRegistry, size: int,
                       limit: int, reply_min: int = 0, item: Optional[Callable] = None) -> list[tuple[list[Claim], list[dict]]]:
        """Claims packed into requests that fit the model's context together with the reply: at most `size`
        claims each; a claim whose sources alone are too long gets shorter (claim-focused) excerpts.
        ``reply_min``: room kept for the reply at least (a verdict that was cut off before). ``item``: how a claim and
        its sources are written (_judge_item)."""
        make = item or self._judge_item
        ctx = self.context_tokens()
        fixed = self._tokens(JUDGE_SYSTEM) + 50
        batches: list[tuple[list[Claim], list[dict]]] = []
        cur: list[Claim] = []
        cur_items: list[dict] = []
        used = 0
        for c in claims:
            item = make(c, registry, limit)
            cost = self._tokens(judge_user_prompt([item]))
            room = ctx - fixed - self._judge_reply(1, reply_min)
            if cost > room:  # alone it does not fit: cut each source to its share of the room
                share = max(JUDGE_MIN_SOURCE_CHARS, int(limit * room / cost))
                item = make(c, registry, share)
                cost = self._tokens(judge_user_prompt([item]))
            need = fixed + used + cost + self._judge_reply(len(cur) + 1, reply_min)
            if cur and (len(cur) >= size or need > ctx):
                batches.append((cur, cur_items))
                cur, cur_items, used = [], [], 0
            cur.append(c)
            cur_items.append(item)
            used += cost
        if cur:
            batches.append((cur, cur_items))
        return batches

    def _judge_batch(self, batch: list[Claim], registry: SourceRegistry,
                     items: Optional[list[dict]] = None, reply_min: int = 0) -> dict:
        items = items or [self._judge_item(c, registry, JUDGE_SOURCE_CHARS) for c in batch]
        reply = self._judge_reply(len(batch), reply_min)
        ids = [c.id for c in batch]
        res = self.llm.chat([{"role": "system", "content": JUDGE_SYSTEM},
                             {"role": "user", "content": judge_user_prompt(items)}],
                            json_mode=True, schema=verdict_schema(ids), temperature=0.0, thinking=False,
                            max_tokens=reply)
        if res.finish_reason == "length":
            details = (res.usage or {}).get("completion_tokens_details") or {}
            thinking = int(details.get("reasoning_tokens") or 0) or (round(len(res.reasoning) / 3.5)
                                                                      if res.reasoning else 0)
            raise JudgeCutOff(reply, min(thinking, reply))
        return parse_verdicts(parse_json_object(res.content), ids)

    def _judge(self, claims: list[Claim], registry: SourceRegistry, v: Verification) -> None:
        """Strict: only an explicit 'supported' for the claim's id approves it. Anything else (error, timeout,
        malformed or cut-off output, missing/duplicate id, unknown verdict) leaves it unverified.

        Requests are sized to the model's context. A request that fails does not fail its claims for good: they
        are asked again one by one, and once more with shorter excerpts when the failure was the request's size
        (context exceeded, reply cut off). A claim whose verdict was cut off gets more room for the reply on
        every retry - the same room would only cut it off again.

        v.judge_errors lists only what stayed unresolved; v.judge_retried counts the claims a retry settled."""
        size = max(1, self.cfg.answer.judge_batch)
        too_big: set[int] = set()
        cut: set[int] = set()
        failed: set[int] = set()
        plans = [(size, JUDGE_SOURCE_CHARS), (1, JUDGE_SOURCE_CHARS), (1, JUDGE_SOURCE_CHARS // 3)]
        for attempt, (batch_size, limit) in enumerate(plans):
            todo = claims if attempt == 0 else [c for c in claims if not c.judge["completed"]
                                                and c.status != UNSUPPORTED]
            if attempt == 2:
                todo = [c for c in todo if c.id in too_big]
            if not todo:
                break
            batches = [(b, items, 0) for b, items in
                       self._judge_batches([c for c in todo if c.id not in cut], registry, batch_size, limit)]
            batches += [(b, items, JUDGE_RETRY_REPLY) for b, items in
                        self._judge_batches([c for c in todo if c.id in cut], registry, batch_size, limit,
                                            JUDGE_RETRY_REPLY)]
            askctx.check()
            with askctx.stage("judge"), ThreadPoolExecutor(max_workers=min(4, len(batches))) as pool:
                futures = [(b, askctx.submit(pool, self._judge_batch, b, registry, items, reply_min))
                           for b, items, reply_min in batches]
                for batch, fut in futures:
                    try:
                        verdicts = fut.result()
                    except askctx.Cancelled:
                        raise
                    except Exception as exc:
                        err = f"judge error: {exc.__class__.__name__}: {scrub(exc, 160)}"
                        if isinstance(exc, JudgeCutOff) or _CONTEXT_ERROR.search(str(exc)):
                            too_big.update(c.id for c in batch)
                        info = {}
                        if isinstance(exc, JudgeCutOff):
                            cut.update(c.id for c in batch)
                            info = {"code": "judge_cut_off", "tokens": exc.tokens, "thinking": exc.thinking}
                        for c in batch:
                            failed.add(c.id)
                            judge_failed(c, err, **info)
                        continue
                    for c in batch:
                        verdict, reason = verdicts[c.id]
                        if verdict not in ("supported", "partial", "unsupported"):
                            failed.add(c.id)
                        apply_verdict(c, verdict, reason)
        open_ = [c for c in claims if c.judge.get("called") and not c.judge.get("completed")]
        v.judge_errors = list(dict.fromkeys(
            (c.judge.get("error") if str(c.judge.get("error", "")).startswith("judge error")
             else f"claim {c.id}: {c.judge.get('error') or c.judge.get('verdict') or 'no verdict'}") for c in open_))
        v.judge_problems = [k for c in open_ for k in c.codes if k["code"] in JUDGE_FAILURE_CODES]
        v.judge_retried = sum(1 for c in claims if c.id in failed and c.judge.get("completed"))

    def _correct(self, base: list[dict], registry: SourceRegistry, initial_sources: int, draft: str,
                 parsed: ParsedAnswer, verification: Verification) -> str:
        """Fix only the statements that failed verification: the model returns a corrected text (or nothing,
        to remove it) for each one, and only those lines change - instead of writing the whole answer again,
        which took minutes on a slow server. The request continues the answer's own conversation (the same
        sources, and a prefix the model server may have cached). The revised answer is verified again exactly
        like the draft. "" when there is no usable correction."""
        failing = {c.id: c for c in verification.failing}
        extra = "\n\n---\n\n".join(s.prompt_text() for s in registry.items[initial_sources:])
        msgs = base + [{"role": "assistant", "content": draft},
                       {"role": "user", "content": correct_prompt(verification.problems_text(), extra)}]
        try:
            with askctx.stage("regenerate"):
                res = self.llm.chat(msgs, json_mode=True, schema=correction_schema(list(failing)), thinking=False,
                                    temperature=0.0, max_tokens=min(4096, 300 + 250 * len(failing)))
        except askctx.Cancelled:
            raise
        except Exception as exc:        # the answer stands without the statements that failed
            log.warning("the failed statements could not be corrected: %s", scrub(exc, 200))
            return ""
        obj = parse_json_object(res.content) or {}
        raw = obj.get("fixes") or []
        if isinstance(raw, dict):   # {"3": "text"} instead of [{"id": 3, "text": "text"}]
            raw = [{"id": k, "text": v} for k, v in raw.items()]
        fixes: dict[int, str] = {}
        for f in raw if isinstance(raw, list) else []:
            if not isinstance(f, dict):
                continue
            try:
                cid = int(f.get("id"))
            except (TypeError, ValueError):
                continue
            if cid in failing and isinstance(f.get("text"), str):
                fixes[cid] = readable(f["text"])
        revised = render(parsed, lambda c: "keep", fixes) if fixes else ""
        return "" if revised == render(parsed, lambda c: "keep") else revised   # nothing usable changed

    def _compose(self, v: Verification, parsed: ParsedAnswer, draft: str, lang: str) -> str:
        """The final answer is built from the claims: supported ones stay, unsupported/unverified ones are
        removed (or flagged when the user chose 'flag'). Sets v.status."""
        flag = self.cfg.answer.failed_claims == "flag"

        def decide(c: Claim) -> str:
            if c.status in (SUPPORTED, NOT_CHECKED):
                return "keep"
            if c.status == FIGURE:
                return "figure"
            return "flag" if flag else "drop"

        text = render(parsed, decide, figure_mark=message(lang, "figure_mark")) if draft else ""
        for c in v.claims:
            d = decide(c)
            c.outcome = {"keep": "kept", "figure": "kept", "flag": "flagged", "drop": "removed"}[d]
        v.removed = [c.text for c in v.claims if c.outcome == "removed"]
        v.flagged = [c.text for c in v.claims if c.outcome == "flagged"]
        kept = [c for c in v.claims if c.outcome in ("kept", "flagged")]
        if not v.enabled:
            v.status = "not_checked"
            return text or NOT_FOUND[lang]
        if not v.claims:
            if not draft or v.not_found:
                v.status, v.not_found = "not_found", True
                return text if (text and is_not_found(text)) else NOT_FOUND[lang]
            v.status, v.parse_failed = "unverified", True
            return f"{NOT_FOUND[lang]}\n\n({message(lang, 'no_claims')})"
        if not kept:
            if any(c.status == UNVERIFIED for c in v.claims):
                v.status = "unverified"
                return message(lang, "incomplete")
            v.status, v.not_found = "not_found", True
            return f"{NOT_FOUND[lang]}\n\n{message(lang, 'removed_all')}"
        if all(c.status == SUPPORTED for c in kept):
            v.status = "corrected" if v.removed else "supported"
        elif any(c.outcome == "flagged" for c in kept):
            v.status = "warning"
        elif any(c.status == FIGURE for c in kept):
            v.status = "figure"
        else:
            v.status = "not_checked"
        return text

    # ------------------------------------------------------------ evidence
    def _locate(self, claims: list[Claim], registry: SourceRegistry) -> None:
        locator = EvidenceLocator(self.store, self.catalog)
        for c in claims:
            c.evidence = []
            if c.outcome not in ("kept", "flagged"):
                continue
            for n in dict.fromkeys(c.citations):
                s = registry.get(n)
                if s is None:
                    continue
                try:
                    if c.status == FIGURE and s.kind == "page":
                        c.evidence.append(locator.locate_figure(s, self._figure_on(s)))
                        continue
                    rec = locator.locate(c.text, s)
                    if s.kind == "calc":
                        rec["inputs"] = []
                        for inp in s.extra.get("inputs", []):
                            locs = []
                            for m in inp.get("sources", []):
                                src = registry.get(m)
                                if src is not None and src.kind not in ("calc", "user"):
                                    locs.append(locator.locate(inp["value"], src))
                                elif src is not None:
                                    locs.append({"n": m, "kind": src.kind, "status": "not_applicable",
                                                 "regions": [], "quotes": []})
                            rec["inputs"].append({"value": inp["value"], "sources": inp.get("sources", []),
                                                  "locations": locs})
                except Exception as exc:  # a location problem must never break the answer
                    rec = {"n": n, "kind": s.kind, "status": "not_located", "regions": [], "quotes": [],
                           "reason": "error", "error": f"{exc.__class__.__name__}: {exc}"}
                c.evidence.append(rec)
                if rec.get("reason"):   # one line per missing highlight: which step failed (no document text)
                    log.info("evidence not located: claim %s cites [%s] %r p. %s-%s: %s %s %s", c.id, n,
                             (s.doc_title or "")[:60], s.page_start, s.page_end, rec.get("status"), rec["reason"],
                             json.dumps(rec.get("diag") or {}, ensure_ascii=False, sort_keys=True))

    def _figure_on(self, s):
        """The captioned figure a page source shows, if the page has one."""
        figs = self.catalog.figures().on_page(s.doc_id, s.page_start, self.store)
        return figs[0] if figs else None

    @staticmethod
    def _unquoted(claims: list[Claim], registry: SourceRegistry) -> list[tuple[Claim, int]]:
        """(claim, index of the location record) of statements the judge confirmed whose sentence in a cited source was
        not found by its numbers and terms; those without any highlight first."""
        out = [(c, i) for c in claims if c.status == SUPPORTED and c.judge.get("completed")
               for i, rec in enumerate(c.evidence)
               if rec.get("reason") in QUOTE_REASONS and rec.get("kind") not in ("parameter", "calc", "user")]
        out.sort(key=lambda x: any(rec.get("regions") for rec in x[0].evidence))
        return out[:MAX_QUOTES]

    def _locate_by_quote(self, missing: list[tuple[Claim, int]], registry: SourceRegistry) -> None:
        """Ask the model for the source's own sentence behind each of these statements and mark it - only when it
        stands word for word in the source and on the page. It changes no verdict, and when anything fails the
        statement simply stays without a highlight, with the reason it had."""
        items = [(k, c.evidence[i]["n"], c.text) for k, (c, i) in enumerate(missing, 1)]
        room = self.context_tokens() - self._tokens(QUOTE_SYSTEM) - 200
        reply, texts, used, asked = 0, {}, 0, []
        for k, n, claim in items:       # as many as fit into one request
            about = " ".join(c for _, m, c in items if m == n)
            text = texts.get(n) or judge_excerpt(registry.get(n).evidence(), about, JUDGE_SOURCE_CHARS)
            cost = (0 if n in texts else self._tokens(text)) + self._tokens(claim) + 20
            if used + cost + reply + QUOTE_REPLY > room:
                continue
            texts[n] = text
            used, reply = used + cost, reply + QUOTE_REPLY
            asked.append((k, n, claim))
        if not asked:
            return
        ids = [k for k, _, _ in asked]
        try:
            with askctx.stage("quote"):
                res = self.llm.chat([{"role": "system", "content": QUOTE_SYSTEM},
                                     {"role": "user", "content": quote_user_prompt(list(texts.items()), asked)}],
                                    json_mode=True, schema=quote_schema(ids), temperature=0.0, thinking=False,
                                    max_tokens=reply + 100)
            quotes = parse_quotes(parse_json_object(res.content), ids)
        except askctx.Cancelled:
            raise
        except Exception as exc:
            log.warning("the source's sentences were not named: %s", scrub(exc, 200))
            return
        locator = EvidenceLocator(self.store, self.catalog)
        why: dict[str, int] = {}
        for k, n, _claim in asked:
            c, i = missing[k - 1]
            if k not in quotes:
                rec, problem = None, "none named"
            else:
                try:
                    rec, problem = locator.locate_quote(c.text, registry.get(n), quotes[k])
                except Exception as exc:    # a location problem must never break the answer
                    rec, problem = None, exc.__class__.__name__
            if rec is not None:
                c.evidence[i] = rec
            why[problem or "located"] = why.get(problem or "located", 0) + 1
        log.info("sentences named by the model for %d statement(s): %s", len(asked), why)

    def ask(self, question: str, history: Optional[Sequence[dict]] = None,
            domains: Optional[Sequence[str]] = None, doc_ids: Optional[Sequence[int]] = None,
            top_k: Optional[int] = None, buckets: Optional[Sequence[str]] = None,
            clarification: Optional[dict] = None) -> dict:
        out: dict = {"question": question, "tools": [], "draft": ""}
        for ev in self.ask_stream(question, history, domains, doc_ids, top_k, buckets, clarification):
            if ev["type"] == "plan":
                out["plan"], out["scope"], out["thinking"] = ev["plan"], ev["scope"], ev["thinking"]
            elif ev["type"] == "tool":
                out["tools"].append({k: ev[k] for k in ("name", "args", "summary")})
            elif ev["type"] == "draft":
                out["draft"] += ev["text"]
            elif ev["type"] == "draft_reset":
                out["draft"] = ""
            elif ev["type"] == "sources":
                out["confidence"] = ev["confidence"]
            elif ev["type"] == "clarify":
                out["clarify"] = {k: ev[k] for k in ("text", "options", "entities", "questions", "pending")}
            elif ev["type"] == "final":
                out.update({k: ev[k] for k in ("answer", "verification", "sources", "timings", "cite_claims",
                                               "model")})
                out.update({k: ev[k] for k in ("notice", "merged_question", "missing_standards", "figures") if ev.get(k)})
        return out


def cite_claims(answer: str, claims: list[Claim]) -> list[Optional[int]]:
    """For every citation button the UI renders (in text order, ranges expanded), the id of the claim it
    belongs to - so clicking [n] highlights the evidence of THAT statement."""
    spans = []
    pos = 0
    for c in claims:
        if c.outcome not in ("kept", "flagged"):
            continue
        i = answer.find(c.text, pos)
        if i < 0:
            i = answer.find(c.text)
        if i >= 0:
            spans.append((i, i + len(c.text), c.id))
            pos = i + len(c.text)
    out: list[Optional[int]] = []
    for m in CITATION.finditer(_mask_code(answer)):  # positions unchanged: masking keeps the length
        cid = next((sid for a, b, sid in spans if a <= m.start() < b), None)
        out.extend([cid] * len(parse_citations(m.group(0))))
    return out


def judge_excerpt(text: str, claim: str, limit: int) -> str:
    """The evidence the judge sees, at most `limit` characters. A longer source (an expanded section, a whole
    table) is cut to its beginning plus the lines that share numbers or terms with the claim, in their original
    order - a correct claim backed by a row far down a table must not be judged on the first page only."""
    if len(text) <= limit:
        return text
    words = {w.lower() for w in re.findall(r"[A-Za-z][\w-]{2,}", claim)}
    nums = set(re.findall(r"\d+(?:[.,]\d+)?", claim))
    lines = text.split("\n")
    used, keep = 0, set()
    for i, ln in enumerate(lines):  # the beginning (title, column headers)
        if used + len(ln) + 1 > limit // 4:
            break
        keep.add(i)
        used += len(ln) + 1
    scored = sorted(((3 * len(nums & set(re.findall(r"\d+(?:[.,]\d+)?", ln))) +
                      len(words & {w.lower() for w in re.findall(r"[A-Za-z][\w-]{2,}", ln)}), i)
                     for i, ln in enumerate(lines) if i not in keep), reverse=True)
    for score, i in scored:
        if score == 0 or used + len(lines[i]) + 1 > limit:
            continue
        keep.add(i)
        used += len(lines[i]) + 1
    out, last = [], -1
    for i in sorted(keep):
        if i != last + 1:
            out.append("[...]")
        out.append(lines[i])
        last = i
    return "\n".join(out)[:limit]


def _mask_code(text: str) -> str:
    """Blank out fenced code blocks and `inline code` (same length): the UI renders no citation buttons there, so
    they must not be counted either - otherwise button i would get the claim of another citation."""
    out, fence = [], False
    for line in text.split("\n"):
        if re.match(r"^\s*```", line):
            fence = not fence
            out.append(" " * len(line))
        elif fence:
            out.append(" " * len(line))
        else:
            out.append(re.sub(r"`[^`]+`", lambda m: " " * len(m.group(0)), line))
    return "\n".join(out)
