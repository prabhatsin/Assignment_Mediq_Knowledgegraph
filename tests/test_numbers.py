"""Number guard: parsing and matching of doses, ranges and thresholds."""

import pytest

from extract import norm, norm_ws, page_norm, present, quantities


def q(text):
    return [x for x, _ in quantities(text)]


@pytest.mark.parametrize("text, expected", [
    # ranges: hyphen, spaced hyphen, en dash, em dash, minus sign, "to"
    ("12.5-25 mcg/day", ["12.5-25ug/d"]),
    ("12.5 - 25mcg/d", ["12.5-25ug/d"]),            # H06: unit glued to the number
    ("12.5–25 mcg", ["12.5-25ug"]),
    ("12.5—25 mcg", ["12.5-25ug"]),
    ("12.5 − 25 mcg", ["12.5-25ug"]),
    ("12.5 to 25 mcg", ["12.5-25ug"]),
    ("every 3–4 weeks", ["3-4wk"]),
    # decimals
    ("adrenaline 0.01 mg/kg", ["0.01mg/kg"]),
    ("HbA1c < 6.5%", ["6.5%"]),
    # units written in full or glued
    ("500mg BD", ["500mg"]),
    ("2 grams", ["2g"]),
    ("5 milligrams per kg", ["5mg/kg"]),
    ("10 IU", ["10iu"]),
    # thousands separators: international and Indian; lists are left alone
    ("1,000 ml", ["1000ml"]),
    ("1,000,000 units", ["1000000units"]),
    ("12,00,000 U", ["1200000u"]),
    ("1,00,000 IU", ["100000iu"]),
    ("days 10,20,30", ["10", "20", "30"]),
    # numbers are never cut short, with or without a known unit
    ("give 25xyz", ["25"]),
    ("HbA1c", []),
])
def test_quantities(text, expected):
    assert q(text) == expected


def test_norm_keeps_tokens_apart():
    assert norm_ws("≥ 126\n2-h PG") == "≥ 126 2-h pg"
    assert "1262" not in page_norm("≥ 126\n2-h PG")


@pytest.mark.parametrize("qty_text, page, status", [
    ("12.5-25 mcg/d", "Start with 12.5 - 25mcg/d incremental", "exact"),     # H06
    ("12.5 to 25 mcg", "Start with 12.5–25 mcg/d", "exact"),
    ("126 mg/dl", "Diabetes (mg/dl)\nFPG\n≥ 126\n2-h PG", "split"),          # table cell
    ("0.9", "IBW = (Height in cm - 100) * 0.9. Approx", "exact"),           # sentence end
    ("5 mg", "dose 25 mg", "missing"),                                     # no partial match
    ("0.5 mg", "dose 10.5 mg", "missing"),
    ("1200000 units", "Benzathine penicillin 12,00,000 units", "exact"),
    ("25 mg/kg", "Paracetamol 10–15 mg / kg", "missing"),                   # invented dose
])
def test_present(qty_text, page, status):
    (qty, unit), = quantities(qty_text)
    assert present(qty, unit, page_norm(page)) == status


def test_norm_is_space_free():
    assert norm("12.5 - 25 mcg / d") == "12.5-25ug/d"
