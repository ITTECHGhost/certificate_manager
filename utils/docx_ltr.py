"""English certificates: make every paragraph and run left-to-right (2026-12-02).

The English Word templates carried right-to-left marks (w:bidi on paragraphs, w:rtl on runs)
and Arabic language (ar-IQ), so Word's PDF export flipped brackets: "(Pass)" came out as ")Pass(".
force_ltr() removes those marks from a rendered .docx (body, headers, footers, styles) and sets
the run language to en-US. Only English templates are passed through it.
"""
from docx import Document
from docx.oxml.ns import qn

_W_VAL = qn("w:val")
_RTL_TAGS = (qn("w:rtl"), qn("w:bidi"), qn("w:rtlGutter"))
_CS_TAGS = (qn("w:cs"), qn("w:bCs"), qn("w:iCs"), qn("w:szCs"))
_LANG_ATTRS = (_W_VAL, qn("w:bidi"), qn("w:eastAsia"))
_HINT = qn("w:hint")


def is_english_template(template_name: str) -> bool:
    """Template names look like «year - Temp - En - male.docx»: «En» must be a whole part.

    Do not test `"en" in name`: «postgrad - evening - Ar» contains it (2026-12-08).
    The word «English» (old database records) also counts.
    """
    name = str(template_name or "").strip().lower()
    if name.endswith(".docx"):
        name = name[:-5]
    parts = [p.strip() for p in name.split(" - ")]
    return "en" in parts or "english" in name


def _clean(root) -> int:
    changed = 0
    for el in list(root.iter(*_RTL_TAGS)):
        el.getparent().remove(el)
        changed += 1
    # Complex-script marks make Word draw digits in Arabic-Indic form on a PC whose Word
    # numeral setting is «Context»/«Hindi» (seen on the SERVER laptop, 2026-12-03).
    for el in list(root.iter(*_CS_TAGS)):
        el.getparent().remove(el)
        changed += 1
    # rFonts w:hint="cs" makes Word treat digits/brackets as Arabic text, so they still came out
    # Arabic-Indic (order number, average) after the marks above were gone (SERVER laptop, 2026-12-08).
    for fonts in root.iter(qn("w:rFonts")):
        if fonts.get(_HINT) == "cs":
            del fonts.attrib[_HINT]
            changed += 1
    for lang in root.iter(qn("w:lang")):
        for attr in _LANG_ATTRS:
            if lang.get(attr) not in (None, "en-US") or (attr == _W_VAL and lang.get(attr) != "en-US"):
                lang.set(attr, "en-US")
                changed += 1
    return changed


def force_ltr(docx_path: str) -> int:
    """Strip right-to-left marks from the saved document in place. Returns how many were changed."""
    doc = Document(docx_path)
    roots = [doc.element, doc.styles.element]
    for section in doc.sections:
        for part in (section.header, section.footer, section.first_page_header,
                     section.first_page_footer, section.even_page_header, section.even_page_footer):
            if not part.is_linked_to_previous:
                roots.append(part._element)
    changed = sum(_clean(r) for r in roots)
    if changed:
        doc.save(docx_path)
    return changed
