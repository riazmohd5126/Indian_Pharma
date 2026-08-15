import pytest

from app.phone import normalize_to_e164, InvalidPhoneNumberError


@pytest.mark.parametrize("raw,expected", [
    ("7817925100", "+917817925100"),
    ("07817925100", "+917817925100"),
    ("+91 78179 25100", "+917817925100"),
    ("91-7817925100", "+917817925100"),
    ("+917817925100", "+917817925100"),
    ("  9000000001  ", "+919000000001"),
])
def test_normalizes_common_formats(raw, expected):
    assert normalize_to_e164(raw) == expected


@pytest.mark.parametrize("raw", ["", "12345", "1234567890", "abcdefghij", "99999"])
def test_rejects_invalid_numbers(raw):
    with pytest.raises(InvalidPhoneNumberError):
        normalize_to_e164(raw)
