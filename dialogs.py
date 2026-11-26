#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modal dialogs for pi Manager — CustomTkinter version.

Visual contract for every dialog in this module
----------------------------------------------
* chrome     : ``Card`` surface + ``SectionHeader``, outer margin 20, inner pad 18
* spacing    : 10 between label and field, 14 between field groups
* typography : dialog title = ``TP_TITLE``, section = ``TP_SECTION``, body = ``TP_BODY``
* buttons    : ``SoftButton`` only, bottom-right aligned — primary rightmost,
               cancel to its left
* inputs     : ``SoftEntry`` / ``SoftSelect``
* lists      : ``DataTable`` (Treeview) + ``EmptyState`` when there is no data
* geometry   : window follows its content and is clamped into the screen work area
* lifecycle  : grab is paired (set once / released on close), ESC is bound exactly
               once, and keyboard focus is handed back to the main window
* threading  : worker threads never touch widgets — they only use ``post_ui``
"""

from __future__ import annotations

import json
import threading
import tkinter as tk
import tkinter.ttk as ttk
from typing import Any, Callable, Dict, List, Optional

import customtkinter as ctk

from api_manager import (
    API_TYPES,
    APIConfig,
    guess_image_support,
    model_supports_image,
)
from extension_manager import SettingsManager
from ui_theme import (
    C,
    TP_BODY,
    TP_CAPTION,
    TP_MICRO,
    TP_TITLE,
    Badge,
    Card,
    DataTable,
    Divider,
    EmptyState,
    SectionHeader,
    SoftButton,
    SoftEntry,
    SoftSelect,
    alert_dialog,
    confirm_dialog,
    glyph,
    icon_font,
    multi_select_models_dialog,
    post_ui,
)

# ── layout rhythm (single source of truth for every dialog) ──
OUTER_PAD = 20
INNER_PAD = 18
GAP_S = 10
GAP_M = 14


# ══════════════════════════════════════════════
#  Geometry helpers — keep dialogs inside the work area
# ══════════════════════════════════════════════

def _work_area(win=None):
    """(x, y, width, height) of the usable desktop (taskbar excluded on Windows)."""
    try:
        import ctypes

        class _Rect(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        rect = _Rect()
        ok = ctypes.windll.user32.SystemParametersInfoW(
            0x0030, 0, ctypes.byref(rect), 0  # SPI_GETWORKAREA
        )
        if ok:
            w = int(rect.right - rect.left)
            h = int(rect.bottom - rect.top)
            if w > 320 and h > 240:
                return int(rect.left), int(rect.top), w, h
    except Exception:
        pass
    try:
        sw = int(win.winfo_screenwidth()) if win is not None else 1920
        sh = int(win.winfo_screenheight()) if win is not None else 1080
    except Exception:
        sw, sh = 1920, 1080
    return 0, 0, sw, max(240, sh - 72)


def _clamp_size(win, want_w: int, want_h: int, margin: int = 28):
    """Shrink a wanted size so it always fits inside the work area."""
    _wx, _wy, ww, wh = _work_area(win)
    w = max(320, min(int(want_w), max(320, ww - margin)))
    h = max(220, min(int(want_h), max(220, wh - margin)))
    return w, h


def _center_box(win, w: int, h: int, master=None):
    """Center over ``master`` (or the screen) and clamp into the work area."""
    wx, wy, ww, wh = _work_area(win)
    x = y = None
    anchor = master if master is not None else getattr(win, "master_app", None)
    try:
        if anchor is not None and anchor.winfo_exists() and anchor.winfo_ismapped():
            mw = max(int(anchor.winfo_width()), 1)
            mh = max(int(anchor.winfo_height()), 1)
            x = int(anchor.winfo_rootx()) + (mw - w) // 2
            y = int(anchor.winfo_rooty()) + (mh - h) // 2
    except Exception:
        x = y = None
    if x is None or y is None:
        x = wx + (ww - w) // 2
        y = wy + (wh - h) // 2
    lo_x, hi_x = wx + 12, wx + ww - w - 12
    lo_y, hi_y = wy + 12, wy + wh - h - 12
    x = min(max(int(x), lo_x), max(lo_x, hi_x))
    y = min(max(int(y), lo_y), max(lo_y, hi_y))
    return x, y


def _place_window(win, want_w: int, want_h: int, master=None):
    """Resize + center a plain Toplevel in one call."""
    try:
        win.update_idletasks()
    except Exception:
        pass
    w, h = _clamp_size(win, want_w, want_h)
    x, y = _center_box(win, w, h, master)
    try:
        win.geometry(f"{w}x{h}+{x}+{y}")
    except Exception:
        pass
    return w, h


def _focusable(widget):
    """Widget that should keep keyboard focus after the click-to-activate step."""
    if widget is None:
        return None
    for kind in (ctk.CTkEntry, ctk.CTkTextbox, tk.Entry, tk.Text, ttk.Treeview):
        try:
            if isinstance(widget, kind):
                return widget
        except Exception:
            continue
    return None


def _ctx_text(value) -> str:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return "—"
    if n <= 0:
        return "—"
    return f"{n // 1000}K" if n >= 1000 else str(n)


def _enrich_models(models) -> List[dict]:
    """Annotate a remote /models payload with a first-guess image capability.

    The picker reads ``compat.supportsImages`` (via ``api_manager.
    model_supports_image``); remote payloads rarely carry it, so seed it from
    the model-id heuristic and let the user flip it in the picker.
    """
    out: List[dict] = []
    for m in models or []:
        if isinstance(m, dict):
            item = dict(m)
            mid = str(item.get("id") or "").strip()
        else:
            mid = str(m or "").strip()
            item = {"id": mid, "name": mid}
        if not mid:
            continue
        compat = dict(item.get("compat") or {}) if isinstance(item.get("compat"), dict) else {}
        if "supportsImages" not in compat:
            compat["supportsImages"] = bool(guess_image_support(mid))
        item["compat"] = compat
        out.append(item)
    return out


def _field_label(parent, text: str, hint: str = ""):
    """Small bold caption above a field, optional muted hint on its right."""
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", pady=(0, 4))
    ctk.CTkLabel(
        row, text=text,
        font=ctk.CTkFont(size=TP_CAPTION, weight="bold"),
        text_color=C["text2"], anchor="w",
    ).pack(side="left")
    if hint:
        ctk.CTkLabel(
            row, text=hint, font=ctk.CTkFont(size=TP_MICRO), text_color=C["faint"],
        ).pack(side="left", padx=(8, 0))
    return row


# ══════════════════════════════════════════════
#  SoftModal — shared modal chrome
# ══════════════════════════════════════════════

class SoftModal(ctk.CTkToplevel):
    """Modern centered modal dialog.

    Public API kept for compatibility: ``SoftModal(master, title, width,
    height, on_close)``, ``.body``, ``.result``, ``.toast_host()``.
    """

    OUTER_PAD = OUTER_PAD
    INNER_PAD = INNER_PAD

    def __init__(
        self,
        master,
        title: str,
        width: int = 980,
        height: int = 680,
        on_close: Optional[Callable[[], None]] = None,
        icon: str = "",
    ):
        super().__init__(master)
        # Hidden until the content is built, so no white flash / jumpy geometry.
        try:
            self.withdraw()
        except Exception:
            pass

        self.master_app = master
        self.on_close_cb = on_close
        self.result = None
        self._closed = False
        self._grab_owned = False
        self._esc_bind_id: Optional[str] = None
        self._want_w = int(width)
        self._want_h = int(height)
        self._min_w = 420
        self._min_h = 300
        self._icon = icon or "info"
        self._foot_packed = False
        self._foot_btnrow: Optional[ctk.CTkFrame] = None
        self._ox = 0
        self._oy = 0

        try:
            self.title(title)
        except Exception:
            pass
        self.transient(master)
        self.overrideredirect(True)
        self.resizable(False, False)
        self.configure(fg_color=C["bg"])
        try:
            self.attributes("-topmost", True)
        except Exception:
            pass

        # ── surface ──
        self.card = Card(self, pad=0, shadow=True)
        self.card.pack(fill="both", expand=True, padx=OUTER_PAD, pady=OUTER_PAD)
        host = self.card.inner

        # ── header: icon + TP_TITLE + close ──
        self.head = ctk.CTkFrame(host, fg_color="transparent")
        self.head.pack(fill="x", padx=INNER_PAD, pady=(14, 12))
        self.icon_lbl = tk.Label(
            self.head, text=glyph(self._icon), font=icon_font(TP_TITLE),
            fg=C["accent"], bg=C["card"], highlightthickness=0, bd=0,
        )
        self.icon_lbl.pack(side="left", padx=(0, GAP_S))
        self.title_lbl = ctk.CTkLabel(
            self.head, text=title,
            font=ctk.CTkFont(size=TP_TITLE, weight="bold"),
            text_color=C["text"], anchor="w",
        )
        self.title_lbl.pack(side="left")
        self.close_btn = ctk.CTkButton(
            self.head, text="✕", width=34, height=30, corner_radius=8,
            fg_color="transparent", hover_color=C["danger_bg"],
            text_color=C["muted"], font=ctk.CTkFont(size=13, weight="bold"),
            command=self._close,
        )
        self.close_btn.pack(side="right")

        Divider(host).pack(fill="x", padx=INNER_PAD)

        # ── body: subclasses build here ──
        self.body = ctk.CTkFrame(host, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=INNER_PAD, pady=INNER_PAD)

        # ── footer frame (packed on demand, before the body) ──
        self.foot = ctk.CTkFrame(host, fg_color="transparent")

        # ── draggable header ──
        for w in (self.head, self.title_lbl, self.icon_lbl):
            try:
                w.bind("<Button-1>", self._drag_start, add="+")
                w.bind("<B1-Motion>", self._drag_move, add="+")
            except Exception:
                pass

        # ── lifecycle bindings (each exactly once) ──
        self._esc_bind_id = self.bind("<Escape>", self._on_escape, add="+")
        self.bind("<FocusIn>", self._on_focus_in, add="+")
        self.bind("<Button-1>", self._on_any_click, add="+")
        self.protocol("WM_DELETE_WINDOW", self._close)

        self.after_idle(self._present)

    # ── window presentation ──────────────────────────────

    def _present(self):
        if self._closed:
            return
        try:
            self.update_idletasks()
            req_w = int(self.winfo_reqwidth())
            req_h = int(self.winfo_reqheight())
        except Exception:
            req_w = req_h = 0
        want_w = max(self._want_w, min(req_w, 1400), self._min_w)
        want_h = max(self._want_h, min(req_h, 1100), self._min_h)
        _place_window(self, want_w, want_h, self.master_app)
        try:
            self.deiconify()
        except Exception:
            pass
        self._raise()
        try:
            self.focus_force()
        except Exception:
            pass
        # Grab only after the window is mapped + focused: grabbing a withdrawn
        # window is what leaked a grab on Windows and killed typing afterwards.
        try:
            self.after(60, self._acquire_grab)
        except Exception:
            pass

    def _raise(self):
        try:
            if self._closed or not self.winfo_exists():
                return
            self.lift()
            self.attributes("-topmost", True)
        except Exception:
            pass

    # ── grab handling (paired set / release) ─────────────

    def _acquire_grab(self):
        if self._closed or self._grab_owned:
            return
        try:
            current = self.grab_current()
        except Exception:
            current = None
        if current is not None and current is not self:
            return  # a nested dialog owns the grab — leave it alone
        try:
            self.grab_set()
            self._grab_owned = True
        except Exception:
            self._grab_owned = False

    def _release_grab(self):
        try:
            owns = self.grab_current() is self
        except Exception:
            owns = False
        self._grab_owned = False
        if not owns:
            return
        try:
            self.grab_release()
        except Exception:
            pass

    def _restore_master_focus(self):
        app = self.master_app
        if app is None:
            return
        try:
            if app.winfo_exists():
                app.lift()
                app.focus_set()
        except Exception:
            pass

    # ── events ──────────────────────────────────────────

    def _on_focus_in(self, _event=None):
        # Never grab here: re-grabbing on every FocusIn fights the OS focus
        # (that made entries stop accepting input after alt-tab).
        self._raise()

    def _on_any_click(self, event=None):
        """overrideredirect windows are not activated by the OS on click."""
        if self._closed:
            return None
        try:
            self.focus_force()
        except Exception:
            pass
        target = _focusable(getattr(event, "widget", None))
        if target is not None and target is not self:
            try:
                self.after_idle(lambda w=target: self._give_focus(w))
            except Exception:
                pass
        return None

    @staticmethod
    def _give_focus(widget):
        try:
            if widget.winfo_exists():
                widget.focus_set()
        except Exception:
            pass

    def _on_escape(self, _event=None):
        if self._closed:
            return None
        try:
            if self.grab_current() not in (None, self):
                return None  # a nested dialog is on top — it handles ESC
        except Exception:
            pass
        self._close()
        return "break"

    def _drag_start(self, event):
        try:
            self._ox = event.x_root - self.winfo_x()
            self._oy = event.y_root - self.winfo_y()
        except Exception:
            pass
        return None

    def _drag_move(self, event):
        wx, wy, ww, wh = _work_area(self)
        x = max(wx, min(event.x_root - self._ox, wx + ww - 80))
        y = max(wy, min(event.y_root - self._oy, wy + wh - 40))
        try:
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass
        return None

    def _close(self):
        if self._closed:
            return
        self._closed = True

        self._release_grab()
        if self._esc_bind_id:
            try:
                self.unbind("<Escape>", self._esc_bind_id)
            except Exception:
                pass
            self._esc_bind_id = None

        cb = self.on_close_cb
        self.on_close_cb = None
        try:
            self.destroy()
        except Exception:
            pass

        self._cleanup()
        # Hand the keyboard back — otherwise the main window stays unfocusable.
        self._restore_master_focus()

        if cb:
            try:
                cb()
            except Exception:
                pass

    def _cleanup(self):
        """Subclass hook, called once right after the window is destroyed."""

    # ── helpers ─────────────────────────────────────────

    def footer(self):
        """Footer button row, reserved under the body (packed before it)."""
        if not self._foot_packed:
            self.foot.pack(
                side="bottom", fill="x", padx=self.INNER_PAD,
                pady=(GAP_S, self.INNER_PAD), before=self.body,
            )
            Divider(self.foot).pack(fill="x", pady=(0, GAP_M))
            self._foot_btnrow = ctk.CTkFrame(self.foot, fg_color="transparent")
            self._foot_btnrow.pack(fill="x")
            self._foot_packed = True
        return self._foot_btnrow

    def set_title(self, text: str):
        try:
            self.title_lbl.configure(text=text)
            self.title(text)
        except Exception:
            pass

    def toast_host(self):
        app = self.master_app
        if app is not None and hasattr(app, "toast"):
            return app
        return self

    def toast(self, text: str, kind: str = "info"):
        try:
            self.toast_host().toast(text, kind)
        except Exception:
            pass

    # ── nested dialogs: hand the grab over, then take it back ──

    def _nested_alert(self, title: str, message: str, kind: str = "info"):
        self._release_grab()
        try:
            alert_dialog(self, title, message, kind)
        except Exception:
            pass
        finally:
            self._acquire_grab()

    def _nested_confirm(self, title: str, message: str) -> bool:
        self._release_grab()
        try:
            return bool(confirm_dialog(self, title, message))
        except Exception:
            return False
        finally:
            self._acquire_grab()


# ══════════════════════════════════════════════
#  Provider settings + model management
# ══════════════════════════════════════════════

class ProviderManageDialog(SoftModal):
    """Combined provider settings + model management dialog."""

    # Same (master, mode, provider) may only own one live dialog.
    _LIVE: Dict[str, "ProviderManageDialog"] = {}
    THINK_LEVELS = [
        ("", "默认（不设置）"),
        ("off", "off（关闭）"),
        ("minimal", "minimal（极简）"),
        ("low", "low（低）"),
        ("medium", "medium（中）"),
        ("high", "high（高）"),
        ("xhigh", "xhigh（极高）"),
        ("max", "max（最大）"),
    ]
    THINK_KEYS = ("off", "minimal", "low", "medium", "high", "xhigh", "max")
    INPUT_OPTIONS = [
        ("text", '["text"] 仅文本'),
        ("text-image", '["text","image"] 文本+图片'),
    ]

    def __init__(
        self,
        master,
        api: APIConfig,
        settings: SettingsManager,
        provider_name: str = "",
        mode: str = "edit",
        on_saved: Optional[Callable[[str], None]] = None,
        on_close: Optional[Callable[[], None]] = None,
    ):
        self._singleton_key = f"{id(master)}::{mode}::{provider_name}"
        stale = ProviderManageDialog._LIVE.get(self._singleton_key)
        if stale is not None and stale is not self:
            try:
                if stale.winfo_exists():
                    stale._close()
            except Exception:
                pass

        title = "新建提供商" if mode == "new" else f"管理提供商 · {provider_name or ''}"
        super().__init__(
            master, title=title, width=1040, height=800,
            on_close=on_close, icon="api",
        )
        self._min_w, self._min_h = 880, 600

        self.api = api
        self.settings = settings
        self.mode = mode
        self.on_saved = on_saved
        self.provider_name = provider_name or ""
        self.original_provider_name = self.provider_name
        self.selected_model = ""
        self._fetching = False
        self._pinging = False
        self._key_visible = False
        self.delete_btn: Optional[SoftButton] = None

        self.body.grid_columnconfigure(0, weight=4, uniform="pmc")
        self.body.grid_columnconfigure(1, weight=5, uniform="pmc")
        self.body.grid_rowconfigure(0, weight=1)

        left = Card(self.body, pad=INNER_PAD)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, GAP_S))
        right = Card(self.body, pad=INNER_PAD)
        right.grid(row=0, column=1, sticky="nsew", padx=(GAP_S, 0))

        self._build_form(left.inner)
        self._build_models(right.inner)
        self._build_footer()
        self._sync_actions()

        ProviderManageDialog._LIVE[self._singleton_key] = self

        if self.provider_name and mode != "new":
            self._load_provider(self.provider_name)
        else:
            self._reload_models("")

    def _cleanup(self):
        ProviderManageDialog._LIVE.pop(self._singleton_key, None)

    # ── left: provider form ─────────────────────────────

    def _build_form(self, parent):
        SectionHeader(
            parent, "提供商配置", hint="保存后即可管理模型", icon="settings",
        ).pack(fill="x", pady=(0, GAP_M))

        _field_label(parent, "名称", "唯一标识")
        self.name_entry = SoftEntry(parent, placeholder="例如 openai")
        self.name_entry.pack(fill="x", pady=(0, GAP_M))

        _field_label(parent, "API Key", "保存在本机")
        key_row = ctk.CTkFrame(parent, fg_color="transparent")
        key_row.pack(fill="x", pady=(0, GAP_M))
        self.key_entry = SoftEntry(key_row, placeholder="sk-…", show="•")
        self.key_entry.pack(side="left", fill="x", expand=True)
        self.key_toggle_btn = SoftButton(
            key_row, "显示", self._toggle_key_visibility, kind="ghost",
            compact=True, icon="key",
        )
        self.key_toggle_btn.pack(side="left", padx=(GAP_S, 0))

        _field_label(parent, "Base URL", "OpenAI 兼容网关")
        self.url_entry = SoftEntry(parent, placeholder="https://api.openai.com/v1")
        self.url_entry.pack(fill="x", pady=(0, GAP_M))

        _field_label(parent, "API 类型")
        self.api_select = SoftSelect(
            parent, options=list(API_TYPES), value="openai-completions",
        )
        self.api_select.pack(fill="x")

        ctk.CTkLabel(
            parent,
            text="提示：名称 + API Key 填好后可直接「获取远端模型」，\n"
                 "在批量选择器里勾选模型并标记图片（vision）能力。",
            font=ctk.CTkFont(size=TP_MICRO), text_color=C["faint"],
            justify="left", anchor="w", wraplength=300,
        ).pack(fill="x", pady=(GAP_M, 0))

    # ── right: model list + field editor ────────────────

    def _build_models(self, parent):
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 4))
        SectionHeader(hdr, "模型列表", icon="grid").pack(side="left")
        self.model_count_badge = Badge(hdr, "0 个模型", tone="accent")
        self.model_count_badge.pack(side="right")

        ctk.CTkLabel(
            parent,
            text="双击行可切换图片输入能力；批量导入请用「获取远端模型」。",
            font=ctk.CTkFont(size=TP_MICRO), text_color=C["faint"],
            anchor="w", justify="left",
        ).pack(fill="x", pady=(0, GAP_S))

        add_row = ctk.CTkFrame(parent, fg_color="transparent")
        add_row.pack(fill="x", pady=(0, GAP_S))
        self.model_entry = SoftEntry(add_row, placeholder="模型 ID（例如 gpt-4o）")
        self.model_entry.pack(side="left", fill="x", expand=True)
        self.model_entry.bind(
            "<Return>", lambda _e: (self._add_model(), "break")[1], add="+",
        )
        SoftButton(
            add_row, "添加", self._add_model, kind="primary", compact=True, icon="add",
        ).pack(side="left", padx=(6, 0))
        SoftButton(
            add_row, "删除", self._remove_model, kind="danger", compact=True, icon="delete",
        ).pack(side="left", padx=(4, 0))
        self.ping_btn = SoftButton(
            add_row, "测活", self._ping_model, kind="ghost", compact=True, icon="bolt",
        )
        self.ping_btn.pack(side="left", padx=(4, 0))

        holder = ctk.CTkFrame(parent, fg_color="transparent")
        holder.pack(fill="both", expand=True)
        self.table_holder = holder
        self.model_table = DataTable(
            holder,
            columns=["模型 ID", "名称", "上下文", "推理", "图片"],
            col_weights=[4, 3, 2, 1, 2],
            min_widths=[150, 120, 80, 64, 92],
            row_h=38,
            on_select=self._on_model_select,
            on_double_click=self._toggle_model_image,
        )
        self.model_table.pack(fill="both", expand=True)
        self.model_empty = EmptyState(
            holder,
            title="还没有模型",
            desc="输入模型 ID 手动添加，或点「获取远端模型」一次性批量导入，\n"
                 "并在选择器里标记图片（vision）能力。",
            icon="api",
        )

        editor = ctk.CTkFrame(parent, fg_color="transparent")
        editor.pack(fill="x", pady=(GAP_M, 0))
        Divider(editor).pack(fill="x", pady=(0, GAP_S))
        SectionHeader(editor, "模型字段编辑", hint="先选中一行", icon="edit").pack(
            fill="x", pady=(0, GAP_S)
        )

        input_row = ctk.CTkFrame(editor, fg_color="transparent")
        input_row.pack(fill="x", pady=(0, GAP_S))
        ctk.CTkLabel(
            input_row, text="输入类型", font=ctk.CTkFont(size=TP_CAPTION),
            text_color=C["muted"],
        ).pack(side="left", padx=(0, GAP_S))
        self.input_sel = SoftSelect(
            input_row, options=list(self.INPUT_OPTIONS), value="text", width=230,
        )
        self.input_sel.pack(side="left")

        think_row = ctk.CTkFrame(editor, fg_color="transparent")
        think_row.pack(fill="x", pady=(0, GAP_S))
        ctk.CTkLabel(
            think_row, text="思考强度", font=ctk.CTkFont(size=TP_CAPTION),
            text_color=C["muted"],
        ).pack(side="left", padx=(0, GAP_S))
        self.think_sel = SoftSelect(
            think_row, options=list(self.THINK_LEVELS), value="", width=230,
        )
        self.think_sel.pack(side="left")
        ctk.CTkLabel(
            think_row, text="= 该模型默认思考强度",
            font=ctk.CTkFont(size=TP_MICRO), text_color=C["faint"],
        ).pack(side="left", padx=(GAP_S, 0))

        self.tlm_entry = SoftEntry(
            editor, placeholder='thinkingLevelMap JSON（可留空）',
        )
        self.tlm_entry.pack(fill="x", pady=(0, GAP_S))

        save_row = ctk.CTkFrame(editor, fg_color="transparent")
        save_row.pack(fill="x")
        self.edit_model_id_lbl = ctk.CTkLabel(
            save_row, text="未选中模型", font=ctk.CTkFont(size=TP_MICRO),
            text_color=C["faint"], anchor="w",
        )
        self.edit_model_id_lbl.pack(side="left", fill="x", expand=True)
        SoftButton(
            save_row, "保存字段", self._save_model_fields, kind="primary",
            compact=True, icon="save",
        ).pack(side="right")

    # ── footer actions ──────────────────────────────────

    def _build_footer(self):
        row = self.footer()
        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left")
        self.delete_btn = SoftButton(
            left, "删除提供商", self._delete, kind="danger", icon="delete",
        )
        self.delete_btn.pack(side="left")

        # primary rightmost, cancel to its left
        SoftButton(row, "保存", self._save, kind="primary", icon="save").pack(side="right")
        SoftButton(
            row, "获取远端模型", self._fetch_models, kind="outline", icon="download",
        ).pack(side="right", padx=(0, GAP_S))
        SoftButton(row, "取消", self._close, kind="ghost").pack(
            side="right", padx=(0, GAP_S)
        )

    def _sync_actions(self):
        try:
            if self.delete_btn is not None and self.delete_btn.winfo_exists():
                self.delete_btn.configure(
                    state="normal" if self.provider_name else "disabled"
                )
        except Exception:
            pass
        if self.provider_name:
            self.set_title(f"管理提供商 · {self.provider_name}")
        elif self.mode == "new":
            self.set_title("新建提供商")

    def _current_api_type(self) -> str:
        label = self.api_select.get()
        for val, lbl in API_TYPES:
            if lbl == label:
                return val
        return "openai-completions"

    # ── load / render ───────────────────────────────────

    def _load_provider(self, name: str):
        p = self.api.get_provider(name)
        if not p:
            return
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, name)
        self.key_entry.delete(0, "end")
        self.key_entry.insert(0, p.get("apiKey", ""))
        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, p.get("baseUrl", ""))

        api_val = p.get("api", "openai-completions")
        for val, label in API_TYPES:
            if val == api_val:
                self.api_select.set(label)
                break
        self.provider_name = name
        self.original_provider_name = name
        self._key_visible = False
        try:
            self.key_entry.configure(show="•")
        except Exception:
            pass
        self.key_toggle_btn.configure(text="显示")
        self._sync_actions()
        self._reload_models(name)

    def _reload_models(self, provider: str):
        models = self.api.list_models(provider) if provider else []
        rows = []
        for m in models:
            mid = str(m.get("id") or "")
            rows.append({
                "values": [
                    mid,
                    str(m.get("name") or mid),
                    _ctx_text(m.get("contextWindow")),
                    "是" if m.get("reasoning") else "否",
                    "文本+图片" if model_supports_image(m) else "仅文本",
                ],
                "payload": m,
            })
        self._set_rows(rows)
        self._set_count(len(models))

        current = next((m for m in models if str(m.get("id")) == self.selected_model), None)
        if current is not None:
            self._fill_model_editor(current)
        else:
            self.selected_model = ""
            self._clear_model_editor()

    def _set_rows(self, rows):
        table = getattr(self, "model_table", None)
        empty = getattr(self, "model_empty", None)
        if table is None or empty is None:
            return
        try:
            if not table.winfo_exists():
                return
            table.set_rows(rows)
            if rows:
                empty.pack_forget()
                table.pack(fill="both", expand=True)
            else:
                table.pack_forget()
                empty.pack(fill="both", expand=True)
        except Exception:
            pass

    def _set_count(self, count: int):
        try:
            if self.model_count_badge is not None and self.model_count_badge.winfo_exists():
                self.model_count_badge.label.configure(text=f"{count} 个模型")
        except Exception:
            pass

    def _on_model_select(self, row: dict):
        if not row:
            return
        m = row.get("payload") or {}
        self.selected_model = str(m.get("id") or "")
        self._fill_model_editor(m)

    def _fill_model_editor(self, m: dict):
        mid = str(m.get("id") or "")
        self.selected_model = mid
        inp = m.get("input")
        has_image = model_supports_image(m)
        try:
            self.input_sel.set(
                "text-image"
                if has_image or (isinstance(inp, list) and "image" in inp)
                else "text"
            )
        except Exception:
            pass

        tlm = m.get("thinkingLevelMap")
        tlm_txt = ""
        default_think = ""
        if isinstance(tlm, dict) and tlm:
            tlm_txt = json.dumps(tlm, ensure_ascii=False)
            for lvl in self.THINK_KEYS:
                if tlm.get(lvl) is not None:
                    default_think = lvl
                    break
        try:
            self.think_sel.set(default_think)
        except Exception:
            pass
        try:
            self.tlm_entry.delete(0, "end")
            self.tlm_entry.insert(0, tlm_txt)
        except Exception:
            pass
        try:
            self.edit_model_id_lbl.configure(text=f"模型：{mid}")
        except Exception:
            pass

    def _clear_model_editor(self):
        try:
            self.input_sel.set("text")
        except Exception:
            pass
        try:
            self.think_sel.set("")
        except Exception:
            pass
        for entry in (getattr(self, "tlm_entry", None),):
            try:
                entry.delete(0, "end")
            except Exception:
                pass
        try:
            self.edit_model_id_lbl.configure(text="未选中模型")
        except Exception:
            pass

    # ── model field save ────────────────────────────────

    def _save_model_fields(self):
        mid = self.selected_model
        if not mid:
            self._nested_alert("提示", "请先在模型列表中选择一个模型", "info")
            return
        if not self.provider_name:
            self._nested_alert("提示", "请先保存提供商", "info")
            return
        try:
            inp_val = (
                ["text", "image"]
                if self.input_sel.get() == "text-image"
                else ["text"]
            )
            raw_tlm = self.tlm_entry.get().strip()
            think_val = self.think_sel.get()
            tlm_val = None
            if raw_tlm:
                parsed = json.loads(raw_tlm)
                if not isinstance(parsed, dict):
                    raise ValueError("thinkingLevelMap 需为 JSON 对象")
                tlm_val = parsed
            elif think_val:
                tlm_val = {
                    lvl: (think_val if lvl == think_val else None)
                    for lvl in self.THINK_KEYS
                }
            self.api.set_model_field(self.provider_name, mid, "input", inp_val)
            self.api.set_model_field(
                self.provider_name, mid, "thinkingLevelMap", tlm_val,
            )
            self._reload_models(self.provider_name)
            self.toast("模型字段已保存", "ok")
        except Exception as e:
            self._nested_alert("保存失败", str(e), "error")

    def _toggle_key_visibility(self):
        self._key_visible = not self._key_visible
        try:
            self.key_entry.configure(show="" if self._key_visible else "•")
        except Exception:
            pass
        self.key_toggle_btn.configure(text="隐藏" if self._key_visible else "显示")

    def _toggle_model_image(self, row: dict):
        m = (row or {}).get("payload") or {}
        mid = str(m.get("id") or "")
        if not mid or not self.provider_name:
            return
        enable = not model_supports_image(m)
        try:
            self.api.set_model_image_support(self.provider_name, mid, enable)
            self._reload_models(self.provider_name)
            self.toast(f"{mid} 图片输入：{'已开启' if enable else '已关闭'}", "ok")
        except Exception as e:
            self._nested_alert("保存失败", str(e), "error")

    # ── provider save / delete ──────────────────────────

    def _save(self):
        name = self.name_entry.get().strip()
        if not name:
            self._nested_alert("错误", "提供商名称不能为空", "error")
            return
        api_val = self._current_api_type()
        try:
            previous_name = (self.provider_name or "").strip()
            # Renaming onto an existing different provider would overwrite it.
            if previous_name and previous_name != name and name in self.api.providers:
                self._nested_alert(
                    "名称冲突",
                    f"提供商 “{name}” 已存在，请换一个名称，或先删除同名提供商。",
                    "error",
                )
                return

            carried_models = None
            if previous_name and previous_name != name:
                carried_models = self.api.list_models(previous_name)

            self.api.upsert_provider(
                name=name,
                api_key=self.key_entry.get().strip(),
                base_url=self.url_entry.get().strip(),
                api=api_val,
                models=carried_models,
            )

            if previous_name and previous_name != name:
                self.api.remove_provider(previous_name)
                defaults = self.settings.get_defaults()
                if defaults.get("defaultProvider") == previous_name:
                    models = self.api.list_models(name)
                    ids = [m.get("id") for m in models if m.get("id")]
                    cur = (defaults.get("defaultModel") or "").strip()
                    mid = cur if cur in ids else (ids[0] if ids else "")
                    self.settings.set_defaults(provider=name, model=mid)

            self.provider_name = name
            self.original_provider_name = name
            if self.mode == "new":
                self.mode = "edit"
            self._sync_actions()
            self._reload_models(name)
            if self.on_saved:
                self.on_saved(name)
            self._nested_alert("成功", f"提供商 {name} 已保存", "ok")
        except Exception as e:
            self._nested_alert("保存失败", str(e), "error")

    def _delete(self):
        if not self.provider_name:
            return
        if not self._nested_confirm("确认删除", f"确定删除提供商 {self.provider_name}？"):
            return
        try:
            defaults = self.settings.get_defaults()
            if (defaults.get("defaultProvider") or "") == self.provider_name:
                others = [
                    p.get("name")
                    for p in self.api.list_providers()
                    if p.get("name") and p.get("name") != self.provider_name
                ]
                if others:
                    models = self.api.list_models(others[0])
                    ids = [m.get("id") for m in models if m.get("id")]
                    self.settings.set_defaults(
                        provider=others[0], model=(ids[0] if ids else ""),
                    )
                else:
                    self.settings.set_defaults(provider="", model="")
        except Exception:
            pass
        self.api.remove_provider(self.provider_name)
        if self.on_saved:
            self.on_saved("")
        self._close()

    # ── single model add / remove ───────────────────────

    def _add_model(self):
        mid = self.model_entry.get().strip()
        if not mid:
            self._nested_alert("错误", "模型 ID 不能为空", "error")
            return
        if not self.provider_name:
            self._nested_alert("错误", "请先保存提供商", "error")
            return
        try:
            self.api.add_model(self.provider_name, mid)
            self.model_entry.delete(0, "end")
            self._reload_models(self.provider_name)
        except Exception as e:
            self._nested_alert("添加失败", str(e), "error")

    def _selected_model_id(self) -> str:
        try:
            sel = self.model_table.get_selected()
        except Exception:
            sel = None
        if not sel:
            return ""
        payload = sel.get("payload") or {}
        if payload.get("id"):
            return str(payload["id"])
        values = sel.get("values") or [""]
        return str(values[0] or "")

    def _remove_model(self):
        mid = self._selected_model_id()
        if not mid:
            self._nested_alert("提示", "请先选择一个模型", "info")
            return
        if not self._nested_confirm("确认删除", f"确定删除模型 {mid}？"):
            return
        try:
            self.api.remove_model(self.provider_name, mid)
            if self.selected_model == mid:
                self.selected_model = ""
            self._reload_models(self.provider_name)
        except Exception as e:
            self._nested_alert("删除失败", str(e), "error")

    # ── remote fetch (background thread → post_ui) ──────

    def _fetch_models(self):
        if self._fetching:
            return
        name = self.name_entry.get().strip()
        key = self.key_entry.get().strip()
        url = self.url_entry.get().strip()
        if not name or not key:
            self._nested_alert("提示", "请先填写提供商名称和 API Key", "info")
            return
        # Avoid creating a second provider when the name was edited but not saved.
        if self.provider_name and name != self.provider_name:
            self._nested_alert(
                "提示", "提供商名称已修改，请先点击「保存」，再获取远端模型。", "info",
            )
            return

        # Config writes stay on the UI thread; only the HTTP call is offloaded.
        try:
            self.api.upsert_provider(name, key, url, self._current_api_type())
        except Exception as e:
            self._nested_alert("保存失败", str(e), "error")
            return
        if not self.provider_name:
            self.provider_name = name
            self.original_provider_name = name
            self._sync_actions()

        self._fetching = True
        self.toast("正在获取模型列表…", "info")

        def worker():
            try:
                models = self.api.fetch_remote_models(url, key)
            except Exception as e:  # noqa: BLE001 - surfaced to the user verbatim
                message = str(e)
                post_ui(lambda msg=message: self._on_fetch_error(msg))
                return
            post_ui(lambda m=list(models): self._present_fetched_models(name, m))

        threading.Thread(target=worker, daemon=True).start()

    def _present_fetched_models(self, provider: str, models: List[Dict[str, Any]]):
        self._fetching = False
        try:
            if self._closed or not self.winfo_exists():
                return
        except Exception:
            return
        if not models:
            self._nested_alert("提示", "未找到可用模型", "info")
            return

        provider = self.provider_name or provider

        # Drop local models that the remote list no longer serves.
        try:
            remote_ids = [str(m.get("id")) for m in models if m.get("id")]
            removed = self.api.remove_models_not_in(provider, remote_ids)
            if removed:
                self._reload_models(provider)
                preview = "、".join(removed[:3]) + (" …" if len(removed) > 3 else "")
                self.toast(f"已自动移除 {len(removed)} 个失效模型：{preview}", "warn")
        except Exception:
            pass

        enriched = _enrich_models(models)

        def on_selected(selected):
            try:
                if self._closed:
                    return
            except Exception:
                return
            target = self.provider_name or provider
            if not selected:
                self._on_fetch_done(target, 0)
                return
            try:
                added = self.api.add_models_bulk(target, selected)
            except Exception as e:
                self._on_fetch_error(str(e))
                return
            self._on_fetch_done(target, added)

        # The picker installs its own grab — hand ours over first.
        self._release_grab()
        try:
            multi_select_models_dialog(
                self, enriched, title="选择要添加的模型", callback=on_selected,
            )
        except Exception as e:
            self._acquire_grab()
            self._on_fetch_error(str(e))

    def _on_fetch_error(self, message: str):
        self._fetching = False
        self._acquire_grab()
        try:
            if self._closed or not self.winfo_exists():
                return
        except Exception:
            return
        self._nested_alert("获取失败", message, "error")

    def _on_fetch_done(self, provider: str, count: int):
        self._fetching = False
        self._acquire_grab()
        try:
            if self._closed or not self.winfo_exists():
                return
        except Exception:
            return
        self._reload_models(provider)
        if count > 0:
            self.toast(f"已添加 {count} 个模型", "ok")
        else:
            self.toast("未新增模型（可能已存在）", "info")

    # ── ping (background thread → post_ui) ──────────────

    def _ping_model(self):
        if self._pinging:
            return
        mid = self._selected_model_id()
        if not mid:
            self._nested_alert("提示", "请先在模型列表中选择一个要测活的模型", "info")
            return
        name = self.name_entry.get().strip()
        key = self.key_entry.get().strip()
        url = self.url_entry.get().strip()
        if not name or not key or not url:
            self._nested_alert("提示", "请先填写提供商名称、API Key 和 Base URL", "info")
            return
        if self.provider_name and name != self.provider_name:
            self._nested_alert("提示", "提供商名称已修改，请先点击「保存」，再测活。", "info")
            return

        api_val = self._current_api_type()
        self._pinging = True
        try:
            if self.ping_btn is not None and self.ping_btn.winfo_exists():
                self.ping_btn.configure(state="disabled", text="测活中…")
        except Exception:
            pass
        self.toast(f"正在测活 {mid} …", "info")

        def worker():
            try:
                result = self.api.ping_model(url, key, api_val, mid)
            except Exception as e:  # noqa: BLE001 - reported through the dialog
                result = {
                    "ok": False,
                    "status": 0,
                    "latency_ms": 0,
                    "detail": str(e),
                    "model": mid,
                }
            post_ui(lambda r=result: self._on_ping_done(r))

        threading.Thread(target=worker, daemon=True).start()

    def _on_ping_done(self, result: dict):
        self._pinging = False
        try:
            if self.ping_btn is not None and self.ping_btn.winfo_exists():
                self.ping_btn.configure(state="normal", text="测活")
        except Exception:
            pass
        try:
            if self._closed or not self.winfo_exists():
                return
        except Exception:
            return

        mid = str(result.get("model") or "")
        latency = result.get("latency_ms") or 0
        detail = str(result.get("detail") or "").strip()

        if result.get("ok"):
            message = f"模型：{mid}\n状态：HTTP {result.get('status')}\n延迟：{latency} ms"
            if detail:
                message += f"\n回复：{detail[:200]}"
            self._nested_alert("测活成功", message, "ok")
        else:
            status = result.get("status")
            status_text = f"HTTP {status}" if status else "网络错误"
            message = (
                f"模型：{mid}\n状态：{status_text}\n延迟：{latency} ms\n\n"
                f"详情：\n{detail[:500]}"
            )
            self._nested_alert("测活失败", message, "error")


# ══════════════════════════════════════════════
#  会话对比 Dialog
# ══════════════════════════════════════════════

def _session_msg_text(content) -> str:
    """从消息 content（str / 块数组）提取可读文本。"""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = []
        for block in content:
            if isinstance(block, dict):
                t = block.get("type")
                if t == "text":
                    chunks.append(str(block.get("text") or ""))
                elif t == "toolCall":
                    chunks.append(f"[tool:{block.get('name') or '?'}]")
            else:
                chunks.append(str(block))
        return " ".join(c for c in chunks if c).strip()
    if isinstance(content, dict):
        return str(content.get("text") or content)
    return str(content)


def _session_duration(s: dict) -> str:
    """估算会话时长：最后修改时间 − 会话开始时间。"""
    import datetime as _dt

    mtime = s.get("mtime") or 0
    ts = s.get("timestamp") or ""
    t0 = 0
    if ts:
        try:
            t0 = _dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
        except Exception:
            t0 = 0
    if not t0 or not mtime:
        return "—"
    secs = max(0, int(mtime - t0))
    if secs < 60:
        return f"{secs} 秒"
    if secs < 3600:
        return f"{secs // 60} 分 {secs % 60} 秒"
    return f"{secs // 3600} 时 {(secs % 3600) // 60} 分"


def _session_compare_stats(s: dict) -> dict:
    """后台扫描会话 JSONL：模型分布 + 最后一条消息文本。"""
    path = s.get("path") or ""
    dist = {}
    last_msg = ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                if i > 15000:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if obj.get("type") != "message":
                    continue
                m = obj.get("message") or {}
                role = m.get("role") or ""
                model = m.get("model") or ""
                if model:
                    dist[model] = dist.get(model, 0) + 1
                if role in ("user", "assistant"):
                    txt = _session_msg_text(m.get("content")).strip()
                    if txt:
                        last_msg = txt
    except Exception:
        pass
    return {"dist": dist, "last_msg": last_msg[:300]}


def _dist_text(dist: dict) -> str:
    if not dist:
        return "—"
    parts = [f"{m} ×{n}" for m, n in sorted(dist.items(), key=lambda x: -x[1])]
    txt = " · ".join(parts[:6])
    if len(parts) > 6:
        txt += f" … 共 {sum(dist.values())} 条"
    return txt


def compare_sessions_dialog(master, s1: dict, s2: dict):
    """对比两个会话：消息数 / Token / 时长 / 模型分布 / 首个与最后消息。"""
    try:
        old = getattr(master, "_compare_dialog_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            old.focus_force()
            return
    except Exception:
        pass

    win = ctk.CTkToplevel(master)
    try:
        win.withdraw()
    except Exception:
        pass
    win.title("会话对比")
    win.transient(master)
    win.resizable(False, False)
    win.configure(fg_color=C["bg"])
    try:
        win.attributes("-topmost", True)
    except Exception:
        pass
    try:
        master._compare_dialog_win = win
    except Exception:
        pass

    state = {"closed": False}

    def close():
        if state["closed"]:
            return
        state["closed"] = True
        try:
            del master._compare_dialog_win
        except Exception:
            pass
        try:
            win.grab_release()
        except Exception:
            pass
        try:
            win.destroy()
        except Exception:
            pass
        try:
            if master.winfo_exists():
                master.lift()
                master.focus_set()
        except Exception:
            pass

    # ── chrome: Card + header ──
    card = Card(win, pad=0, shadow=True)
    card.pack(fill="both", expand=True, padx=OUTER_PAD, pady=OUTER_PAD)
    host = card.inner

    head = ctk.CTkFrame(host, fg_color="transparent")
    head.pack(fill="x", padx=INNER_PAD, pady=(14, 12))
    tk.Label(
        head, text=glyph("stats"), font=icon_font(TP_TITLE),
        fg=C["accent"], bg=C["card"], highlightthickness=0, bd=0,
    ).pack(side="left", padx=(0, GAP_S))
    ctk.CTkLabel(
        head, text="会话对比", font=ctk.CTkFont(size=TP_TITLE, weight="bold"),
        text_color=C["text"],
    ).pack(side="left")
    ctk.CTkLabel(
        head, text="模型分布 / 最后消息为后台扫描，大会话可能稍慢",
        font=ctk.CTkFont(size=TP_MICRO), text_color=C["faint"],
    ).pack(side="left", padx=(12, 0))

    Divider(host).pack(fill="x", padx=INNER_PAD)

    def _clip(text, n=60):
        text = (text or "").replace("\n", " ").strip() or "—"
        return text if len(text) <= n else text[: n - 1] + "…"

    cols = ctk.CTkFrame(host, fg_color=C["bg_subtle"], corner_radius=10)
    cols.pack(fill="x", padx=INNER_PAD, pady=(GAP_M, 8))
    cols.grid_columnconfigure(0, weight=0, minsize=140)
    cols.grid_columnconfigure(1, weight=1, uniform="cmpc")
    cols.grid_columnconfigure(2, weight=1, uniform="cmpc")
    ctk.CTkLabel(cols, text="", font=ctk.CTkFont(size=TP_MICRO)).grid(
        row=0, column=0, sticky="w", padx=12, pady=8
    )
    for col, name in ((1, "会话 A"), (2, "会话 B")):
        ctk.CTkLabel(
            cols, text=name,
            font=ctk.CTkFont(size=TP_CAPTION, weight="bold"),
            text_color=C["accent"],
        ).grid(row=0, column=col, sticky="ew", padx=8, pady=8)

    body = ctk.CTkScrollableFrame(
        host, fg_color="transparent", corner_radius=0,
        scrollbar_fg_color=C["bg"],
        scrollbar_button_color=C["line2"],
        scrollbar_button_hover_color=C["accent"],
    )
    body.pack(fill="both", expand=True, padx=INNER_PAD)
    body.grid_columnconfigure(0, weight=0, minsize=140)
    body.grid_columnconfigure(1, weight=1, uniform="cmpr")
    body.grid_columnconfigure(2, weight=1, uniform="cmpr")

    row_lbls = {}
    next_row = [0]

    def _row(key, label, va, vb, wrap=430):
        r = next_row[0]
        next_row[0] += 1
        ctk.CTkLabel(
            body, text=label, font=ctk.CTkFont(size=TP_CAPTION, weight="bold"),
            text_color=C["muted"], anchor="nw",
        ).grid(row=r, column=0, sticky="nw", padx=(0, 12), pady=5)
        labels = []
        for c, v in ((1, va), (2, vb)):
            lbl = ctk.CTkLabel(
                body, text=v or "—", font=ctk.CTkFont(size=TP_BODY),
                text_color=C["text"], anchor="nw", justify="left", wraplength=wrap,
            )
            lbl.grid(row=r, column=c, sticky="nw", padx=8, pady=5)
            labels.append(lbl)
        row_lbls[key] = labels

    def _msgs_text(s):
        return (
            f"{s.get('user_messages') or 0} 用户 · "
            f"{s.get('assistant_messages') or 0} 助手 · "
            f"共 {s.get('messages') or 0} 条"
        )

    def _model_text(s):
        prov = s.get("provider") or ""
        model = s.get("model") or ""
        if prov and prov not in ("—", ""):
            return f"{prov} / {model}" if model else prov
        return model or "—"

    _row("cwd", "工作区", _clip(s1.get("cwd_short")), _clip(s2.get("cwd_short")))
    _row("time", "时间", s1.get("timestamp_h") or "—", s2.get("timestamp_h") or "—")
    _row("alias", "别名", _clip(s1.get("alias")), _clip(s2.get("alias")))
    _row("msgs", "消息数", _msgs_text(s1), _msgs_text(s2))
    _row(
        "tokens", "Token / 大小",
        f"≈{s1.get('tokens') or 0} tokens · {s1.get('size_h') or '—'}",
        f"≈{s2.get('tokens') or 0} tokens · {s2.get('size_h') or '—'}",
    )
    _row("dur", "时长（估算）", _session_duration(s1), _session_duration(s2))
    _row("model", "模型", _model_text(s1), _model_text(s2))
    _row("dist", "模型分布", "扫描中…", "扫描中…")
    _row(
        "first", "首个消息", _clip(s1.get("preview"), 160), _clip(s2.get("preview"), 160),
        wrap=500,
    )
    _row("last", "最后消息", "扫描中…", "扫描中…", wrap=500)

    # ── footer ──
    foot = ctk.CTkFrame(host, fg_color="transparent")
    foot.pack(side="bottom", fill="x", padx=INNER_PAD, pady=(GAP_S, INNER_PAD),
              before=body)
    Divider(foot).pack(fill="x", pady=(0, GAP_M))
    bar = ctk.CTkFrame(foot, fg_color="transparent")
    bar.pack(fill="x")
    ctk.CTkLabel(
        bar, text="时间 = 最后修改 − 会话开始（估算）",
        font=ctk.CTkFont(size=TP_MICRO), text_color=C["faint"], anchor="w",
    ).pack(side="left")
    SoftButton(bar, "关闭", close, kind="primary", icon="check").pack(side="right")

    def _apply_stats(idx, stats):
        try:
            if state["closed"] or not win.winfo_exists():
                return
        except Exception:
            return
        for key, value in (
            ("dist", _dist_text(stats.get("dist") or {})),
            ("last", stats.get("last_msg") or "—"),
        ):
            labels = row_lbls.get(key) or []
            if idx < len(labels):
                try:
                    labels[idx].configure(text=value)
                except Exception:
                    pass

    def _scan():
        for idx, s in enumerate((s1, s2)):
            stats = _session_compare_stats(s)
            # Thread → UI: never call widget.after() from here.
            post_ui(lambda i=idx, st=stats: _apply_stats(i, st))

    threading.Thread(target=_scan, daemon=True).start()

    win.protocol("WM_DELETE_WINDOW", close)
    win.bind("<Escape>", lambda _e: close())

    w, h = _place_window(win, 960, 660, master)
    try:
        win.deiconify()
    except Exception:
        pass
    try:
        win.lift()
        win.focus_force()
        win.grab_set()
    except Exception:
        pass
    win.minsize(min(760, w), min(480, h))
