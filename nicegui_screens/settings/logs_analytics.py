# =============================================================================
# nicegui_screens/settings/logs_analytics.py — Settings: activity log and analytics
# =============================================================================

from nicegui import ui
import app_paths
from nicegui_ui.ui_components import UI


class LogsAnalyticsMixin:
    """System activity log viewer, analytics summary, audit-log clearing (part of SettingsScreen)."""

    def _section_system_logs(self) -> None:
        with UI.card():
            UI.card_header("سجلات حركة النظام", "terminal", icon_css="stat-text-amber")
            log_file = app_paths.data_path("logs", "system_log.txt")
            log_content = ""
            if log_file.exists():
                try:
                    with open(log_file, "r", encoding="utf-8") as f:
                        lines = f.readlines()
                        log_content = "".join(lines[-100:])
                except Exception:
                    log_content = "تعذر قراءة ملف السجلات"
            else:
                log_content = "لا يوجد سجل نشاطات حالياً"

            ui.textarea(value=log_content).classes("w-full h-48 font-mono text-xs bg-[var(--bg-main)] rounded-xl p-3").props("readonly")

    def _section_analytics(self) -> None:
        with UI.card():
            UI.card_header("تحليلات وإحصائيات النظام", "analytics", icon_css="stat-text-purple")
            with ui.grid(columns=4).classes("w-full gap-4"):
                UI.stat_card("إجمالي السجلات", "1,250+", "storage", variant="blue")
                UI.stat_card("الوثائق المصدرة", "340+", "description", variant="emerald")
                UI.stat_card("المستخدمين النشطين", "12", "people", variant="amber")
                UI.stat_card("حالة المزامنة المحلية", "100%", "cloud_done", variant="purple")

    def _do_clear_logs(self) -> None:
        try:
            self.s_repo.clear_audit_logs()
            ui.notify("تم مسح سجل التغييرات", type="info")
        except Exception as exc:
            ui.notify(f"تعذر مسح السجلات: {exc}", type="negative")

    def _section_user_activity(self) -> None:
        """Server log of sign-ins, sessions and actions (admin only; read only)."""
        from services import activity_log as al
        from utils.file_delivery import deliver_file

        state = {"offset": 0, "limit": 50, "total": 0}
        with UI.card():
            UI.card_header("سجل نشاط المستخدمين", "history", icon_css="stat-text-blue")
            UI.muted_label("الدخول والخروج والمحاولات الفاشلة وانتهاء الجلسات وكل عملية حفظ أو حذف، "
                           "مع الحاسبة والإصدار. يُحفظ على الخادم ولا يُمسح من البرنامج.")
            with ui.row().classes("w-full items-end gap-3 flex-wrap"):
                f_q = ui.input("بحث (المستخدم، الحاسبة، المسار)").classes("w-64").props("clearable dense")
                f_event = ui.select({"": "كل الأحداث", **al.EVENT_LABELS}, value="", label="الحدث")                     .classes("w-56").props("dense")
                f_from = ui.input("من تاريخ").props("type=date dense").classes("w-40")
                f_to = ui.input("إلى تاريخ").props("type=date dense").classes("w-40")
                ui.button("بحث", icon="search", on_click=lambda: _load(reset=True)).props("unelevated")
                ui.button("تصدير Excel", icon="download", on_click=lambda: _export()).props("flat")
            msg = ui.label("").classes("text-sm app-text-faint")
            table = ui.table(
                columns=[{"name": k, "label": t, "field": k, "align": "right"} for k, t in al.COLUMNS],
                rows=[], row_key="id").classes("w-full").props("dense flat wrap-cells")
            with ui.row().classes("w-full items-center justify-center gap-3"):
                b_prev = ui.button(icon="chevron_right", on_click=lambda: _page(-1)).props("flat round dense")
                pager = ui.label("")
                b_next = ui.button(icon="chevron_left", on_click=lambda: _page(1)).props("flat round dense")

        def _filters() -> dict:
            return {"event": f_event.value or None, "date_from": f_from.value or None,
                    "date_to": f_to.value or None, "q": (f_q.value or "").strip() or None}

        def _load(reset: bool = False) -> None:
            if reset:
                state["offset"] = 0
            data, err = al.fetch(limit=state["limit"], offset=state["offset"], **_filters())
            if data is None:
                msg.set_text(err)
                table.rows = []
                table.update()
                return
            state["total"] = data.get("total") or 0
            table.rows = data.get("rows") or []
            table.update()
            first = state["offset"] + 1 if state["total"] else 0
            last = min(state["offset"] + state["limit"], state["total"])
            pager.set_text(f"{first}–{last} من {state['total']}")
            msg.set_text("")
            b_prev.set_enabled(state["offset"] > 0)
            b_next.set_enabled(last < state["total"])

        def _page(step: int) -> None:
            state["offset"] = max(0, state["offset"] + step * state["limit"])
            _load()

        def _export() -> None:
            rows, err = al.fetch_all(**_filters())
            if err and not rows:
                ui.notify(err, type="negative")
                return
            deliver_file(al.build_workbook(rows), al.export_name(), auto_open=True)

        _load(reset=True)
