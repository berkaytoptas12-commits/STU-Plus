"""Messages the program answers itself, without searching and without the model: what is loaded, a greeting, what it can do.

"Hangi belgeler yüklü?" searched in the standards finds nothing, or worse, a sentence about other documents. The library knows
the answer. Only a message made of nothing else counts: "Which documents define tRFC?" is a question to the standards, and a word
that is neither one of these nor the name of something loaded leaves the message to the normal way.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Callable, Optional, Sequence

from techrag.library import PERSONAL_BUCKET_PREFIX

LIBRARY, GREETING = "library", "greeting"
MAX_LISTED = 150

_FOLD = str.maketrans("ığüşöçâîûİIĞÜŞÖÇ", "igusocaiuiigusoc")
_MANY = set("belgeler belgeleri belgelerin belgelerim dokumanlar dokumanlari dokumanlarin dokumanlarim standartlar standartlari kaynaklar kaynaklari dosyalar dosyalari "
            "kutuphane kutuphanede kutuphanedeki kutuphanemde kutuphanende kutuphanenizde kutuphanemizde "
            "documents docs standards files library specifications specs".split())
_ONE = set("belge dokuman standart kaynak dosya document standard file specification spec".split())       # with "hangi", "kaç", "how many"
_ASK = set("hangi hangileri kac ne neler nelerdir which what how many list listele listesi goster say show name names".split())
_THERE = set("yuklu yuklenmis yuklendi var mevcut indeksli indekslenmis bulunuyor listele listesi listeler misin goster gosterir say sayar neler nelerdir hangileri "
             "loaded available have has indexed exist exists list show contain contains there got".split())
_FILL = set("sende sizde bende elimizde elinde su an anda simdi bana lutfen tum butun mi mu ile ilgili hakkinda icin olan tane adet programda sistemde uygulamada "
            "icinde bir de da ve ya onlar bunlar ait dair konusunda toplam kadar tek "
            "the do does you all me please currently now are is in of for about on any your we i my give tell can could a an and related to it at with".split())
_HELLO = re.compile(r"(?:selam(?:lar)?|merhaba(?:lar)?|slm|mrb|hey|hi|hello|good (?:morning|afternoon|evening)|gunaydin|iyi (?:gunler|aksamlar|calismalar)|"
                    r"nasilsin(?:iz)?|naber|how are you|kolay gelsin)")
_THANKS = re.compile(r"(?:(?:cok )?(?:tesekkur(?:ler)?(?: ederim| ederiz)?|sag ?ol(?:un)?|eyvallah|tsk)|thanks?(?: you)?(?: very much| a lot)?)")
_FINE = re.compile(r"(?:ok(?:ay)?|tamam(?:dir)?|super|harika|great|anladim|understood)")
_ABLE = re.compile(r"(?:(?:sen )?(?:neler|ne) (?:yapabilir|yapabiliyor|biliyor|yapiyor)\w*|(?:sen )?(?:kimsin|nesin)|bana nasil yardim(?:ci)? (?:edebilir|olabilir)\w*|"
                   r"what can you do|who are you|help|yardim)")

_TEXT = {
    "tr": {"hello": "Merhaba! Yüklü standartlar hakkında sorunuzu yazabilirsiniz; örneğin “DDR5'te tRFC en az kaç ns?”",
           "thanks": "Rica ederim. Başka bir sorunuz varsa yazabilirsiniz.", "fine": "Başka bir sorunuz varsa yazabilirsiniz.",
           "able": "Yüklü standartlarda arama yapar, soruyu kaynağıyla cevaplar ve her ifadeyi belgeyle karşılaştırırım; atıfa tıklayınca sayfası açılır.\n\n"
                   "- **Soru sorun:** değerler, koşullar, karşılaştırmalar, şekiller.\n- **Araçlar:** parametre arama, iki belgeyi karşılaştırma, gereksinim listesi (Excel).\n"
                   "- **Belgeler:** “Hangi belgeler yüklü?” diye sorabilir ya da soldaki listeye bakabilirsiniz.",
           "n": "Kütüphanede {n} belge yüklü.", "n_of": "“{what}” için {n} belge yüklü.", "none": "(Kütüphane boş: önce doküman ekleyip indeksleyin.)",
           "scope": "Seçtiğiniz kaynaklarda {n} belge var.", "general": "Genel", "own": "kişisel", "pages": "sayfa", "old": "eski revizyon", "ocr": "taranmış",
           "missing": "dosyası bulunamıyor", "more": "… ve {n} belge daha; tamamı soldaki listede."},
    "en": {"hello": "Hello! Ask your question about the loaded standards, for example “What is the minimum tRFC in DDR5?”",
           "thanks": "You are welcome. Ask if there is anything else.", "fine": "Ask if there is anything else.",
           "able": "I search the loaded standards, answer with sources and compare every statement with the document; a click on a citation opens its page.\n\n"
                   "- **Ask:** values, conditions, comparisons, figures.\n- **Tools:** find a parameter, compare two documents, list requirements (Excel).\n"
                   "- **Documents:** ask “Which documents are loaded?” or see the list at the left.",
           "n": "{n} documents are loaded.", "n_of": "{n} documents are loaded for “{what}”.", "none": "(The library is empty: add and index documents first.)",
           "scope": "The sources you selected hold {n} documents.", "general": "General", "own": "personal", "pages": "pages", "old": "older revision", "ocr": "scanned",
           "missing": "its file cannot be found", "more": "… and {n} more; the list at the left has all of them."}}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9.\-]*[a-z0-9]|[a-z0-9]", text.translate(_FOLD).lower().replace("i̇", "i"))


def _about(d) -> set[str]:
    """The words a document is called by: its title, file, bucket, field and standards - each whole and in its parts."""
    text = " ".join([d.title, d.rel_path or d.path.replace("\\", "/").rsplit("/", 1)[-1], d.bucket or "", d.domain or "", " ".join(d.entities or [])])
    words = _words(text)
    return {*words, *(p for w in words for p in re.split(r"[.\-]", w) if len(p) > 1)}


def reply(message: str, docs: Callable[[], Sequence], lang: str, scoped: bool = False) -> Optional[tuple[str, str]]:
    """(kind, answer), or None: the message is for the normal way. ``docs()``: the documents in scope."""
    w = _TEXT.get(lang, _TEXT["en"])
    words = _words(message)
    flat = " ".join(words)
    if not words or len(words) > 14:
        return None
    parts = [x for x in re.split(r"[,.!?;\s]*[,.!?;][,.!?;\s]*", message.translate(_FOLD).lower().replace("i̇", "i").strip()) if x]
    if len(parts) <= 3:
        kinds = [next((k for rx, k in ((_ABLE, "able"), (_THANKS, "thanks"), (_HELLO, "hello"), (_FINE, "fine")) if rx.fullmatch(p)), "") for p in parts]
        if all(kinds):
            return GREETING, w[next(k for k in ("able", "thanks", "hello", "fine") if k in kinds)]
    have = set(words)
    asked = have & _MANY and have & (_ASK | _THERE) or have & _ONE and have & {"hangi", "kac", "which", "what", "many"} and have & _THERE
    if not asked or (have & {"belge", "document", "standart", "standard"} and re.search(r"\b(?:bu|this|that|the) (?:belge|document|standart|standard)\b", flat)):
        return None
    rest = [x for x in words if x not in _MANY | _ONE | _ASK | _THERE | _FILL]
    chosen = [d for d in docs() if all(x in _about(d) for x in rest)]
    if rest and not chosen:
        return None                 # "which documents define tRFC?"
    return LIBRARY, _listing(chosen, " ".join(x for x in re.findall(r"[^\s,?!]+", message) if set(_words(x)) & set(rest)), w, scoped)


def _listing(docs: Sequence, what: str, w: dict, scoped: bool) -> str:
    if not docs:
        return w["none"]
    head = w["n_of"].format(n=len(docs), what=what) if what else w["scope" if scoped else "n"].format(n=len(docs))
    groups: dict[tuple[bool, str], list] = defaultdict(list)
    for d in docs:
        groups[(str(d.bucket_id).startswith(PERSONAL_BUCKET_PREFIX), d.bucket or w["general"])].append(d)
    lines, left = [head], MAX_LISTED
    for (own, name), found in sorted(groups.items()):
        if left <= 0:
            break
        lines += ["", f"**{name}** ({w['own']})" if own else f"**{name}**", ""]
        for d in sorted(found, key=lambda d: d.title.lower())[:left]:
            marks = [f"{d.n_pages} {w['pages']}"] + ([d.doc_date] if d.doc_date else []) + ([w["old"]] if d.superseded_by else []) + \
                ([w["ocr"]] if (d.metadata or {}).get("ocr_pages") else []) + ([w["missing"]] if d.missing else [])
            lines.append(f"- {d.full_title} ({', '.join(marks)})")
        left -= len(found)
    if len(docs) > MAX_LISTED:
        lines += ["", w["more"].format(n=len(docs) - MAX_LISTED)]
    return "\n".join(lines)
