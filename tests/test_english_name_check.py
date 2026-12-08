"""An English certificate needs the student's English name (else the name prints blank)."""
from cert_repository import missing_english_name


def test_missing_when_empty_or_blank():
    assert missing_english_name({"student_info": {"full_name_ar": "علي", "full_name_en": ""}})
    assert missing_english_name({"student_info": {"full_name_en": "   "}})
    assert missing_english_name({"full_name_ar": "علي"})


def test_present():
    assert not missing_english_name({"student_info": {"full_name_en": "Ali Hassan"}})
    assert not missing_english_name({"full_name_en": "Ali Hassan"})
