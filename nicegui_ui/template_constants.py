# =============================================================================
# nicegui_ui/template_constants.py — Certificate Template Registry & Helpers
# =============================================================================

import os
import json
import logging
from typing import Dict, Any, List, Optional

import app_paths
from utils.docx_ltr import is_english_template

log = logging.getLogger(__name__)

TEMPLATES_DIR = str(app_paths.data_path("templets"))
CONFIG_FILE = os.path.join(TEMPLATES_DIR, "templates_config.json")

# Standard abbreviation and terminology legend (aligned with official naming)
TEMPLATE_ABBREVIATIONS = {
    "En": {"ar": "اللغة الإنكليزية", "en": "English Language"},
    "Ar": {"ar": "اللغة العربية", "en": "Arabic Language"},
    "Semester": {"ar": "نظام المقررات (فصلي)", "en": "Semester Course System"},
    "Annual": {"ar": "النظام السنوي", "en": "Annual / Yearly System"},
    "Master": {"ar": "الماجستير (دراسات عليا)", "en": "Master's Degree"},
    "SBS": {"ar": "درجات مقترنة جنباً إلى جنب", "en": "Side-By-Side Courses"},
    "cr": {"ar": "وثيقة تخرج رسمية", "en": "Certificate"},
    "Temp": {"ar": "ملف قالب Word", "en": "Template File"},
    "D": {"ar": "كشف درجات تفصيلي", "en": "Detailed Transcript"},
}

# The 10 canonical templates required by specification
# Format: [Language: En|Ar], [System: Semester|Annual|Master], [SBS if paired], cr
DEFAULT_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "semester - Temp - En": {
        "display_name": "En, Semester, cr",
        "file": "semester - Temp - En.docx",
        "lang": "En",
        "lang_ar": "إنكليزي",
        "system": "Semester",
        "system_ar": "نظام المقررات (فصلي)",
        "sbs": False,
        "type_ar": "بدون درجات",
    },
    "semester - Temp - En - D - SBS": {
        "display_name": "En, Semester, SBS, cr",
        "file": "semester - Temp - En - D - SBS.docx",
        "lang": "En",
        "lang_ar": "إنكليزي",
        "system": "Semester",
        "system_ar": "نظام المقررات (فصلي)",
        "sbs": True,
        "type_ar": "درجات مقترنة SBS",
    },
    "semester - Temp - Ar": {
        "display_name": "Ar, Semester, cr",
        "file": "semester - Temp - Ar.docx",
        "lang": "Ar",
        "lang_ar": "عربي",
        "system": "Semester",
        "system_ar": "نظام المقررات (فصلي)",
        "sbs": False,
        "type_ar": "بدون درجات",
    },
    "semester - Temp - Ar - D - SBS": {
        "display_name": "Ar, Semester, SBS, cr",
        "file": "semester - Temp - Ar - D - SBS.docx",
        "lang": "Ar",
        "lang_ar": "عربي",
        "system": "Semester",
        "system_ar": "نظام المقررات (فصلي)",
        "sbs": True,
        "type_ar": "درجات مقترنة SBS",
    },
    "year - Temp - En": {
        "display_name": "En, Annual, cr",
        "file": "year - Temp - En.docx",
        "lang": "En",
        "lang_ar": "إنكليزي",
        "system": "Annual",
        "system_ar": "النظام السنوي",
        "sbs": False,
        "type_ar": "بدون درجات",
    },
    "year - Temp - En - D - SBS": {
        "display_name": "En, Annual, SBS, cr",
        "file": "year - Temp - En - D - SBS.docx",
        "lang": "En",
        "lang_ar": "إنكليزي",
        "system": "Annual",
        "system_ar": "النظام السنوي",
        "sbs": True,
        "type_ar": "درجات مقترنة SBS",
    },
    "year - Temp - Ar": {
        "display_name": "Ar, Annual, cr",
        "file": "year - Temp - Ar.docx",
        "lang": "Ar",
        "lang_ar": "عربي",
        "system": "Annual",
        "system_ar": "النظام السنوي",
        "sbs": False,
        "type_ar": "بدون درجات",
    },
    "year - Temp - Ar - D - SBS": {
        "display_name": "Ar, Annual, SBS, cr",
        "file": "year - Temp - Ar - D - SBS.docx",
        "lang": "Ar",
        "lang_ar": "عربي",
        "system": "Annual",
        "system_ar": "النظام السنوي",
        "sbs": True,
        "type_ar": "درجات مقترنة SBS",
    },
    "master - Temp - Ar": {
        "display_name": "Ar, Master, cr",
        "file": "master - Temp - Ar.docx",
        "lang": "Ar",
        "lang_ar": "عربي",
        "system": "Master",
        "system_ar": "ماجستير (دراسات عليا)",
        "sbs": False,
        "type_ar": "وثيقة ماجستير",
    },
    "master - Temp - En": {
        "display_name": "En, Master, cr",
        "file": "master - Temp - En.docx",
        "lang": "En",
        "lang_ar": "إنكليزي",
        "system": "Master",
        "system_ar": "ماجستير (دراسات عليا)",
        "sbs": False,
        "type_ar": "وثيقة ماجستير",
    },
}


