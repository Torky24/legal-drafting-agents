import re
from collections.abc import Iterable
from datetime import date, datetime

PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
LABEL = re.compile(r"^[^\w\n#]*(\w[^:\n]{1,40}?):", re.MULTILINE)
NUMBER = re.compile(r"\d[\d.,]*")
EURO_AMOUNT = re.compile(r"(?:€|EUR)\s?(\d[\d.,]*)|(\d[\d.,]*)\s?(?:€|EUR\b|euros?\b)")
CITATION = re.compile(r"§+\s*\d+[a-z]?(?:\s+Abs\.\s*\d+)?\s+[A-Z][A-Za-z]{2,}")
WRITTEN_DATE = re.compile(
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4}"
)
DAY_FIRST_DATE = re.compile(
    r"\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}"
)
NUMERIC_DATE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{4}")
DATE_FORMATS = ("%B %d, %Y", "%d %B %Y", "%Y-%m-%d", "%d.%m.%Y")
MISSING = re.compile(r"\[MISSING:\s*([^\]]+)\]")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"\+?\d[\d ()/-]{6,}\d")
LETTER = re.compile(r"[^\W\d_]")
DIGIT = re.compile(r"\d")
ANY_SHORT_TEXT = r"\s*.{1,160}?\s*"


def normalise(text: str) -> str:
    return " ".join(text.replace("*", "").replace("`", "").split())


def lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip().strip("-")]


def contains(text: str, wording: str) -> bool:
    fixed_parts = [re.escape(normalise(part)) for part in PLACEHOLDER.split(wording)[::2]]
    if not any(fixed_parts):
        return True
    return bool(re.search(ANY_SHORT_TEXT.join(fixed_parts), normalise(text), re.IGNORECASE))


def plain(heading: str) -> str:
    return normalise(heading.lstrip("#")).rstrip(":")


def headings(text: str) -> list[str]:
    return [plain(title) for marks, title in HEADING.findall(text)]


def labels(text: str) -> list[str]:
    return [normalise(label) for label in LABEL.findall(text)]


def in_all(found: list[list[str]]) -> list[str]:
    if not found:
        return []
    everywhere = set.intersection(*({item.lower() for item in items} for items in found))
    return [item for item in dict.fromkeys(found[0]) if item.lower() in everywhere]


def common_headings(documents: Iterable[str]) -> list[str]:
    return in_all([headings(document) for document in documents])


def common_labels(documents: Iterable[str]) -> list[str]:
    return in_all([labels(document) for document in documents])


def number(text: str) -> float | None:
    try:
        return round(float(text.rstrip(".,").replace(",", "")), 2)
    except ValueError:
        return None


def numbers(text: str) -> set[float]:
    return {value for match in NUMBER.findall(text) if (value := number(match)) is not None}


def euro_amounts(text: str) -> list[str]:
    return sorted({(before or after).rstrip(".,") for before, after in EURO_AMOUNT.findall(text)})


def citations(text: str) -> set[str]:
    return {normalise(match) for match in CITATION.findall(text)}


def dates(text: str) -> set[date]:
    found = WRITTEN_DATE.findall(text) + DAY_FIRST_DATE.findall(text) + NUMERIC_DATE.findall(text)
    return {parsed for match in found if (parsed := parse_date(match)) is not None}


def parse_date(text: str) -> date | None:
    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(text, date_format).date()
        except ValueError:
            continue
    return None


def stated(text: str, value: str) -> bool:
    amount, day = number(value), parse_date(value)
    if day is not None:
        return day in dates(text)
    if amount is not None:
        return amount in numbers(text)
    return all(normalise(line).lower() in normalise(text).lower() for line in value.splitlines() if line.strip())


def phrase(value: str) -> re.Pattern[str]:
    words = r"\s+".join(re.escape(word) for word in value.split())
    return re.compile(rf"(?<!\w){words}(?!\w)", re.IGNORECASE)


def mentions(text: str, value: str) -> bool:
    return bool(phrase(value).search(text))


def redact(text: str, value: str, replacement: str) -> str:
    return phrase(value).sub(lambda match: replacement, text)


def shape(value: str) -> str:
    return DIGIT.sub("0", LETTER.sub(lambda match: "X" if match.group().isupper() else "x", value))


def contact(value: str) -> bool:
    return bool(EMAIL.search(value) or PHONE.fullmatch(value.strip()))


def count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
