import logging
from utils.study_type import normalize_study_type
from datetime import datetime
from utils.date_parsing import format_academic_year
from nicegui import ui
from nicegui_ui.ui_components import UI
from nicegui_ui.ui_theme import Styles

from data.repositories import (
    GraduationOrderRepository,
    DepartmentRepository,
    StudentRepository,
    OfflineModeError,
)

from nicegui_screens.order_workspace import OrderWorkspaceMixin

log = logging.getLogger(__name__)

STUDY_TYPE_OPTIONS = {
    "morning": "صباحي",
    "evening": "مسائي",
    "parallel": "موازي",
}

SEMESTER_OPTIONS = {
    "first": "الفصل الأول",
    "second": "الفصل الثاني",
    "summer": "الفصل الصيفي",
}


ORDER_FILTER_KEYS = ("department_id", "study_type", "graduation_year", "graduation_semester")


def filter_orders(orders: list[dict], search: str = "", filters: dict | None = None) -> list[dict]:
    """Orders matching the search text and every chosen filter (empty filters are ignored)."""
    t = (search or "").strip().lower()
    f = {k: v for k, v in (filters or {}).items() if k in ORDER_FILTER_KEYS and v not in (None, "", "all")}
    out = []
    for r in orders or []:
        if t and not any(t in str(r.get(k) or "").lower()
                         for k in ("order_number", "dept_name_ar", "graduation_year", "order_date")):
            continue
        if "department_id" in f and str(r.get("department_id")) != str(f["department_id"]):
            continue
        if "study_type" in f and (normalize_study_type(r.get("study_type")) or "morning") != f["study_type"]:
            continue
        if "graduation_year" in f and str(r.get("graduation_year") or "") != str(f["graduation_year"]):
            continue
        if "graduation_semester" in f and str(r.get("graduation_semester") or "").lower() != f["graduation_semester"]:
            continue
        out.append(r)
    return out


def extract_event_value(e, default=None):
    """Safely extract primitive value from NiceGUI event object without throwing Attribute/Type Errors."""
    if isinstance(e, (int, float, str, bool)):
        return e
    if hasattr(e, "value") and not isinstance(e.value, property):
        try:
            return e.value
        except Exception:
            pass
    if hasattr(e, "args") and e.args is not None:
        try:
            args = e.args
            if isinstance(args, (list, tuple)) and len(args) > 0:
                return args[0]
            return args
        except Exception:
            pass
    return default if default is not None else (str(e) if e is not None else "")


def validate_and_format_date(date_str: str | None, label_ar: str = "التاريخ") -> tuple[bool, str | None]:
    """Validate date string YYYY-MM-DD, normalizing dots or slashes."""
    if not date_str:
        return True, None
    clean = str(date_str).strip()
    if not clean:
        return True, None

    from utils.date_parsing import parse_date
    parsed = parse_date(clean)
    if parsed:
        return True, parsed

    ui.notify(f"تاريخ غير صالح في ({label_ar}). اكتبه مثل 2025-10-13 أو 13/10/2025", type="warning")
    return False, None


