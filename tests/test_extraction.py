from io import BytesIO
from pathlib import Path
import unittest
from pypdf import PdfWriter
from extraction import PDFReadError, extract_pages, export_text

ROOT = Path(__file__).resolve().parents[1]


class ReaderTests(unittest.TestCase):
    def test_sample_keeps_page_numbers_and_content(self):
        pages = extract_pages((ROOT / "sample.pdf").read_bytes())
        self.assertEqual([p.number for p in pages], [1, 2])
        self.assertIn("Acme", pages[0].text)
        self.assertIn("2025", pages[1].text)
        self.assertIn("--- Page 2 ---", export_text(pages))

    def test_empty_and_non_pdf_have_useful_errors(self):
        for data in (b"", b"This is not a PDF"):
            with self.subTest(data=data), self.assertRaises(PDFReadError):
                extract_pages(data)

    def test_corrupt_pdf_has_useful_error(self):
        with self.assertRaisesRegex(PDFReadError, "could not read"):
            extract_pages(b"%PDF-1.7\ninvalid")

    def test_blank_page_preserved(self):
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        output = BytesIO()
        writer.write(output)
        pages = extract_pages(output.getvalue())
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0].text, "")

    def test_encrypted_pdf_rejected(self):
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.encrypt("sample-password")
        output = BytesIO()
        writer.write(output)
        with self.assertRaisesRegex(PDFReadError, "password-protected"):
            extract_pages(output.getvalue())

    def test_page_limit(self):
        writer = PdfWriter()
        for _ in range(101):
            writer.add_blank_page(width=612, height=792)
        output = BytesIO()
        writer.write(output)
        with self.assertRaisesRegex(PDFReadError, "100 pages"):
            extract_pages(output.getvalue())


if __name__ == "__main__":
    unittest.main()
