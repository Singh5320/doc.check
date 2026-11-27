import csv
from io import StringIO
import unittest
from claims import Claim, claims_csv, detect_claims
from extraction import PageText


class ClaimTests(unittest.TestCase):
    def test_figures_dates_finance_and_technical(self):
        pages = [PageText(4, "Acme reported revenue of $3.5 billion in 2024. Conversion increased by 12.5%. The chip operates at 3.2 GHz. The campaign ran for 45 days.")]
        claims = detect_claims(pages)
        self.assertEqual(len(claims), 4)
        self.assertEqual(claims[0].categories, ("Financial", "Dates"))
        self.assertIn("12.5%", claims[1].text)
        self.assertEqual(claims[2].categories, ("Technical",))
        self.assertEqual(claims[3].categories, ("Figures",))
        self.assertTrue(all(c.page == 4 and c.status == "Not checked" for c in claims))

    def test_wrapping_abbreviations_and_context(self):
        pages = [PageText(2, "Company overview\nAcme Inc. reported growth of\n12 percent in 2025\ncompared with 2024. It employed 500 people.")]
        claims = detect_claims(pages)
        self.assertEqual(len(claims), 2)
        self.assertIn("Acme Inc. reported growth of 12 percent in 2025 compared with 2024.", claims[0].text)
        self.assertIn("Acme Inc.", claims[1].context)

    def test_instructions_questions_and_headers_not_claims(self):
        pages = [PageText(1, "2025 Annual Report\nPage 2 of 4\nPlease verify that Acme reported $5 million.\nWas Acme founded in 2020?\nYour tool must find statistics from 2025.\nWe make wonderful products.")]
        self.assertEqual(detect_claims(pages), [])

    def test_written_quantities_and_factual_relationships(self):
        claims = detect_claims([PageText(1, "The company operates three factories. Paris is the capital of France.")])
        self.assertEqual([c.categories for c in claims], [("Figures",), ("Other facts",)])

    def test_repeated_claims_preserve_distinct_pages(self):
        text = "Acme was founded in 2020."
        claims = detect_claims([PageText(1, text + " " + text), PageText(3, text)])
        self.assertEqual([c.page for c in claims], [1, 3])

    def test_blank_and_opinion_only(self):
        self.assertEqual(detect_claims([PageText(1, ""), PageText(2, "This design is beautiful and inspiring.")]), [])

    def test_heading_separated_and_year_does_not_hide_quantity(self):
        claims = detect_claims([PageText(1, "Acme Marketing: company overview\nAcme launched its newsletter in 2022.\nThe company had 12,000 subscribers in 2024.")])
        self.assertEqual(claims[0].text, "Acme launched its newsletter in 2022.")
        self.assertEqual(claims[1].categories, ("Dates", "Figures"))

    def test_csv_protects_formulas_and_preserves_quoted_text(self):
        claim = Claim("C001", 1, '=HYPERLINK("https://example.com")', ("Figures",), ("Number",), "+formula")
        rows = list(csv.reader(StringIO(claims_csv([claim]))))
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[1][2].startswith("'="))
        self.assertTrue(rows[1][6].startswith("'+"))
        self.assertEqual(rows[1][5], "Not checked")


if __name__ == "__main__":
    unittest.main()
