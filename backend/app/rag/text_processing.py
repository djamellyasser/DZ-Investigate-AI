"""Preserve extracted wording separately from multilingual search text."""
from dataclasses import dataclass
import re
import unicodedata

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
ARABIC = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ـ": ""})
ARTICLE = re.compile(
    r"^\s*(?:articles?\s+(premier|\d+(?:er)?(?:\s+(?:bis|ter|quater)(?:\s+\d+)?)?)"
    r"|art\.?\s*(\d+(?:er)?(?:\s+(?:bis|ter|quater)(?:\s+\d+)?)?)"
    r"|الماد[ةه]\s+(الاول[ىي]|\d+(?:\s+مكرر(?:\s+\d+)?)?))(?=\s*[.:—–-]|\s*$)", re.I
)
HEADING = re.compile(r"^\s*(titre|chapitre|section|annexe|الباب|الفصل|القسم|الملحق)\b", re.I)
SYNONYMS = ("kyc connaissance clientele connaissance du client معرفة العميل معرفة الزبائن",
            "devoir de vigilance واجب اليقظة عناية واجبة",
            "lbc ft blanchiment argent مكافحة تبييض الاموال غسل الاموال")


def normalize(value):
    value = unicodedata.normalize("NFKC", value).translate(DIGITS).translate(ARABIC).casefold()
    value = "".join(c for c in unicodedata.normalize("NFD", value) if unicodedata.category(c) != "Mn")
    value = re.sub(r"(?<=[A-Za-z])-\n(?=[a-z])", "", value)
    return " ".join(value.split())


def article_number(value):
    return re.sub(r"^1er$|^premier$|^الاول[ىي]$", "1", normalize(value)).replace("مكرر", "bis")


@dataclass(frozen=True)
class Page:
    number: int
    printed: int | None
    original: str
    method: str
    quality: str
    coordinates: list


@dataclass(frozen=True)
class Passage:
    article: str | None
    heading: dict
    lines: tuple[tuple[int, str], ...]


def parse(pages, *, include_unstructured=False):
    lines, heading, current = [], {}, None
    for page in pages:
        if page.quality != "usable":
            if lines and (current or include_unstructured):
                yield Passage(current, dict(heading), tuple(lines))
            lines, current = [], None
            continue
        for line in page.original.splitlines():
            search = normalize(line)
            if not search:
                if lines:
                    lines.append((page.number, line))
                continue
            if page.printed is not None and search == str(page.printed):
                continue
            marker, label = ARTICLE.match(search), HEADING.match(search)
            if marker or label:
                if lines and (current or include_unstructured):
                    yield Passage(current, dict(heading), tuple(lines))
                lines, current = [], None
                if marker:
                    current = article_number(next(x for x in marker.groups() if x is not None))
                else:
                    level = {"chapitre": "chapter", "الفصل": "chapter", "section": "section", "القسم": "section",
                             "annexe": "annex", "الملحق": "annex"}.get(label[1].lower(), "title")
                    if level in ("title", "chapter"):
                        heading.pop("section", None)
                    if level == "title":
                        heading.pop("chapter", None)
                    heading[level] = line.strip()
            lines.append((page.number, line))
    if lines and (current or include_unstructured):
        yield Passage(current, dict(heading), tuple(lines))


def chunks(passage, count, target, overlap):
    """Split only on original-text boundaries and retain exact PDF page spans."""
    pending = []
    def size(items):
        return count(normalize("\n".join(line for _, line in items)))
    for page, line in passage.lines:
        parts = [line]
        if size([(page, line)]) > target:
            parts = re.findall(r"\S+\s*|\s+", line)
        for part in parts:
            if pending and size([*pending, (page, part)]) > target:
                yield tuple(pending)
                tail = []
                for previous in reversed(pending):
                    if size([previous, *tail]) > overlap:
                        break
                    tail.insert(0, previous)
                pending = tail if size([*tail, (page, part)]) <= target else []
            pending.append((page, part))
    if pending:
        yield tuple(pending)
