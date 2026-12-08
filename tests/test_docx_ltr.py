"""English certificates lose their right-to-left marks so brackets don't flip in the PDF."""
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from utils.docx_ltr import force_ltr, is_english_template


def _rtl_doc(path):
    doc = Document()
    p = doc.add_paragraph()
    p._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
    run = p.add_run("grade (Pass) and average (56.542)")
    rpr = run._r.get_or_add_rPr()
    rpr.append(OxmlElement("w:rtl"))
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "ar-IQ")
    rpr.append(lang)
    doc.save(path)


def test_rtl_marks_removed_and_language_english(tmp_path):
    path = str(tmp_path / "c.docx")
    _rtl_doc(path)
    assert force_ltr(path) >= 3
    body = Document(path).element
    assert not list(body.iter(qn("w:rtl"))) and not list(body.iter(qn("w:bidi")))
    assert {e.get(qn("w:val")) for e in body.iter(qn("w:lang"))} == {"en-US"}
    assert "(Pass)" in Document(path).paragraphs[0].text


def test_only_english_templates():
    assert is_english_template("year - Temp - En - male.docx")
    assert not is_english_template("year - Temp - Ar - male.docx")


def test_complex_script_font_hint_removed(tmp_path):
    # w:hint="cs" makes Word treat digits as Arabic text -> Arabic-Indic digits (SERVER laptop, 2026-12-08)
    path = str(tmp_path / "h.docx")
    doc = Document()
    run = doc.add_paragraph().add_run("Order No. (13439/13/3), average (57.833)")
    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:hint"), "cs")
    run._r.get_or_add_rPr().append(fonts)
    doc.save(path)
    assert force_ltr(path) >= 1
    body = Document(path).element
    assert not [f for f in body.iter(qn("w:rFonts")) if f.get(qn("w:hint")) == "cs"]


def test_english_detection_not_fooled_by_words_containing_en():
    # "evening" contains "en": these Arabic templates were treated as English (2026-12-08)
    for name in ("postgrad - evening - Ar - female.docx", "postgrad - evening - Ar - male",
                 "semester - Temp - Ar", "ARABIC", "graduation", ""):
        assert not is_english_template(name), name
    for name in ("language - En - female.docx", "master - Temp - En", "English", "year - Temp - EN - D - SBS"):
        assert is_english_template(name), name


def test_template_constants_use_the_same_check():
    from nicegui_ui.template_constants import get_template_info
    assert get_template_info("postgrad - evening - Ar - male").get("lang") == "Ar"
    assert get_template_info("some legacy - evening - Ar").get("lang") == "Ar"
    assert get_template_info("English").get("lang") == "En"
