"""PDF reading for ProofCheck. Document text is data, never instructions."""
from dataclasses import dataclass
from io import BytesIO
from pypdf import PdfReader

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 100
MAX_CHARACTERS = 2_000_000


class PDFReadError(ValueError):
    """An actionable, user-facing PDF error."""


@dataclass(frozen=True)
class PageText:
    number: int
    text: str


def extract_pages(data: bytes) -> list[PageText]:
    if not data:
        raise PDFReadError("This file is empty. Please choose a PDF containing text.")
    if len(data) > MAX_BYTES:
        raise PDFReadError("This PDF is larger than 20 MB. Please upload a smaller file.")
    if b"%PDF-" not in data[:1024]:
        raise PDFReadError("This file does not look like a PDF. Please export it as a PDF and try again.")
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise PDFReadError("This PDF is password-protected. Upload an unlocked copy.")
        if len(reader.pages) > MAX_PAGES:
            raise PDFReadError("Please upload a PDF with 100 pages or fewer.")
        if not reader.pages:
            raise PDFReadError("This PDF has no pages. Please choose another file.")
        pages = []
        total = 0
        for number, page in enumerate(reader.pages, start=1):
            content = page.get_contents()
            if content is not None and len(content.get_data()) > 10 * 1024 * 1024:
                raise PDFReadError(f"Page {number} is too complex to read. Try exporting a simpler PDF.")
            text = (page.extract_text() or "").replace("\x00", "").strip()
            total += len(text)
            if total > MAX_CHARACTERS:
                raise PDFReadError("This PDF contains too much text. Please split it into smaller files.")
            pages.append(PageText(number, text))
        return pages
    except PDFReadError:
        raise
    except Exception as exc:
        raise PDFReadError("We could not read this PDF. It may be damaged or use an unsupported format. Try exporting a new copy.") from exc


def export_text(pages: list[PageText]) -> str:
    return "\n\n".join(f"--- Page {page.number} ---\n{page.text or '[No extractable text on this page]'}" for page in pages)