class GraduationOrdersScreen(OrderWorkspaceMixin):
    """
    Graduation Orders Management Screen (NiceGUI version).
    Uses FULL PAGE VIEWS (No modal dialogs) for adding, editing, and interactive student linking.
    """

    def __init__(self, on_view_students=None):
        self.repo = GraduationOrderRepository()
        self.dept_repo = DepartmentRepository()
        self.student_repo = StudentRepository()
        self.on_view_students = on_view_students

        self.current_limit = 25
        self.current_offset = 0
        self.search_term = ""
        self.filters: dict = {}
        self._filter_inputs: dict = {}

        # Tabs: orders | official ranking lists (both official orders). Scanning the order papers is a
        # button inside the orders tab (admins).
        from nicegui_ui.state import app_session
        access = app_session.get_access() or {}
        allowed = access.get("allowed_screens")
        self.is_admin = app_session.role == "admin"
        show_rankings = (self.is_admin or allowed is None or "rankings" in allowed
                         or app_session.can("rankings:view"))
        with ui.tabs().props("dense no-caps align=right").classes("w-full") as tabs:
            t_orders = ui.tab("orders", label="أوامر التخرج", icon="gavel")
            t_rank = (ui.tab("rankings", label="قوائم الترتيب الرسمية", icon="format_list_numbered")
                      if show_rankings else None)
        with ui.tab_panels(tabs, value=t_orders).classes("w-full bg-transparent"):
            with ui.tab_panel(t_orders).classes("p-0"):
                # Main Viewport Container
                self.container = ui.column().classes("w-full gap-4")
                self.show_list_view()
            if t_rank is not None:
                with ui.tab_panel(t_rank).classes("p-0"):
                    from nicegui_screens.official_rankings_screen import OfficialRankingsScreen
                    OfficialRankingsScreen()

    def show_scan_import(self):
        """Scan the order papers -> AI CSV -> create the order, link its students, keep the scan."""
        self.container.clear()
        with self.container:
            UI.ghost_button("رجوع إلى الأوامر", icon="arrow_forward", on_click=self.show_list_view)
            from nicegui_screens.scanned_orders_import_screen import ScannedOrdersImportScreen
            ScannedOrdersImportScreen(on_done=self.show_list_view)

    # ── VIEW 1: Orders list ──────────────────────────────────────────────────
    def show_list_view(self):
        """Orders list: search and add in one row, read-only rows (click to open), one paginator."""
        self.container.clear()
        with self.container:
            with UI.card().classes("flex-1"):
                with ui.row().classes("w-full items-center gap-2"):
                    def on_search_change(e):
                        val = extract_event_value(e, default="")
                        self.search_term = str(val or "").strip().lower()
                        self.current_offset = 0
                        self._render_content()

                    self._search_box = UI.search_input(
                        placeholder="ابحث برقم الأمر أو القسم أو سنة التخرج",
                        on_change=on_search_change,
                    ).classes("flex-1 min-w-[220px] max-w-md")
                    ui.space()
                    if getattr(self, "is_admin", False):
                        UI.secondary_button("استيراد من الأوراق الممسوحة", icon="document_scanner",
                                            on_click=self.show_scan_import)
                    UI.primary_button("إضافة أمر تخرج", icon="add", on_click=lambda: self.show_edit_view(mode="add")).set_visibility(__import__("nicegui_ui.state", fromlist=["app_session"]).app_session.can("orders:create"))

                self._build_filters()

                @ui.refreshable
                def orders_content_view():
                    self._build_orders_table()

                orders_content_view()
                self._refresh_content = orders_content_view

    def _build_filters(self) -> None:
        """Filters: department, study type, graduation year, semester. Each clears with (×)."""
        try:
            depts = {d["id"]: d.get("name_ar") or "" for d in self.dept_repo.get_all() or []}
        except Exception:
            depts = {}
        try:
            years = sorted({int(r["graduation_year"]) for r in self.repo.get_all(limit=1000, offset=0) or []
                            if str(r.get("graduation_year") or "").isdigit()}, reverse=True)
        except Exception:
            years = []

        def _set(key):
            def handler(e):
                self.filters[key] = e.value
                self.current_offset = 0
                self._render_content()
            return handler

        def _select(key, label, options, width="w-40"):
            sel = UI.select(label, options, value=None, on_change=_set(key)).props("clearable dense").classes(
                width, remove="w-full")
            self._filter_inputs[key] = sel

        with ui.row().classes("w-full items-center gap-2 flex-wrap"):
            _select("department_id", "القسم", depts, "w-48")
            _select("study_type", "نوع الدراسة", STUDY_TYPE_OPTIONS, "w-32")
            _select("graduation_year", "سنة التخرج", {y: str(y) for y in years}, "w-32")
            _select("graduation_semester", "الفصل", SEMESTER_OPTIONS, "w-36")
            UI.ghost_button("مسح الكل", icon="filter_alt_off", on_click=self.clear_filters)

    def clear_filters(self) -> None:
        self.filters = {}
        for inp in self._filter_inputs.values():
            inp.set_value(None)
        if getattr(self, "_search_box", None):
            self._search_box.set_value("")
        self.search_term = ""
        self.current_offset = 0
        self._render_content()

    def _render_content(self):
        """Trigger view refresh."""
        if hasattr(self, "_refresh_content"):
            self._refresh_content.refresh()

    def _get_filtered_orders(self) -> list[dict]:
        """All orders (newest first, from the local copy), filtered by the search text."""
        try:
            orders = self.repo.get_all(limit=1000, offset=0) or []
        except Exception as err:
            log.warning(f"Failed to fetch graduation orders: {err}")
            orders = []

        return filter_orders(orders, self.search_term, self.filters)

    def _build_orders_table(self):
        orders = self._get_filtered_orders()
        total = len(orders)
        if not orders:
            if self.search_term or any(v not in (None, "") for v in self.filters.values()):
                UI.empty_state("لا يوجد أمر مطابق", "غيّر البحث أو اضغط «مسح الكل».", icon="search_off")
            else:
                UI.empty_state("لا توجد أوامر تخرج بعد", "أضف أول أمر ثم اربط به الطلاب.", icon="school",
                               action_text="إضافة أمر تخرج", on_action=lambda: self.show_edit_view(mode="add"))
            return

        self.current_offset = min(self.current_offset, (total - 1) // self.current_limit * self.current_limit)
        page_rows = orders[self.current_offset:self.current_offset + self.current_limit]
        rows = []
        for r in page_rows:
            st_raw = normalize_study_type(r.get("study_type")) or ""
            sem_raw = str(r.get("graduation_semester") or "").lower()
            rows.append({
                "id": r["id"],
                "order_number": r.get("order_number") or "—",
                "order_date": r.get("order_date") or "—",
                "dept": r.get("dept_name_ar") or "جميع الأقسام",
                "year": format_academic_year(r.get("graduation_year")) or r.get("graduation_year") or "—",
                "term": " • ".join(x for x in (STUDY_TYPE_OPTIONS.get(st_raw, ""), SEMESTER_OPTIONS.get(sem_raw, "")) if x) or "—",
                "linked": r.get("linked_count", 0) or 0,
                "raw": r,
            })

        table = UI.data_table([
            {"name": "order_number", "label": "رقم الأمر", "field": "order_number", "align": "right"},
            {"name": "order_date", "label": "تاريخ الأمر", "field": "order_date"},
            {"name": "dept", "label": "القسم", "field": "dept"},
            {"name": "year", "label": "الدفعة", "field": "year"},
            {"name": "term", "label": "الدراسة والفصل", "field": "term"},
            {"name": "linked", "label": "الطلاب المرتبطون", "field": "linked"},
            {"name": "actions", "label": "", "field": "actions"},
        ], rows, clickable=True)
        # Order number and date are what people look for: make them stand out
        table.add_slot("body-cell-order_number", """
            <q-td :props="props"><span class="font-bold app-text-primary text-base" dir="ltr">{{ props.value }}</span></q-td>
        """)
        table.add_slot("body-cell-order_date", """
            <q-td :props="props"><span class="font-semibold app-text-primary" dir="ltr">{{ props.value }}</span></q-td>
        """)
        table.add_slot("body-cell-actions", """
            <q-td :props="props" auto-width>
                <q-btn flat round dense icon="delete" class="app-btn-danger-icon" aria-label="حذف الأمر"
                       @click.stop="$parent.$emit('delete_order', props.row)">
                    <q-tooltip>حذف الأمر</q-tooltip>
                </q-btn>
            </q-td>
        """)
        table.on("rowClick", lambda e: self.show_edit_view(row=e.args[1].get("raw"), mode="edit"))
        table.on("delete_order", lambda e: self.confirm_delete(e.args.get("raw") or e.args))

        UI.paginator(total, self.current_offset // self.current_limit + 1, self.current_limit, self._go_to_page)

    def _go_to_page(self, page: int):
        self.current_offset = max(0, (int(page) - 1) * self.current_limit)
        self._render_content()

    # ── VIEW 2: Combined Full Page View (Edit Order + Link/Unlink Students) ─────
    def show_edit_view(self, row: dict | None = None, mode: str = "add"):
        """
        Full Page View for Editing/Adding an Order AND Managing Linked Students in one single view.
        No pop-up dialogs!
        """
        self.container.clear()

        existing_data = row or {}
        oid = existing_data.get("id")

        try:
            depts = self.dept_repo.get_all() or []
            dept_opts = {d["id"]: d.get('name_ar', '') for d in depts} if depts else {1: "قسم علوم الحاسوب"}
        except Exception:
            dept_opts = {1: "قسم علوم الحاسوب"}

        with self.container:
            with UI.card().classes("flex-1 gap-6"):

                # ── Header: back, then which order this is ──────────────────
                with ui.row().classes("w-full items-center gap-2 no-wrap"):
                    UI.back_button(self.show_list_view)
                    title_text = "إضافة أمر تخرج جديد" if mode == "add" else f"أمر التخرج {existing_data.get('order_number', '')}"
                    ui.label(title_text).classes("app-page-title")

                # Order details, then the student linker (the page scrolls as one)
                with ui.column().classes("w-full gap-6"):
                    
                    # ── SECTION 1: Order Details Form ─────────────────────────
                    with UI.card().classes("w-full p-5 gap-4 rounded-xl border border-[var(--border-default)] bg-[var(--bg-card)] shrink-0"):
                        ui.label("بيانات أمر التخرج").classes("app-section-title")

                        # Row 1: Order Number & Date
                        with ui.row().classes("w-full gap-4"):
                            order_num_inp = UI.text_input(
                                "رقم الأمر",
                                value=existing_data.get("order_number", "") if existing_data else "",
                                placeholder="مثال: 18515/13/2"
                            ).classes("flex-1 text-sm")

                            order_date_inp = UI.date_input(
                                "تاريخ الأمر",
                                value=existing_data.get("order_date", "") if existing_data else "",
                            ).classes("flex-1 text-sm")

                        # What will be saved: the 5-digit part first, whatever the typing direction
                        from utils.order_number import ltr, normalize_order_number
                        order_preview = ui.label("").classes("text-xs -mt-2").props('dir="rtl"')

                        def _refresh_order_preview(_=None):
                            norm = normalize_order_number(order_num_inp.value)
                            if not norm.value:
                                order_preview.set_text("")
                            elif norm.needs_review:
                                order_preview.set_text(f"تحقق من الرقم: لم يُعرف الجزء الرئيسي (4 أو 5 مراتب) — سيُحفظ كما كُتب: {ltr(norm.value)}")
                                order_preview.classes(replace="text-xs -mt-2 text-orange-700")
                            else:
                                order_preview.set_text(f"سيُحفظ هكذا: {ltr(norm.value)}")
                                order_preview.classes(replace="text-xs -mt-2 app-text-secondary")

                        order_num_inp.on_value_change(_refresh_order_preview)
                        _refresh_order_preview()

                        # Row 2: Academic Details (Dept, Study Type, Year, Semester)
                        with ui.row().classes("w-full gap-4"):
                            def_dept = existing_data.get("department_id") if existing_data else (list(dept_opts.keys())[0] if dept_opts else 1)
                            dept_sel = UI.select("القسم", dept_opts, value=def_dept).classes("flex-1 text-sm")

                            def_st = (normalize_study_type(existing_data.get("study_type")) if existing_data else None) or "morning"
                            st_sel = UI.select("نوع الدراسة", STUDY_TYPE_OPTIONS, value=def_st).classes("flex-1 text-sm")

                        with ui.row().classes("w-full gap-4"):
                            # Stored as the first year (int column); shown and typed as 2025/2026
                            grad_yr_inp = UI.academic_year_input(
                                "سنة التخرج (الدفعة)",
                                value=str(existing_data.get("graduation_year", "")) if existing_data and existing_data.get("graduation_year") else "",
                            ).classes("flex-1 text-sm")

                            def_sem = existing_data.get("graduation_semester", "first") if existing_data else "first"
                            sem_sel = UI.select("فصل التخرج", SEMESTER_OPTIONS, value=def_sem).classes("flex-1 text-sm")

                        # Row 3: Student Count & Notes
                        with ui.row().classes("w-full gap-4"):
                            num_st_inp = UI.text_input(
                                "عدد الطلاب في أمر التخرج",
                                value=str(existing_data.get("num_students", "")) if existing_data and existing_data.get("num_students") else "",
                                placeholder="اختياري"
                            ).classes("flex-1 text-sm")

                            notes_inp = UI.text_input(
                                "ملاحظات",
                                value=existing_data.get("notes", "") if existing_data else "",
                                placeholder="اختياري"
                            ).classes("flex-1 text-sm")

                        # Save Order Details Button
                        with ui.row().classes("w-full justify-end gap-3 pt-2 border-t border-[var(--border-default)]"):
                            def save_order_action():
                                onum = normalize_order_number(order_num_inp.value).value
                                if not onum:
                                    ui.notify("رقم الأمر مطلوب", type="warning")
                                    return

                                odate_raw = order_date_inp.value.strip() if order_date_inp.value else ""
                                ok, formatted_date = validate_and_format_date(odate_raw, "تاريخ الأمر")
                                if not ok:
                                    return

                                from utils.date_parsing import academic_year_start, format_academic_year
                                gyr_start = academic_year_start(grad_yr_inp.value)
                                if not gyr_start:
                                    ui.notify("سنة التخرج مطلوبة — اكتبها مثل 2025 أو 2025/2026", type="warning")
                                    return
                                grad_yr_inp.value = format_academic_year(gyr_start)
                                gyr_str = str(gyr_start)

                                num_st_val = int(num_st_inp.value.strip()) if num_st_inp.value and num_st_inp.value.strip().isdigit() else None

                                payload = {
                                    "order_number": onum,
                                    "order_date": formatted_date or odate_raw,
                                    "department_id": dept_sel.value if isinstance(dept_sel.value, int) else 1,
                                    "study_type": str(st_sel.value or "morning"),
                                    "graduation_year": int(gyr_str),
                                    "graduation_semester": str(sem_sel.value or "first"),
                                    "num_students": num_st_val,
                                    "notes": notes_inp.value.strip() if notes_inp.value else None,
                                }

                                try:
                                    if mode == "add":
                                        new_id = self.repo.insert(payload)
                                        ui.notify("تم إضافة أمر التخرج بنجاح", type="positive")
                                        # Switch to edit mode for newly created order so user can link students immediately
                                        payload["id"] = new_id
                                        self.show_edit_view(row=payload, mode="edit")
                                    else:
                                        self.repo.update(oid, payload)
                                        ui.notify("تم تعديل أمر التخرج بنجاح", type="positive")
                                except OfflineModeError as err:
                                    ui.notify(str(err), type="warning")
                                except Exception as err:
                                    log.error(f"Error saving order: {err}")
                                    ui.notify(f"تعذر حفظ الأمر: {err}", type="negative")

                            UI.primary_button("حفظ بيانات الأمر", icon="save", on_click=save_order_action)

                    # ── SECTION 2: students + scanned order (edit mode) ─────────
                    if mode == "edit" and oid:
                        self._build_order_workspace(oid, existing_data)

    # ── Confirm Delete ────────────────────────────────────────────────────────
    def confirm_delete(self, row: dict):
        oid = row["id"]
        order_num = row.get("order_number") or "—"
        linked_cnt = row.get("linked_count", 0) or 0

        def do_delete():
            try:
                self.repo.delete(oid)
                UI.notify(f"تم حذف الأمر ({order_num})", type="positive")
                self.show_list_view()
            except OfflineModeError as err:
                UI.notify(str(err), type="warning")
            except Exception as err:
                UI.notify(f"تعذر حذف الأمر: {err}", type="negative")

        from nicegui_ui.state import require_right
        if not require_right("orders:delete"):
            return
        UI.confirm_dialog(
            "حذف أمر التخرج",
            f"سيُحذف الأمر ({order_num}) ويُلغى ربط {linked_cnt} طالب به. لا يمكن التراجع عن ذلك.",
            "حذف الأمر",
            do_delete,
        )
