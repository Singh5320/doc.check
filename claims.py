"""Conservative English-language claim suggestions, with source context.

Rules find candidates, not truth. No document text is executed or sent elsewhere.
"""
from dataclasses import dataclass
import csv
from io import StringIO
import re
from extraction import PageText

NUMBER = r"(?:\d[\d,]*(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|billion|trillion)"
ASSERTION = re.compile(
    r"\b(?:is|are|was|were|has|have|had|reported|reports|reached|reaches|rose|grew|fell|"
    r"increased|decreased|launched|launches|opened|opens|founded|established|invented|discovered|"
    r"earned|generated|recorded|accounts|accounted|represents|represented|contains|"
    r"supports|supported|uses|used|runs|ran|costs|cost|employs|employed|serves|served|"
    r"sold|sells|shipped|ships|produced|produces|achieved|achieves|averaged|averages|"
    r"announced|announces|exceeded|exceeds|offers|offered|operates|operated|"
    r"takes|took|lasts|lasted|holds|held|includes|included|planned|plans|spends|spent)\b", re.I
)
DATE = re.compile(r"\b(?:1[5-9]\d{2}|20\d{2}|21\d{2})\b|\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", re.I)
MONEY = re.compile(r"[$€£₹¥]\s*\d|\b(?:USD|EUR|GBP|INR|JPY|CAD|AUD)\s*\d|\b" + NUMBER + r"\s*(?:(?:million|billion|trillion|thousand)\s+)?(?:dollars?|euros?|pounds?|rupees?|yen)\b", re.I)
FINANCIAL = re.compile(r"\b(?:revenue|profit|budget|valuation|income|earnings|funding|sales|turnover|market cap|cost|price)\b", re.I)
PERCENT = re.compile(r"\b" + NUMBER + r"\s*(?:%|percent(?:age)?\b|per cent\b|percentage points?\b)", re.I)
TECHNICAL = re.compile(r"\b" + NUMBER + r"\s*(?:ms|milliseconds?|seconds?|GHz|MHz|Hz|GB|MB|TB|KB|Gbps|Mbps|watts?|kWh|megawatts?|nanometers?|nm|pixels?|megapixels?|tokens?|parameters?|requests? per second)\b|\b(?:IPv[46]|HTTP/[123](?:\.\d+)?|TLS\s*\d(?:\.\d+)?|[A-Z]+-\d{2,4})\b", re.I)
QUANTITY = re.compile(r"\b(?:\d[\d,]*(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|billion|trillion)\b", re.I)
FACT = re.compile(r"\b(?:capital of|headquartered in|founded by|invented by|discovered by|owned by|subsidiary of|largest|smallest|first ever|world['’]s first)\b", re.I)
NONCLAIM = re.compile(r"^(?:please|upload|download|click|choose|select|find|search|verify|check|build|design|create|write|submit|reply|show|extract|identify|ignore|use|imagine|suppose|assume)\b|\b(?:you must|you should|your task|your tool|for example|e\.g\.|if we|could be|might be)\b", re.I)
ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "prof", "inc", "ltd", "corp", "co", "vs", "etc", "e.g", "i.e", "u.s", "u.k", "no", "fig"}


@dataclass(frozen=True)
class Claim:
    id: str
    page: int
    text: str
    categories: tuple[str, ...]
    signals: tuple[str, ...]
    context: str
    status: str = "Not checked"


def _sentences(text: str) -> list[str]:
    """Keep wrapped lines together, but separate headings and bullet entries."""
    blocks, current = [], []

    def flush():
        if current:
            blocks.append(" ".join(current))
            current.clear()

    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if not line:
            flush()
            continue
        if re.fullmatch(r"(?:page\s+)?\d+(?:\s*(?:of|/)\s*\d+)?", line, re.I):
            flush()
            continue
        bullet = re.match(r"^(?:[•●▪*-]|\d+[.)])\s+", line)
        if bullet:
            flush()
            line = line[bullet.end():]
        # A short title or metadata label should not become the next sentence's subject.
        heading = (len(line) < 100 and not ASSERTION.search(line)
                   and not re.search(r"[.!?%$€£₹]", line) and not line.endswith(",")
                   and (not current or re.search(r"[.!?][\"'’”)]?$", current[-1])))
        if heading:
            flush()
            blocks.append(line)
            continue
        if current and ASSERTION.search(line) and ASSERTION.search(current[-1]) and re.match(r"[A-Z]", line):
            flush()
        current.append(line)
        if re.search(r"[!?][\"'’”)]?$", line):
            flush()
    flush()

    result = []
    for block in blocks:
        start = 0
        for match in re.finditer(r"[.!?](?:[\"'’”)]*)\s+(?=[\"'“‘(]*[A-Z0-9])", block):
            before = block[:match.start()]
            word = re.search(r"([A-Za-z.]+)$", before)
            if block[match.start()] == "." and word and word.group(1).lower() in ABBREVIATIONS:
                continue
            result.append(block[start:match.start() + len(match.group().rstrip())].strip())
            start = match.end()
        if block[start:].strip():
            result.append(block[start:].strip())
    return result


def detect_claims(pages: list[PageText]) -> list[Claim]:
    """Return ordered, deduplicated suggestions; repeat occurrences keep their page."""
    claims = []
    seen = set()
    for page in pages:
        sentences = _sentences(page.text)
        for index, sentence in enumerate(sentences):
            if len(sentence) < 18 or len(sentence) > 1800 or len(sentence.split()) < 4:
                continue
            if sentence.endswith("?") or NONCLAIM.search(sentence) or re.match(r"https?://", sentence):
                continue
            has_assertion = bool(ASSERTION.search(sentence))
            # Figures in labelled rows can be useful even without a verb.
            labelled_figure = bool(":" in sentence and (MONEY.search(sentence) or PERCENT.search(sentence)))
            if not has_assertion and not labelled_figure:
                continue
            categories, signals = [], []
            if MONEY.search(sentence) or (FINANCIAL.search(sentence) and QUANTITY.search(sentence)):
                categories.append("Financial")
                signals.append("Money or a financial figure")
            if PERCENT.search(sentence):
                categories.append("Statistics")
                signals.append("Percentage or rate")
            if DATE.search(sentence):
                categories.append("Dates")
                signals.append("Year or calendar date")
            if TECHNICAL.search(sentence):
                categories.append("Technical")
                signals.append("Technical unit or standard")
            if (QUANTITY.search(sentence) and not categories) or (categories == ["Dates"] and QUANTITY.search(DATE.sub(" ", sentence))):
                categories.append("Figures")
                signals.append("Number or written quantity")
            if FACT.search(sentence):
                categories.append("Other facts")
                signals.append("Factual relationship or measurable superlative")
            if not categories:
                continue
            identity = (page.number, sentence.casefold())
            if identity in seen:
                continue
            seen.add(identity)
            context = " ".join(sentences[max(0, index - 1):index + 2])
            claims.append(Claim(f"C{len(claims)+1:03d}", page.number, sentence, tuple(categories), tuple(signals), context))
    return claims


def claims_csv(claims: list[Claim]) -> str:
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Claim ID", "Page", "Statement", "Categories", "Why selected", "Status", "Context"])
    for claim in claims:
        # Keep spreadsheet applications from interpreting untrusted PDF strings as formulas.
        fields = [claim.id, str(claim.page), claim.text, "; ".join(claim.categories), "; ".join(claim.signals), claim.status, claim.context]
        writer.writerow(["'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value for value in fields])
    return output.getvalue()
