from src.normalizers import (
    canonicalize_skill,
    normalize_date_to_month,
    normalize_email,
    normalize_location,
    normalize_phone,
)


def test_phone_bare_10_digit_defaults_to_india():
    assert normalize_phone("9876543210") == ("+919876543210", True)


def test_phone_already_has_country_code():
    assert normalize_phone("+91-9876543210") == ("+919876543210", True)


def test_phone_with_formatting():
    val, ok = normalize_phone("(987) 654-3210")
    assert ok is True
    assert val == "+919876543210"


def test_phone_too_short_is_invalid():
    assert normalize_phone("123") == (None, False)


def test_phone_none_is_invalid():
    assert normalize_phone(None) == (None, False)


def test_email_valid_lowercased():
    assert normalize_email("JOHN@GMAIL.COM") == ("john@gmail.com", True)


def test_email_invalid():
    assert normalize_email("not-an-email") == (None, False)


def test_email_whitespace_trimmed():
    assert normalize_email("  john@gmail.com  ") == ("john@gmail.com", True)


def test_date_iso_format():
    assert normalize_date_to_month("2020-01-15") == ("2020-01", True)


def test_date_us_format():
    assert normalize_date_to_month("01/15/2020") == ("2020-01", True)


def test_date_month_year():
    assert normalize_date_to_month("January 2020") == ("2020-01", True)


def test_date_year_only():
    assert normalize_date_to_month("2020") == ("2020-01", True)


def test_date_invalid_string():
    assert normalize_date_to_month("not a date") == (None, False)


def test_date_present_is_not_a_date():
    # "Present" should not be coerced into a fake date
    assert normalize_date_to_month("Present") == (None, False)


def test_location_full_three_parts():
    value, ok = normalize_location("San Francisco, CA, USA")
    assert ok is True
    assert value == {"city": "San Francisco", "region": "CA", "country": "US"}


def test_location_implied_country_from_region():
    value, ok = normalize_location("Bengaluru, Karnataka")
    assert ok is True
    assert value["city"] == "Bengaluru"
    assert value["country"] == "IN"


def test_location_city_only():
    value, ok = normalize_location("San Francisco")
    assert ok is True
    assert value["city"] == "San Francisco"
    assert value["country"] is None


def test_location_none_input():
    assert normalize_location(None) == (None, False)


def test_skill_known_alias():
    assert canonicalize_skill("js") == ("JavaScript", True)


def test_skill_unknown_passthrough():
    value, ok = canonicalize_skill("uncommon-tool")
    assert ok is True
    assert value == "uncommon-tool"


def test_skill_none_is_invalid():
    assert canonicalize_skill(None) == (None, False)