def load_templates_config() -> Dict[str, Dict[str, Any]]:
    """Loads custom and default template metadata from templets/templates_config.json."""
    if not os.path.exists(TEMPLATES_DIR):
        try:
            os.makedirs(TEMPLATES_DIR, exist_ok=True)
        except Exception:
            pass

    config_data: Dict[str, Dict[str, Any]] = {}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    config_data = loaded
        except Exception as e:
            log.warning(f"Could not read {CONFIG_FILE}: {e}")

    # Merge default templates if not present in config
    merged = dict(DEFAULT_TEMPLATES)
    merged.update(config_data)
    return merged


def save_templates_config(config_data: Dict[str, Dict[str, Any]]) -> bool:
    """Persists template metadata dictionary to templets/templates_config.json."""
    try:
        if not os.path.exists(TEMPLATES_DIR):
            os.makedirs(TEMPLATES_DIR, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config_data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        log.error(f"Failed to save {CONFIG_FILE}: {e}")
        return False


def register_template(key_or_filename: str, display_name: str, **meta) -> bool:
    """
    Registers a new template or updates an existing template's display name and metadata.
    """
    key = normalize_template_key(key_or_filename)
    if not key:
        return False

    config = load_templates_config()
    existing = config.get(key, {})

    filename = meta.get("file") or existing.get("file") or f"{key}.docx"
    lang = meta.get("lang") or existing.get("lang") or ("En" if is_english_template(key) or is_english_template(display_name) else "Ar")
    system = meta.get("system") or existing.get("system") or ("Semester" if "sem" in display_name.lower() or "sem" in key.lower() else ("Master" if "master" in display_name.lower() or "master" in key.lower() else "Annual"))
    sbs = meta.get("sbs") if "sbs" in meta else existing.get("sbs", ("sbs" in display_name.lower() or "sbs" in key.lower()))

    config[key] = {
        "display_name": display_name.strip(),
        "file": filename,
        "lang": lang,
        "lang_ar": "عربي" if lang.lower() == "ar" else "إنكليزي",
        "system": system,
        "system_ar": "نظام المقررات (فصلي)" if system.lower() == "semester" else ("ماجستير (دراسات عليا)" if system.lower() == "master" else "النظام السنوي"),
        "sbs": bool(sbs),
        "type_ar": "درجات مقترنة SBS" if sbs else "بدون درجات",
    }
    return save_templates_config(config)


def delete_template_config(key_or_filename: str) -> bool:
    """Removes a template from templates_config.json."""
    key = normalize_template_key(key_or_filename)
    config = load_templates_config()
    if key in config:
        del config[key]
        return save_templates_config(config)
    return False


# In-memory dictionary for backwards compatibility
TEMPLATE_REGISTRY = load_templates_config()


def normalize_template_key(raw_name: Optional[str]) -> str:
    """Strips file extension and trailing spaces to get clean template key."""
    if not raw_name:
        return ""
    clean = str(raw_name).strip()
    if clean.lower().endswith(".docx"):
        clean = clean[:-5].strip()
    return clean


def get_template_info(raw_name: Optional[str]) -> Dict[str, Any]:
    """
    Retrieves metadata for any template string, key, or filename.
    Never returns any reference to 'general' or 'عامة'.
    """
    key = normalize_template_key(raw_name)
    config = load_templates_config()

    # 1. Exact key match
    if key in config:
        info = dict(config[key])
        info.setdefault("name_ar", info.get("display_name"))
        info.setdefault("short_ar", info.get("display_name"))
        return info

    # 2. Check if raw_name matches any display_name or file directly
    for k, v in config.items():
        if v.get("display_name", "").lower() == str(raw_name or "").lower().strip():
            info = dict(v)
            info.setdefault("name_ar", info.get("display_name"))
            info.setdefault("short_ar", info.get("display_name"))
            return info
        if v.get("file", "").lower() == str(raw_name or "").lower().strip():
            info = dict(v)
            info.setdefault("name_ar", info.get("display_name"))
            info.setdefault("short_ar", info.get("display_name"))
            return info

    # 3. Dynamic heuristic mapping for legacy database records
    # (e.g. 'year - Temp - Ar - D - SBS', 'graduation', 'ARABIC', 'English')
    lower = key.lower()
    is_en = is_english_template(key)
    is_master = "master" in lower
    is_sem = "sem" in lower
    is_sbs = "sbs" in lower or "grade" in lower or "d -" in lower or "درجات" in lower

    lang_code = "En" if is_en else "Ar"
    if is_master:
        sys_code = "Master"
    elif is_sem:
        sys_code = "Semester"
    else:
        sys_code = "Annual"

    # Assemble canonical name: [Lang], [System], [SBS, ]cr
    parts = [lang_code, sys_code]
    if is_sbs and not is_master:
        parts.append("SBS")
    parts.append("cr")
    display_name = ", ".join(parts)

    return {
        "display_name": display_name,
        "name_ar": display_name,
        "short_ar": display_name,
        "file": f"{key}.docx" if key else "year - Temp - Ar.docx",
        "lang": lang_code,
        "lang_ar": "إنكليزي" if is_en else "عربي",
        "system": sys_code,
        "system_ar": "نظام المقررات (فصلي)" if is_sem else ("ماجستير (دراسات عليا)" if is_master else "النظام السنوي"),
        "sbs": is_sbs,
        "type_ar": "درجات مقترنة SBS" if is_sbs else "بدون درجات",
    }


def get_friendly_template_name(raw_name: Optional[str], include_file: bool = False) -> str:
    """
    Returns the standard template name (e.g. 'Ar, Annual, SBS, cr').
    Never uses 'General' or 'عامة'.
    """
    if not raw_name:
        return "Ar, Annual, cr"
    info = get_template_info(raw_name)
    disp = info.get("display_name") or "Ar, Annual, cr"
    if include_file and info.get("file"):
        return f"{disp} [{info['file']}]"
    return disp


_LABEL_PARTS_AR = {
    "ar": "عربية",
    "en": "إنكليزية",
    "annual": "سنوي",
    "semester": "فصلي",
    "sbs": "جدولان متجاوران", "master": "ماجستير",
}


def get_template_label_ar(raw_name: Optional[str]) -> str:
    """Arabic label for the template picker, built from its standard name.

    'Ar, Annual, SBS, cr' -> 'عربية • سنوي • جدولان متجاوران'. Parts with no Arabic
    word are dropped; the file name is never shown.
    """
    parts = [p.strip() for p in get_friendly_template_name(raw_name).split(",")]
    words = [_LABEL_PARTS_AR[p.lower()] for p in parts if p.lower() in _LABEL_PARTS_AR]
    return " • ".join(words) or get_friendly_template_name(raw_name)


def get_short_template_badge(raw_name: Optional[str]) -> str:
    """
    Returns the compact badge label (e.g. 'Ar, Semester, SBS, cr') for table cells.
    """
    if not raw_name:
        return "Ar, Annual, cr"
    info = get_template_info(raw_name)
    return info.get("display_name") or "Ar, Annual, cr"


def get_template_filter_options() -> Dict[str, str]:
    """
    Returns dictionary for the template filter dropdown in Issued Certificates screen.
    Begins with 'all' followed strictly by the standard template names.
    """
    options: Dict[str, str] = {
        "all": "كل النماذج"
    }
    config = load_templates_config()
    for _, item in config.items():
        d_name = item.get("display_name")
        if d_name and d_name not in options:
            options[d_name] = d_name

    # Ensure canonical 10 are always present in specified order
    canonical_order = [
        "En, Semester, cr",
        "En, Semester, SBS, cr",
        "Ar, Semester, cr",
        "Ar, Semester, SBS, cr",
        "En, Annual, cr",
        "En, Annual, SBS, cr",
        "Ar, Annual, cr",
        "Ar, Annual, SBS, cr",
        "Ar, Master, cr",
        "En, Master, cr",
    ]
    for c in canonical_order:
        if c not in options:
            options[c] = c

    return options


# ── Template tags (language, study system, marks) — editable in Settings ────

TAG_LANGS: Dict[str, str] = {"Ar": "عربي", "En": "إنكليزي"}
# Names only for now: no calculation depends on the system tag except the template filter.
TAG_SYSTEMS: Dict[str, str] = {
    "Any": "كل الأنظمة",            # e.g. the language and postgraduate confirmations
    "Annual": "النظام الفصلي",
    "Semester": "نظام المقررات",
    "Bologna": "مسار بولونيا",
    "Master": "ماجستير (دراسات عليا)",
    "PhD": "دكتوراه",
    "Diploma": "دبلوم عالي",
}
TAG_MARKS: Dict[bool, str] = {True: "بالدرجات", False: "بدون درجات"}
# Who the template is for; "Any" (the default for older entries) suits every student.
TAG_GENDERS: Dict[str, str] = {"Any": "للجنسين", "Male": "ذكور", "Female": "إناث"}


def normalize_gender(value: Any) -> str:
    """'Male' / 'Female' from a gender tag or a student's gender (1/2, English or Arabic); '' when unknown."""
    v = str(value if value is not None else "").strip().lower()
    if v in ("1", "male", "m", "ذكر", "ذكور"):
        return "Male"
    if v in ("2", "female", "f", "أنثى", "انثى", "إناث", "اناث"):
        return "Female"
    return ""


def template_tags(raw_name: Optional[str]) -> Dict[str, Any]:
    """{'lang','system','sbs'} plus their Arabic labels, normalised to the tag lists above."""
    info = get_template_info(raw_name)
    lang = "En" if str(info.get("lang") or "").lower() == "en" else "Ar"
    system = next((k for k in TAG_SYSTEMS if k.lower() == str(info.get("system") or "").lower()), "Annual")
    sbs = bool(info.get("sbs"))
    system_name = str(info.get("system_name") or "").strip()
    gender = normalize_gender(info.get("gender")) or "Any"
    return {
        "lang": lang, "system": system, "sbs": sbs, "system_name": system_name, "gender": gender,
        "lang_ar": TAG_LANGS[lang], "system_ar": system_name or TAG_SYSTEMS[system], "marks_ar": TAG_MARKS[sbs],
        "gender_ar": TAG_GENDERS[gender],
    }


# ── Tag colours: one colour family per kind, one shade per value (theme.css .app-tag--*) ──
_SYSTEM_TAG_CLASS = {"annual": "annual", "semester": "semester", "bologna": "bologna",
                     "master": "graduate", "phd": "graduate"}


def tag_class(kind: str, value: Any) -> str:
    """The chip classes for one tag, e.g. tag_class('lang', 'En') -> 'app-chip app-tag app-tag--lang-en'."""
    if kind == "system":
        v = _SYSTEM_TAG_CLASS.get(str(value or "").lower(), "annual")
    elif kind == "lang":
        v = "en" if str(value or "").lower() == "en" else "ar"
    elif kind == "marks":
        v = "with" if value in (True, "with", "1", 1) else "without"
    elif kind == "gender":
        v = {"male": "male", "female": "female"}.get(str(value or "").lower(), "any")
    else:
        return "app-chip"
    return f"app-chip app-tag app-tag--{kind}-{v}"


def tag_chips(tags: Dict[str, Any]) -> list:
    """[(label, classes)] for a template's four tags, in the order shown everywhere."""
    return [
        (tags["system_ar"], tag_class("system", tags["system"])),
        (tags["lang_ar"], tag_class("lang", tags["lang"])),
        (tags["marks_ar"], tag_class("marks", tags["sbs"])),
        (tags["gender_ar"], tag_class("gender", tags["gender"])),
    ]


def tag_label_classes() -> Dict[str, str]:
    """{Arabic tag label: classes} for every fixed label, so a picker slot can colour the
    'عربي • بالدرجات' line the same way (custom system names are not in that line)."""
    out = {lbl: tag_class("lang", k) for k, lbl in TAG_LANGS.items()}
    out.update({lbl: tag_class("marks", k) for k, lbl in TAG_MARKS.items()})
    out.update({lbl: tag_class("gender", k) for k, lbl in TAG_GENDERS.items()})
    out.update({lbl: tag_class("system", k) for k, lbl in TAG_SYSTEMS.items()})
    return out


def system_tag_options(systems: list, current: str = "") -> Dict[str, str]:
    """{system name: rule key} for the template's study-system select, from the study systems
    added in Settings (one entry per system, whatever its shifts). A name no longer in the
    list (the template's current one) is kept so editing never loses it."""
    out: Dict[str, str] = {}
    for s in systems or []:
        name = str(s.get("name_ar") or "").strip()
        if name and name not in out:
            out[name] = "Semester" if str(s.get("calculation_rule") or "").lower() == "semester" else "Annual"
    if current and current not in out:
        out[current] = ""
    return out


def save_template_tags(key_or_filename: str, display_name: str, lang: str, system: str, sbs: bool,
                       system_name: str = "", gender: str = "Any") -> bool:
    """Saves the user's name and the four tags for a template (the .docx is not touched)."""
    key = normalize_template_key(key_or_filename)
    if not key or not (display_name or "").strip():
        return False
    lang = lang if lang in TAG_LANGS else "Ar"
    system = system if system in TAG_SYSTEMS else "Annual"
    gender = gender if gender in TAG_GENDERS else "Any"
    config = load_templates_config()
    entry = dict(config.get(key, {}))
    entry.update({
        "display_name": display_name.strip(),
        "file": entry.get("file") or (key_or_filename if str(key_or_filename).lower().endswith(".docx") else f"{key}.docx"),
        "lang": lang, "lang_ar": TAG_LANGS[lang],
        "system": system, "system_ar": (system_name or "").strip() or TAG_SYSTEMS[system],
        "system_name": (system_name or "").strip(),
        "sbs": bool(sbs), "type_ar": TAG_MARKS[bool(sbs)],
        "gender": gender, "gender_ar": TAG_GENDERS[gender],
    })
    config[key] = entry
    return save_templates_config(config)


_CONFLICT_WORDS = (
    # (words in the name, tag, values that contradict them, message)
    (("انجليزي", "إنجليزي", "انكليزي", "إنكليزي"), "lang", ("Ar",), "الاسم يذكر الإنكليزية واللغة عربي"),
    (("عربي",), "lang", ("En",), "الاسم يذكر العربية واللغة إنكليزي"),
    (("مقررات",), "system", ("Annual", "Bologna"), "الاسم يذكر المقررات والنظام مختلف"),
    (("فصلي", "سنوي"), "system", ("Semester", "Bologna"), "الاسم يذكر الفصلي والنظام مختلف"),
    (("بولونيا",), "system", ("Annual", "Semester"), "الاسم يذكر بولونيا والنظام مختلف"),
    (("بدون درجات",), "sbs", (True,), "الاسم يذكر «بدون درجات» والقالب بالدرجات"),
    (("طالبة", "إناث", "اناث"), "gender", ("Male",), "الاسم يذكر الإناث والقالب للذكور"),
    (("ذكور",), "gender", ("Female",), "الاسم يذكر الذكور والقالب للإناث"),
)


def template_tag_conflicts(display_name: str, tags: Dict[str, Any]) -> List[str]:
    """Warnings where words in the user's name contradict the template's tags."""
    name = display_name or ""
    out = []
    for words, field, bad, msg in _CONFLICT_WORDS:
        if any(w in name for w in words) and tags.get(field) in bad:
            out.append(msg)
    if "بالدرجات" in name and not tags.get("sbs"):
        out.append("الاسم يذكر «بالدرجات» والقالب بدون درجات")
    return out
