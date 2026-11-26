#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pi Manager UI kit — CustomTkinter Modern Design
- Dark theme with sidebar navigation
- Rounded widgets with clean aesthetics
- Professional look and feel
"""

from __future__ import annotations

import sys
import os
import tkinter as tk
from tkinter import ttk
from typing import Callable, List, Optional, Sequence, Tuple

import customtkinter as ctk

# ──────────────────────────────────────────────
#  Theme Configuration
# ──────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# Color palettes
COLORS = {
    "dark": {
        # Main backgrounds — deep neutral with a cool cast
        "bg": "#0b0d13",
        "bg_elev": "#11141c",
        "bg_subtle": "#171b25",
        "sidebar": "#0a0c11",
        "sidebar_hover": "#151922",
        "card": "#11141c",
        "shadow": "#05060a",

        # Borders
        "line": "#1d2230",
        "line2": "#2a3142",

        # Text
        "text": "#f2f4f9",
        "text2": "#c2c8d6",
        "muted": "#8b93a6",
        "faint": "#5d6577",

        # Accent — indigo / violet duo
        "accent": "#7c8cff",
        "accent_h": "#9aa6ff",
        "accent_soft": "#1a2036",
        "accent_text": "#eef1ff",
        "accent2": "#a78bfa",

        # Status
        "ok": "#3ddc97",
        "ok_bg": "#0c2b21",
        "danger": "#ff6b6b",
        "danger_bg": "#2b1519",
        "warn": "#ffb020",
        "warn_bg": "#2b2110",
        "info": "#4cc9f0",
        "info_bg": "#0f2630",

        # Table
        "row": "#11141c",
        "row_alt": "#141822",
        "row_sel": "#1b2238",
        "row_hover": "#181d29",

        # Misc
        "chip": "#1b2030",
        "scrim": "#070810",
    },
    "light": {
        # Main backgrounds — airy neutral
        "bg": "#f5f6fa",
        "bg_elev": "#ffffff",
        "bg_subtle": "#eef0f6",
        "sidebar": "#ffffff",
        "sidebar_hover": "#f0f2f8",
        "card": "#ffffff",
        "shadow": "#dfe3ee",

        # Borders
        "line": "#e5e8f1",
        "line2": "#d3d8e6",

        # Text
        "text": "#0d1017",
        "text2": "#3a4152",
        "muted": "#6b7286",
        "faint": "#9ba2b4",

        # Accent
        "accent": "#5b6bff",
        "accent_h": "#4756f0",
        "accent_soft": "#e7eaff",
        "accent_text": "#232b6b",
        "accent2": "#8b5cf6",

        # Status
        "ok": "#0d9f6e",
        "ok_bg": "#dbf7ec",
        "danger": "#e0453f",
        "danger_bg": "#fde7e6",
        "warn": "#b5730a",
        "warn_bg": "#fdf1d8",
        "info": "#0b7fa3",
        "info_bg": "#ddf1f8",

        # Table
        "row": "#ffffff",
        "row_alt": "#f8f9fd",
        "row_sel": "#e7eaff",
        "row_hover": "#f2f4fb",

        # Misc
        "chip": "#eef1f9",
        "scrim": "#dfe3ee",
    },
}

# Current color palette (starts with dark)
C = COLORS["dark"].copy()


def update_colors(mode: str):
    """Update the global color palette based on mode"""
    global C
    if mode in COLORS:
        C.clear()
        C.update(COLORS[mode])

# Font settings — use system Chinese UI font to avoid Roboto fallback blur on Chinese Windows
_FONT_FAMILY = "Microsoft YaHei UI" if sys.platform.startswith("win") else "PingFang SC"

# ── Fix CustomTkinter default font family ──────────────────────
# Chinese Windows doesn't ship Roboto; Tk falls through a font cascade
# that renders anti-aliased text poorly.  Override the theme default so
# every implicit CTkFont (buttons, switches, scrollbars, tabs…) uses the
# system UI font with proper hinting.
_ctk_font_cfg = ctk.ThemeManager.theme["CTkFont"]
if isinstance(_ctk_font_cfg.get("family"), str):
    # customtkinter >= 6 — flat per-platform? No, >=6 still uses a dict;
    # the "family" key exists but the value is the default Roboto.
    _ctk_font_cfg["family"] = _FONT_FAMILY
    # Bump default size from tiny 13px to match native Windows UI (14pt ≈ 19px @125%)
    _ctk_font_cfg["size"] = 14
else:
    # customtkinter < 6: {"macOS": {...}, "Windows": {...}}
    for _k in _ctk_font_cfg:
        if isinstance(_ctk_font_cfg[_k], dict):
            _ctk_font_cfg[_k]["family"] = _FONT_FAMILY
            # Slightly larger default size for better readability on high-DPI
            _ctk_font_cfg[_k]["size"] = 14

# Also patch CTkFont constructor so that ANY CTkFont created without an explicit
# family automatically uses our UI font (prevents missed cases in code).
_orig_ctk_font_init = ctk.CTkFont.__init__


def _patched_ctk_font_init(self, family=None, size=None, weight=None,
                            slant="roman", underline=False, overstrike=False):
    # Force family to our UI font if caller didn't specify one explicitly
    if family is None:
        family = _FONT_FAMILY
    # If size is not given, use theme default (we already bumped it above)
    _orig_ctk_font_init(self, family, size, weight, slant, underline, overstrike)


ctk.CTkFont.__init__ = _patched_ctk_font_init

# ── Also configure Tk's built-in named fonts so ttk widgets (Treeview, etc.)
# don't fall back to TkDefaultFont which might still be TkDefaultBitmapFont.
# This fixes the table header/data text crispness.
def _configure_tk_native_fonts(root) -> None:
    """Configure Tk/ttk native fonts to use our UI font consistently."""
    try:
        import tkinter.font as tkfont
        # Update all standard Tk named fonts to use our family
        for name in ("TkDefaultFont", "TkTextFont", "TkFixedFont",
                     "TkMenuFont", "TkHeadingFont", "TkCaptionFont",
                     "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont"):
            try:
                f = tkfont.nametofont(name)
                f.configure(family=_FONT_FAMILY)
            except Exception:
                pass
        # Configure ttk Style default fonts for Treeview etc.
        from tkinter import ttk
        style = ttk.Style(root)
        # Force clam theme (which we already use) and set font
        try:
            style.configure(".", font=(_FONT_FAMILY, 10))
        except Exception:
            pass
    except Exception:
        pass


def apply_tk_scaling(root) -> None:
    """Apply Tk scaling based on system DPI to prevent blurry text.
    MUST be called AFTER CTk() is created but BEFORE building any UI.
    Also configures Tk/ttk native fonts for consistent rendering.
    """
    try:
        if sys.platform == "darwin":
            root.tk.call("tk", "scaling", 1.0)
            _configure_tk_native_fonts(root)
            return

        # Try to get actual Windows DPI for accurate scaling
        dpi = 96.0
        try:
            import ctypes
            # Get DPI for the window's monitor (more accurate than primary)
            try:
                # Per-Monitor V2: get DPI for the monitor this window will be on
                hwnd = root.winfo_id()
                monitor = ctypes.windll.user32.MonitorFromWindow(hwnd, 0x00000002)  # MONITOR_DEFAULTTONEAREST
                dpi_x = ctypes.c_uint()
                dpi_y = ctypes.c_uint()
                ctypes.windll.shcore.GetDpiForMonitor(monitor, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y))
                dpi = float(dpi_x.value)
            except Exception:
                # Fallback to primary desktop DPI
                hwnd = ctypes.windll.user32.GetDesktopWindow()
                hdc = ctypes.windll.user32.GetDC(hwnd)
                dpi = float(ctypes.windll.gdi32.GetDeviceCaps(hdc, 88))  # LOGPIXELSX
                ctypes.windll.user32.ReleaseDC(hwnd, hdc)
        except Exception:
            dpi = 96.0

        # Tk scaling factor: pixels per point = dpi / 72
        # On Windows with proper DPI awareness this should match what Tk should use,
        # but Tk often auto-detects wrong on multi-monitor or high-DPI setups.
        scale = dpi / 72.0
        root.tk.call("tk", "scaling", scale)

        # After setting scaling, force all Tk native fonts to use our UI font
        _configure_tk_native_fonts(root)
    except Exception:
        try:
            root.tk.call("tk", "scaling", 1.33)  # Fallback for 125% scaling (most common)
            _configure_tk_native_fonts(root)
        except Exception:
            pass


def font(size: int = 11, bold: bool = False) -> Tuple:
    """Get font tuple"""
    return (_FONT_FAMILY, size, "bold") if bold else (_FONT_FAMILY, size)


# ──────────────────────────────────────────────
#  Thread → UI pump
#  Tkinter is not thread safe: calling widget.after() from a worker thread
#  crashes with "main thread is not in main loop" or silently loses events.
#  Workers push callables here; the Tk main loop drains the queue.
# ──────────────────────────────────────────────
import queue as _queue  # noqa: E402

_UI_QUEUE: "_queue.Queue" = _queue.Queue()
_UI_PUMP_STATE = {"running": False}


def post_ui(fn) -> None:
    """Queue a callable for execution on the Tk main thread (thread-safe)."""
    if callable(fn):
        _UI_QUEUE.put(fn)


def start_ui_pump(root, interval_ms: int = 40) -> None:
    """Start draining the cross-thread UI queue. Call once on the root window."""
    if _UI_PUMP_STATE["running"]:
        return
    _UI_PUMP_STATE["running"] = True

    def _pump():
        try:
            for _ in range(200):  # bounded work per tick keeps the UI responsive
                try:
                    fn = _UI_QUEUE.get_nowait()
                except _queue.Empty:
                    break
                try:
                    fn()
                except Exception:
                    import traceback

                    traceback.print_exc()
        finally:
            try:
                root.after(interval_ms, _pump)
            except Exception:
                _UI_PUMP_STATE["running"] = False

    try:
        root.after(interval_ms, _pump)
    except Exception:
        _UI_PUMP_STATE["running"] = False


# ──────────────────────────────────────────────
#  Design tokens — spacing / radius / type scale
# ──────────────────────────────────────────────
SPACE = {
    "xs": 4,
    "sm": 8,
    "md": 16,
    "lg": 24,
    "xl": 32,
}
RADIUS = {
    "sm": 8,
    "md": 12,
    "lg": 16,
}
TYPE = {
    "display": 27,
    "title": 20,
    "section": 15,
    "body": 13,
    "caption": 12,
    "micro": 11,
}
# Layout rhythm
SIDEBAR_W = 248
PAGE_PAD = 26
GAP = 16
ROW_H = 46
HEAD_H = 38

# Type scale shortcuts
TP_DISPLAY = 27
TP_TITLE = 20
TP_SECTION = 15
TP_BODY = 13
TP_CAPTION = 12
TP_MICRO = 11


# ──────────────────────────────────────────────
#  Icon system — Segoe MDL2 / Fluent glyphs
#  (falls back to geometric unicode where the font is missing)
# ──────────────────────────────────────────────
_MDL2 = {
    "home": 0xE80F,
    "api": 0xE943,          # code
    "context": 0xE8F2,      # chat
    "stats": 0xE9D2,        # bar chart
    "packages": 0xE7B8,     # extension
    "device": 0xE772,       # devices
    "subagent": 0xE99A,     # robot
    "settings": 0xE713,
    "search": 0xE721,
    "refresh": 0xE72C,
    "add": 0xE710,
    "delete": 0xE74D,
    "edit": 0xE70F,
    "save": 0xE74E,
    "document": 0xE8A5,
    "folder": 0xE8B7,
    "copy": 0xE8C8,
    "download": 0xE896,
    "upload": 0xE898,
    "contact": 0xE77B,
    "info": 0xE946,
    "check": 0xE73E,
    "cancel": 0xE711,
    "warning": 0xE7BA,
    "error": 0xE783,
    "network": 0xE968,
    "globe": 0xE774,
    "clock": 0xE823,
    "play": 0xE768,
    "stop": 0xE71A,
    "sync": 0xE895,
    "filter": 0xE71C,
    "more": 0xE712,
    "back": 0xE72B,
    "chevron_down": 0xE70D,
    "chevron_right": 0xE76C,
    "star": 0xE735,
    "bolt": 0xE945,
    "tag": 0xE8EC,
    "cloud": 0xE753,
    "shield": 0xEA18,
    "page": 0xE7C3,
    "list": 0xEA37,
    "grid": 0xF0E2,
    "terminal": 0xE756,
    "image": 0xEB9F,
    "thinking": 0xE9CE,     # lightbulb-ish
    "key": 0xE8D7,
    "lock": 0xE72E,
    "link": 0xE71B,
    "send": 0xE724,
    "expand": 0xE740,
    "collapse": 0xE73F,
    "history": 0xE81C,
    "chart_line": 0xE9D9,
    "money": 0xE8C7,
    "gauge": 0xE9D2,
    "sparkle": 0xE734,
    "router": 0xE968,
}

# Geometric fallbacks for non-Windows hosts
_FALLBACK = {
    "home": "⌂", "api": "⌗", "context": "≡", "stats": "▤", "packages": "⧉",
    "device": "▭", "subagent": "◈", "settings": "⚙", "search": "⌕",
    "refresh": "↻", "add": "+", "delete": "✕", "edit": "✎", "save": "⤓",
    "document": "▤", "folder": "▭", "copy": "⧉", "download": "↓",
    "upload": "↑", "contact": "☺", "info": "i", "check": "✓",
    "cancel": "✕", "warning": "!", "error": "✕", "network": "⌗",
    "globe": "◎", "clock": "◷", "play": "▶", "stop": "■", "sync": "↻",
    "filter": "▽", "more": "⋯", "back": "←", "chevron_down": "▾",
    "chevron_right": "▸", "star": "★", "bolt": "⚡", "tag": "◇",
    "cloud": "☁", "shield": "⛨", "page": "▯", "list": "☰", "grid": "▦",
    "terminal": "▷_", "image": "▣", "thinking": "✷", "key": "⚿",
    "lock": "▣", "link": "∞", "send": "➤", "expand": "⌄", "collapse": "⌃",
    "history": "◷", "chart_line": "◠", "money": "¤", "gauge": "◔",
    "sparkle": "✦", "router": "⌗",
}

_ICON_FAMILY_CACHE: list = []  # [str] once resolved


def icon_family() -> str:
    """Resolve the icon font once per process ('' when unavailable).

    A failed probe is not cached: the first call may happen before any Tk root
    exists, in which case we retry once the app is up.
    """
    if _ICON_FAMILY_CACHE and _ICON_FAMILY_CACHE[0]:
        return _ICON_FAMILY_CACHE[0]
    fam = ""
    try:
        import tkinter.font as tkfont

        installed = set(tkfont.families())
        for cand in ("Segoe Fluent Icons", "Segoe MDL2 Assets", "Segoe UI Symbol"):
            if cand in installed:
                fam = cand
                break
    except Exception:
        fam = ""
    if fam:
        _ICON_FAMILY_CACHE.clear()
        _ICON_FAMILY_CACHE.append(fam)
    return fam


def glyph(name: str, fallback: str = "·") -> str:
    """Return the icon glyph for a semantic name."""
    if icon_family() and name in _MDL2:
        return chr(_MDL2[name])
    return _FALLBACK.get(name, fallback)


def icon_font(size: int = 16) -> tuple:
    fam = icon_family() or _FONT_FAMILY
    return (fam, size)


def icon_label(master, name: str, size: int = 16, color: str | None = None,
               bg: str | None = None, **kw):
    """Tiny helper: a tk.Label rendered in the icon font."""
    lbl = tk.Label(
        master,
        text=glyph(name),
        font=icon_font(size),
        fg=color or C["muted"],
        bg=bg or C["bg"],
        highlightthickness=0,
        bd=0,
        **kw,
    )
    return lbl


# ──────────────────────────────────────────────
#  Card — Elevated container with rounded corners
# ──────────────────────────────────────────────
class Card(ctk.CTkFrame):
    """Elevated surface used for every content block.

    Keeps the historical ``.inner`` / ``.body`` aliases. When ``hoverable`` is
    set the border lifts to the accent tint while the pointer is inside the
    card (with a short debounce so moving over child widgets does not flicker).
    """

    def __init__(self, master, pad: int = 18, shadow: bool = False,
                 hoverable: bool = False, **kw):
        card_kw = {
            "corner_radius": RADIUS["md"],
            "fg_color": C["card"],
            "border_width": 1,
            "border_color": C["line2"] if shadow else C["line"],
        }
        card_kw.update(kw)
        super().__init__(master, **card_kw)
        self.inner = ctk.CTkFrame(self, fg_color="transparent")
        self.inner.pack(fill="both", expand=True, padx=pad, pady=pad)
        self.body = self.inner  # Compatibility alias
        self._base_border = card_kw.get("border_color", C["line"])
        if hoverable:
            self.bind("<Enter>", self._hover_in)
            self.bind("<Leave>", self._hover_out, add="+")

    def _hover_in(self, _e=None):
        try:
            self.configure(border_color=C["accent"])
        except Exception:
            pass

    def _hover_out(self, _e=None):
        def _maybe():
            try:
                if self.winfo_containing(*self.winfo_pointerxy()) in (
                    self, *self.winfo_children()
                ):
                    return
            except Exception:
                pass
            try:
                self.configure(border_color=self._base_border)
            except Exception:
                pass

        try:
            self.after(40, _maybe)
        except Exception:
            pass

# ──────────────────────────────────────────────
#  SoftButton — Modern rounded button
# ──────────────────────────────────────────────
class SoftButton(ctk.CTkButton):
    """Modern button with several visual kinds and optional leading icon."""

    KINDS = ("primary", "default", "ghost", "danger", "success", "outline", "subtle")

    def __init__(
        self,
        master,
        text: str,
        command: Optional[Callable] = None,
        kind: str = "default",
        compact: bool = False,
        icon: str = "",
        **kw,
    ):
        styles = {
            "primary": {
                "fg_color": C["accent"],
                "hover_color": C["accent_h"],
                "text_color": "#ffffff",
                "border_width": 0,
            },
            "default": {
                "fg_color": C["bg_subtle"],
                "hover_color": C["line2"],
                "text_color": C["text"],
                "border_width": 0,
            },
            "ghost": {
                "fg_color": "transparent",
                "hover_color": C["bg_subtle"],
                "text_color": C["text2"],
                "border_width": 0,
            },
            "subtle": {
                "fg_color": C["chip"],
                "hover_color": C["line2"],
                "text_color": C["text2"],
                "border_width": 0,
            },
            "outline": {
                "fg_color": "transparent",
                "hover_color": C["accent_soft"],
                "text_color": C["text2"],
                "border_width": 1,
                "border_color": C["line2"],
            },
            "danger": {
                "fg_color": C["danger_bg"],
                "hover_color": C["danger"],
                "text_color": C["danger"],
                "border_width": 0,
            },
            "success": {
                "fg_color": C["ok_bg"],
                "hover_color": C["ok"],
                "text_color": C["ok"],
                "border_width": 0,
            },
        }

        style = dict(styles.get(kind, styles["default"]))

        height = kw.pop("height", 32 if compact else 38)
        font_size = 12 if compact else 13
        if "font" not in kw:
            kw["font"] = ctk.CTkFont(size=font_size, weight="bold")
        if compact and "width" not in kw:
            kw["width"] = max(56, len(text) * 15 + (26 if icon else 18))
        if icon:
            # Compose icon glyph into the button label — keeps a single click target.
            text = f"{glyph(icon)}  {text}"

        # Allow callers to override any style key without duplicate-kwarg errors
        for key in ("fg_color", "hover_color", "text_color", "border_width", "border_color"):
            if key in kw:
                style.pop(key, None)

        super().__init__(
            master,
            text=text,
            command=self._safe_command,
            corner_radius=RADIUS["sm"] if compact else 10,
            height=height,
            **style,
            **kw,
        )

        self._user_command = command

    def _safe_command(self):
        """Defer command execution so the click handler completes before
        the widget may be destroyed (avoids 'bad window path name')."""
        if self._user_command:
            self.after_idle(self._user_command)

# ──────────────────────────────────────────────
#  SoftEntry — Modern input field
# ──────────────────────────────────────────────
class SoftEntry(ctk.CTkEntry):
    """Modern entry with placeholder + focus ring micro-interaction."""

    def __init__(self, master, placeholder: str = "", show: str = "", **kw):
        kw.setdefault("height", 38)
        kw.setdefault("corner_radius", RADIUS["sm"])
        kw.setdefault("border_width", 1)
        kw.setdefault("border_color", C["line2"])
        kw.setdefault("fg_color", C["bg_elev"])
        kw.setdefault("text_color", C["text"])
        kw.setdefault("placeholder_text_color", C["faint"])
        kw.setdefault("font", ctk.CTkFont(size=TP_BODY))
        super().__init__(
            master,
            placeholder_text=placeholder,
            show=show if show else None,
            **kw,
        )
        self.bind("<FocusIn>", self._on_focus_in, add="+")
        self.bind("<FocusOut>", self._on_focus_out, add="+")

    def _on_focus_in(self, _e=None):
        try:
            self.configure(border_color=C["accent"])
        except Exception:
            pass

    def _on_focus_out(self, _e=None):
        try:
            self.configure(border_color=C["line2"])
        except Exception:
            pass


# ──────────────────────────────────────────────
#  SoftSelect — Modern dropdown
# ──────────────────────────────────────────────
class SoftSelect(ctk.CTkOptionMenu):
    """Modern dropdown"""
    
    def __init__(
        self,
        master,
        options: Sequence[Tuple[str, str]],
        value: str = "",
        on_change: Optional[Callable[[str], None]] = None,
        **kw,
    ):
        self.options = list(options)
        self.on_change = on_change
        
        # Extract labels for display
        labels = [label for _, label in self.options]
        values = [val for val, _ in self.options]
        
        # Find initial value
        initial = value or (values[0] if values else "")
        initial_idx = values.index(initial) if initial in values else 0
        
        super().__init__(
            master,
            values=labels,
            command=self._on_select,
            corner_radius=8,
            fg_color=C["bg_elev"],
            button_color=C["line"],
            button_hover_color=C["accent"],
            dropdown_fg_color=C["bg_elev"],
            dropdown_hover_color=C["accent_soft"],
            dropdown_text_color=C["text"],
            **kw,
        )
        
        # Store mapping
        self._label_to_value = {label: val for val, label in self.options}
        # set() expects the option *value* (id), not the display label
        self.set(values[initial_idx] if values else "")
    
    def _on_select(self, label: str):
        value = self._label_to_value.get(label, label)
        if self.on_change:
            self.on_change(value)
    
    def get(self) -> str:
        label = super().get()
        return self._label_to_value.get(label, label)

    def set_options(self, options: Sequence[Tuple[str, str]], value: str = "") -> None:
        """Replace dropdown options and optionally select value."""
        self.options = list(options)
        labels = [label for _, label in self.options]
        values = [val for val, _ in self.options]
        self._label_to_value = {label: val for val, label in self.options}
        try:
            self.configure(values=labels or [""])
        except Exception:
            pass
        if value and value in values:
            self.set(value)
        elif labels:
            self.set(values[0] if values else "")

    def set(self, value: str):
        # Try to find label for this value
        for val, label in self.options:
            if val == value:
                super().set(label)
                return
        super().set(value)


# ──────────────────────────────────────────────
#  SegmentedTabs — Modern tab bar
# ──────────────────────────────────────────────
class SegmentedTabs(ctk.CTkFrame):
    def __init__(self, master, items: Sequence[Tuple[str, str]], on_change: Callable[[str], None], **kw):
        super().__init__(master, fg_color=C["bg_elev"], corner_radius=10, **kw)
        self.items = list(items)
        self.on_change = on_change
        self.active = items[0][0]
        self.btns = {}
        
        for key, label in self.items:
            btn = ctk.CTkButton(
                self,
                text=label,
                corner_radius=8,
                height=36,
                font=ctk.CTkFont(size=13),
                fg_color="transparent" if key != self.active else C["accent"],
                hover_color=C["bg_subtle"],
                text_color=C["text"] if key == self.active else C["muted"],
                command=lambda k=key: self._click(k),
            )
            btn.pack(side="left", padx=4, pady=4)
            self.btns[key] = btn
    
    def set_active(self, key: str):
        self.active = key
        self._paint()
    
    def _paint(self):
        for k, btn in self.btns.items():
            if k == self.active:
                btn.configure(fg_color=C["accent"], text_color=C["accent_text"])
            else:
                btn.configure(fg_color="transparent", text_color=C["muted"])
    
    def _click(self, key: str):
        self.set_active(key)
        self.on_change(key)


# ──────────────────────────────────────────────
#  DataTable — Native ttk.Treeview (zero per-row widget)
# ──────────────────────────────────────────────
class DataTable(ctk.CTkFrame):
    """Native table using ttk.Treeview — handles thousands of rows smoothly.

    Same public API as the old custom DataTable.
    """

    def __init__(
        self,
        master,
        columns: Sequence[str],
        col_weights: Optional[Sequence[int]] = None,
        min_widths: Optional[Sequence[int]] = None,
        on_select: Optional[Callable[[dict], None]] = None,
        on_context_menu: Optional[Callable[[dict, int, int], None]] = None,
        on_double_click: Optional[Callable[[dict], None]] = None,
        row_h: int = 52,
        multi_select: bool = False,
        **kw,
    ):
        super().__init__(master, fg_color=C["bg_elev"], corner_radius=12, **kw)

        self.columns = list(columns)
        self.on_select = on_select
        self.on_context_menu = on_context_menu
        self.on_double_click = on_double_click
        self.multi_select = multi_select
        self.selected = -1
        self.selected_set: set = set()
        self.rows: List[dict] = []
        self._sel_guard = False
        self._hover_iid: Optional[str] = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ── ttk style ──
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "PiTable.Treeview",
            background=C["bg_elev"],
            foreground=C["text2"],
            fieldbackground=C["bg_elev"],
            rowheight=row_h,
            borderwidth=0,
            relief="flat",
            font=font(TP_BODY),
        )
        style.configure(
            "PiTable.Treeview.Heading",
            background=C["bg_subtle"],
            foreground=C["muted"],
            font=font(TP_CAPTION, bold=True),
            borderwidth=0,
            relief="flat",
            padding=(14, 9),
        )
        style.map(
            "PiTable.Treeview",
            background=[("selected", C["row_sel"])],
            foreground=[("selected", C["text"])],
        )
        style.map(
            "PiTable.Treeview.Heading",
            background=[("active", C["bg_subtle"])],
            foreground=[("active", C["text2"])],
        )
        # Alternating row tags
        self.tree = ttk.Treeview(
            self,
            columns=[f"col{i}" for i in range(len(self.columns))],
            show="headings",
            selectmode="extended" if multi_select else "browse",
            style="PiTable.Treeview",
        )
        self.tree.tag_configure("odd", background=C["row_alt"])
        self.tree.tag_configure("even", background=C["row"])
        self.tree.tag_configure("hover", background=C["row_hover"])
        self.tree.tag_configure("empty", foreground=C["faint"])
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(1, 0))

        # Scrollbar
        self.scroll = ctk.CTkScrollbar(
            self,
            orientation="vertical",
            width=12,
            corner_radius=6,
            border_spacing=2,
            fg_color="transparent",
            button_color=C["line2"],
            button_hover_color=C["accent"],
            command=self.tree.yview,
        )
        self.scroll.grid(row=0, column=1, sticky="ns", padx=(0, 4), pady=4)
        self.tree.configure(yscrollcommand=self.scroll.set)

        # Configure columns — widths follow col_weights so long values breathe
        weights = list(col_weights or [1] * len(self.columns))
        if len(weights) != len(self.columns):
            weights = [1] * len(self.columns)
        mins = list(min_widths or [90] * len(self.columns))
        if len(mins) != len(self.columns):
            mins = [90] * len(self.columns)
        total_w = sum(weights) or 1
        self._weights = weights
        self._mins = mins
        self._last_w = 0
        for i, (col_name, w, mn) in enumerate(zip(self.columns, weights, mins)):
            width = max(mn, int(900 * w / total_w))
            self.tree.column(f"col{i}", width=width, minwidth=mn, stretch=True)
            self.tree.heading(f"col{i}", text=col_name, anchor="w")

        # Re-balance column widths against the real pixel width of the widget
        self.bind("<Configure>", self._on_resize, add="+")

        # Bind events
        self.tree.bind("<ButtonRelease-1>", self._on_click)
        self.tree.bind("<Double-1>", self._on_dbl)
        self.tree.bind("<Button-3>", self._on_right)
        self.tree.bind("<Button-2>", self._on_right)
        self.tree.bind("<Motion>", self._on_motion)
        self.tree.bind("<Leave>", self._on_leave, add="+")

    # ── Public API ──

    def _on_resize(self, event=None):
        """Distribute available width across columns using col_weights."""
        try:
            width = self.tree.winfo_width()
        except Exception:
            return
        if width <= 60:
            return
        if abs(width - getattr(self, "_last_w", 0)) < 10:
            return
        self._last_w = width
        weights = getattr(self, "_weights", [1] * len(self.columns))
        mins = getattr(self, "_mins", [90] * len(self.columns))
        total = sum(weights) or 1
        avail = max(width - 18, 120)
        for i, wt in enumerate(weights):
            col_w = max(mins[i], int(avail * wt / total))
            try:
                self.tree.column(f"col{i}", width=col_w)
            except Exception:
                pass

    def _alive(self):
        try:
            return bool(self.tree.winfo_exists())
        except Exception:
            return False

    def set_rows(self, rows: List[dict]):
        """Replace all rows. Shows a friendly empty state when there is none."""
        if not self._alive():
            return
        self.rows = list(rows or [])
        self.selected = -1
        self.selected_set = set()
        self._hover_iid = None
        self._sel_guard = True
        try:
            children = self.tree.get_children()
            if children:
                self.tree.delete(*children)
            if not self.rows:
                span = [""] * len(self.columns)
                if span:
                    span[0] = "　暂无数据"
                self.tree.insert("", "end", iid="__empty__", values=span, tags=("empty",))
                return
            for i, row in enumerate(self.rows):
                vals = list(row.get("values") or [])
                while len(vals) < len(self.columns):
                    vals.append("")
                tag = "even" if i % 2 == 0 else "odd"
                self.tree.insert(
                    "", "end", iid=str(i),
                    values=vals[: len(self.columns)], tags=(tag,),
                )
        finally:
            self._sel_guard = False

    def _on_motion(self, event=None):
        if not self._alive():
            return
        try:
            iid = self.tree.identify_row(event.y) if event is not None else ""
        except Exception:
            return
        if iid == self._hover_iid:
            return
        if self._hover_iid and self.tree.exists(self._hover_iid):
            try:
                idx = int(self._hover_iid)
                base = "even" if idx % 2 == 0 else "odd"
                self.tree.item(self._hover_iid, tags=(base,))
            except Exception:
                pass
        self._hover_iid = iid
        if iid and iid != "__empty__":
            try:
                idx = int(iid)
                base = "even" if idx % 2 == 0 else "odd"
                self.tree.item(iid, tags=(base, "hover"))
            except Exception:
                pass

    def _on_leave(self, _e=None):
        if not self._alive():
            return
        iid, self._hover_iid = self._hover_iid, None
        if iid and iid != "__empty__" and self.tree.exists(iid):
            try:
                idx = int(iid)
                base = "even" if idx % 2 == 0 else "odd"
                self.tree.item(iid, tags=(base,))
            except Exception:
                pass

    def get_selected(self) -> Optional[dict]:
        if not self._alive():
            return None
        sel = self.tree.selection()
        if not sel:
            return None
        try:
            idx = int(sel[0])
        except (ValueError, IndexError):
            return None
        if 0 <= idx < len(self.rows):
            return self.rows[idx]
        return None

    def get_selected_rows(self) -> List[dict]:
        if not self._alive():
            return []
        result = []
        for iid in self.tree.selection():
            try:
                idx = int(iid)
            except ValueError:
                continue
            if 0 <= idx < len(self.rows):
                result.append(self.rows[idx])
        return result

    def select(self, idx: int):
        if 0 <= idx < len(self.rows):
            self._sel_guard = True
            try:
                self.tree.selection_set(str(idx))
                self.tree.see(str(idx))
                self.selected = idx
                self.selected_set = {idx}
            finally:
                self._sel_guard = False

    def _paint_selected(self):
        pass  # Treeview handles selection natively

    def _sync_column_widths(self):
        pass  # Treeview handles column sizing natively

    # ── Event handlers ──

    def _on_click(self, event):
        if self._sel_guard or not self._alive():
            return
        sel = self.tree.selection()
        if not sel:
            return
        try:
            idx = int(sel[0])
        except (ValueError, IndexError):
            return
        if not (0 <= idx < len(self.rows)):
            return
        if self.multi_select:
            self.selected = idx
            self.selected_set = {int(i) for i in sel}
        else:
            self.selected = idx
            self.selected_set = {idx}
        if self.on_select:
            self.on_select(self.rows[idx])

    def _on_dbl(self, event):
        if not self._alive():
            return
        sel = self.tree.selection()
        if not sel:
            return
        try:
            idx = int(sel[0])
        except (ValueError, IndexError):
            return
        if not (0 <= idx < len(self.rows)):
            return
        self.selected = idx
        self.selected_set = {idx}
        if self.on_double_click:
            self.on_double_click(self.rows[idx])

    def _on_right(self, event):
        if not self._alive():
            return
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        try:
            idx = int(iid)
        except ValueError:
            return
        if not (0 <= idx < len(self.rows)):
            return
        self._sel_guard = True
        try:
            self.tree.selection_set(iid)
            self.selected = idx
            self.selected_set = {idx}
        finally:
            self._sel_guard = False
        if self.on_select:
            self.on_select(self.rows[idx])
        if self.on_context_menu:
            self.on_context_menu(self.rows[idx], event.x_root, event.y_root)
# ──────────────────────────────────────────────
#  Toast notification
# ──────────────────────────────────────────────
class Toast(ctk.CTkToplevel):
    """Lightweight toast: icon + message, fades in near the top of the window."""

    _STACK = []  # active toasts, so they stack instead of overlapping

    def __init__(self, master, text: str, kind: str = "info", ms: int = 1900):
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            pass

        tone = {
            "info": (C["accent"], "info"),
            "ok": (C["ok"], "check"),
            "success": (C["ok"], "check"),
            "error": (C["danger"], "error"),
            "warn": (C["warn"], "warning"),
        }
        color, icon_name = tone.get(kind, tone["info"])

        shell = ctk.CTkFrame(
            self,
            fg_color=C["bg_elev"],
            corner_radius=12,
            border_width=1,
            border_color=C["line2"],
        )
        shell.pack(fill="both", expand=True)

        bar = ctk.CTkFrame(shell, fg_color=color, width=4, corner_radius=2)
        bar.pack(side="left", fill="y", padx=(8, 0), pady=10)

        inner = ctk.CTkFrame(shell, fg_color="transparent")
        inner.pack(side="left", padx=(10, 18), pady=11)

        tk.Label(
            inner, text=glyph(icon_name), font=icon_font(15),
            fg=color, bg=C["bg_elev"], highlightthickness=0, bd=0,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(
            inner, text=text, font=ctk.CTkFont(size=TP_BODY),
            text_color=C["text"], anchor="w", justify="left",
        ).pack(side="left")

        self.update_idletasks()
        try:
            base_x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
            base_y = master.winfo_rooty() + 64
        except Exception:
            base_x = base_y = 100
        offset = 0
        for t in list(Toast._STACK):
            try:
                if t.winfo_exists():
                    offset += t.winfo_height() + 8
            except Exception:
                pass
        Toast._STACK = [t for t in Toast._STACK if self._alive(t)]
        self.geometry(f"+{max(base_x, 0)}+{max(base_y + offset, 0)}")
        Toast._STACK.append(self)

        self._fade(0.0, 1.0, 6)
        self.after(ms, lambda: self._fade(1.0, 0.0, 8, destroy=True))

    @staticmethod
    def _alive(w) -> bool:
        try:
            return bool(w.winfo_exists())
        except Exception:
            return False

    def _fade(self, start: float, end: float, steps: int, destroy: bool = False):
        try:
            self.attributes("-alpha", start)
        except Exception:
            pass

        def _step(i=0):
            if not self._alive(self):
                return
            t = i / max(steps, 1)
            alpha = start + (end - start) * t
            try:
                self.attributes("-alpha", max(0.0, min(1.0, alpha)))
            except Exception:
                pass
            if i < steps:
                self.after(16, lambda: _step(i + 1))
            elif destroy:
                try:
                    if self in Toast._STACK:
                        Toast._STACK.remove(self)
                except Exception:
                    pass
                try:
                    self.destroy()
                except Exception:
                    pass

        _step(0)


# ──────────────────────────────────────────────
#  Dialogs
# ──────────────────────────────────────────────
def confirm_dialog(master, title: str, message: str) -> bool:
    """Modern confirmation dialog"""
    result = {"ok": False}
    
    win = ctk.CTkToplevel(master)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    
    # Main card
    card = ctk.CTkFrame(win, fg_color=C["bg_elev"], corner_radius=16)
    card.pack(padx=2, pady=2)
    
    inner = ctk.CTkFrame(card, fg_color="transparent")
    inner.pack(padx=24, pady=22)
    
    # Title
    ctk.CTkLabel(
        inner,
        text=title,
        font=ctk.CTkFont(size=16, weight="bold"),
        text_color=C["text"],
    ).pack(anchor="w")
    
    # Message
    ctk.CTkLabel(
        inner,
        text=message,
        font=ctk.CTkFont(size=13),
        text_color=C["text2"],
        wraplength=380,
        justify="left",
    ).pack(anchor="w", pady=(12, 18))
    
    # Buttons
    btns = ctk.CTkFrame(inner, fg_color="transparent")
    btns.pack(anchor="e")
    
    def close():
        win.destroy()
    
    def yes():
        result["ok"] = True
        close()
    
    SoftButton(btns, "取消", close, kind="ghost").pack(side="left", padx=(0, 8))
    SoftButton(btns, "确定", yes, kind="danger").pack(side="left")
    
    win.update_idletasks()
    x = master.winfo_rootx() + (master.winfo_width() - win.winfo_width()) // 2
    y = master.winfo_rooty() + (master.winfo_height() - win.winfo_height()) // 2
    win.geometry(f"+{x}+{y}")
    
    win.focus_force()
    win.lift()
    master.wait_window(win)
    
    return result["ok"]


def alert_dialog(master, title: str, message: str, kind: str = "info"):
    """Modern alert dialog"""
    win = ctk.CTkToplevel(master)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    
    colors = {
        "info": C["accent"],
        "ok": C["ok"],
        "error": C["danger"],
    }
    color = colors.get(kind, C["accent"])
    
    # Main card
    card = ctk.CTkFrame(win, fg_color=C["bg_elev"], corner_radius=16)
    card.pack(padx=2, pady=2)
    
    inner = ctk.CTkFrame(card, fg_color="transparent")
    inner.pack(padx=24, pady=22)
    
    # Title
    ctk.CTkLabel(
        inner,
        text=title,
        font=ctk.CTkFont(size=16, weight="bold"),
        text_color=color,
    ).pack(anchor="w")
    
    # Message
    ctk.CTkLabel(
        inner,
        text=message,
        font=ctk.CTkFont(size=13),
        text_color=C["text2"],
        wraplength=400,
        justify="left",
    ).pack(anchor="w", pady=(12, 18))
    
    def close():
        win.destroy()
    
    SoftButton(inner, "知道了", close, kind="primary").pack(anchor="e")
    
    win.update_idletasks()
    x = master.winfo_rootx() + (master.winfo_width() - win.winfo_width()) // 2
    y = master.winfo_rooty() + (master.winfo_height() - win.winfo_height()) // 2
    win.geometry(f"+{x}+{y}")
    
    win.focus_force()
    win.lift()
    master.wait_window(win)

# ══════════════════════════════════════════════
#  Higher-level building blocks (v2 design system)
# ══════════════════════════════════════════════

def _bind_deep(widget, sequence: str, func, add: str = "+") -> None:
    """Bind an event on a widget and every descendant (post-construction)."""
    try:
        widget.bind(sequence, func, add)
    except Exception:
        pass
    try:
        children = widget.winfo_children()
    except Exception:
        return
    for child in children:
        _bind_deep(child, sequence, func, add)


class Divider(ctk.CTkFrame):
    """1px hairline separator."""

    def __init__(self, master, vertical: bool = False, pad: int = 0, **kw):
        kw.setdefault("fg_color", C["line"])
        kw.setdefault("height", 1 if not vertical else 0)
        kw.setdefault("width", 0 if not vertical else 1)
        super().__init__(master, corner_radius=0, **kw)
        self.pack_gap = pad


class Badge(ctk.CTkFrame):
    """Tiny rounded status chip: Badge(parent, "已启用", tone="ok")."""

    TONES = {
        "accent": ("accent_soft", "accent"),
        "ok": ("ok_bg", "ok"),
        "warn": ("warn_bg", "warn"),
        "danger": ("danger_bg", "danger"),
        "info": ("info_bg", "info"),
        "muted": ("chip", "muted"),
    }

    def __init__(self, master, text: str, tone: str = "accent", icon: str = "", **kw):
        bg_key, fg_key = self.TONES.get(tone, self.TONES["accent"])
        super().__init__(master, fg_color=C[bg_key], corner_radius=7, **kw)
        label = f"{glyph(icon)} {text}" if icon else text
        self.label = ctk.CTkLabel(
            self, text=label,
            font=ctk.CTkFont(size=TP_MICRO, weight="bold"),
            text_color=C[fg_key],
        )
        self.label.pack(padx=9, pady=3)


class SectionHeader(ctk.CTkFrame):
    """In-card section title with optional hint on the right."""

    def __init__(self, master, title: str, hint: str = "", icon: str = "",
                 **kw):
        super().__init__(master, fg_color="transparent", **kw)
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.pack(side="left")
        if icon:
            tk.Label(
                left, text=glyph(icon), font=icon_font(TP_SECTION),
                fg=C["accent"], bg=C["card"], highlightthickness=0, bd=0,
            ).pack(side="left", padx=(0, 8))
        self.title_label = ctk.CTkLabel(
            left, text=title,
            font=ctk.CTkFont(size=TP_SECTION, weight="bold"),
            text_color=C["text"],
        )
        self.title_label.pack(side="left")
        self.hint_label = None
        if hint:
            self.hint_label = ctk.CTkLabel(
                self, text=hint,
                font=ctk.CTkFont(size=TP_MICRO),
                text_color=C["faint"],
            )
            self.hint_label.pack(side="right")


class PageHeader(ctk.CTkFrame):
    """Uniform page header: icon + title + subtitle on the left, actions right.

    ``actions`` items may be ``(text, cmd, kind)`` or ``(text, cmd, kind, name)``
    or a dict. Named buttons are exposed through ``.buttons`` so callers can
    later reconfigure them (e.g. the context page's expand toggle).
    """

    def __init__(self, master, title: str, subtitle: str = "", icon: str = "",
                 actions=None, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.buttons = {}

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")

        left = ctk.CTkFrame(top, fg_color="transparent")
        left.pack(side="left", anchor="n", fill="x", expand=True)

        title_row = ctk.CTkFrame(left, fg_color="transparent")
        title_row.pack(anchor="w")

        if icon:
            mark = ctk.CTkFrame(title_row, width=34, height=34,
                                corner_radius=10, fg_color=C["accent_soft"])
            mark.pack(side="left", padx=(0, 12))
            mark.pack_propagate(False)
            tk.Label(
                mark, text=glyph(icon), font=icon_font(17),
                fg=C["accent"], bg=C["accent_soft"],
                highlightthickness=0, bd=0,
            ).place(relx=0.5, rely=0.5, anchor="center")

        self.title_label = ctk.CTkLabel(
            title_row, text=title,
            font=ctk.CTkFont(size=TP_DISPLAY, weight="bold"),
            text_color=C["text"],
        )
        self.title_label.pack(side="left")

        self.subtitle_label = None
        if subtitle:
            self.subtitle_label = ctk.CTkLabel(
                left, text=subtitle,
                font=ctk.CTkFont(size=TP_CAPTION),
                text_color=C["muted"], anchor="w", justify="left",
            )
            self.subtitle_label.pack(anchor="w", pady=(6, 0))

        if actions:
            right = ctk.CTkFrame(top, fg_color="transparent")
            right.pack(side="right", anchor="ne", padx=(16, 0))
            rows = [ctk.CTkFrame(right, fg_color="transparent") for _ in range(2)]
            rows[0].pack(anchor="e")
            per_row = 5
            need_second = len(actions) > per_row
            if need_second:
                rows[1].pack(anchor="e", pady=(6, 0))
            for i, item in enumerate(actions):
                if isinstance(item, dict):
                    text = item.get("text", "")
                    cmd = item.get("command")
                    kind = item.get("kind", "default")
                    name = item.get("name")
                    icon_name = item.get("icon", "")
                elif len(item) == 4:
                    text, cmd, kind, name = item
                    icon_name = ""
                else:
                    text, cmd, kind = item
                    name = None
                    icon_name = ""
                host = rows[1] if need_second and i >= per_row else rows[0]
                btn = SoftButton(host, text, cmd, kind=kind, compact=True,
                                 icon=icon_name)
                btn.pack(side="left", padx=(6, 0))
                if name:
                    self.buttons[name] = btn

        self.after(0, self._grow_spacer)

    def _grow_spacer(self):
        pass

    def set_subtitle(self, text: str):
        try:
            if self.subtitle_label is not None:
                self.subtitle_label.configure(text=text)
        except Exception:
            pass


class StatCard(ctk.CTkFrame):
    """KPI tile: tone-tinted icon, label, big value and a footnote."""

    TONES = {
        "accent": ("accent_soft", "accent"),
        "ok": ("ok_bg", "ok"),
        "warn": ("warn_bg", "warn"),
        "danger": ("danger_bg", "danger"),
        "info": ("info_bg", "info"),
        "neutral": ("chip", "text2"),
    }

    def __init__(self, master, label: str, value: str = "—", hint: str = "",
                 icon: str = "gauge", tone: str = "accent", **kw):
        super().__init__(
            master, fg_color=C["card"], corner_radius=RADIUS["md"],
            border_width=1, border_color=C["line"], **kw,
        )
        bg_key, fg_key = self.TONES.get(tone, self.TONES["accent"])
        self._tone_bg, self._tone_fg = C[bg_key], C[fg_key]

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=16)

        head = ctk.CTkFrame(body, fg_color="transparent")
        head.pack(fill="x")

        mark = ctk.CTkFrame(head, width=28, height=28, corner_radius=8,
                            fg_color=self._tone_bg)
        mark.pack(side="left", padx=(0, 10))
        mark.pack_propagate(False)
        tk.Label(
            mark, text=glyph(icon), font=icon_font(14),
            fg=self._tone_fg, bg=self._tone_bg,
            highlightthickness=0, bd=0,
        ).place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(
            head, text=label,
            font=ctk.CTkFont(size=TP_CAPTION),
            text_color=C["muted"],
        ).pack(side="left")

        self.value_label = ctk.CTkLabel(
            body, text=str(value),
            font=ctk.CTkFont(size=30, weight="bold"),
            text_color=C["text"], anchor="w",
        )
        self.value_label.pack(anchor="w", pady=(10, 0))

        self.hint_label = ctk.CTkLabel(
            body, text=hint or " ",
            font=ctk.CTkFont(size=TP_MICRO),
            text_color=C["faint"], anchor="w", justify="left",
        )
        self.hint_label.pack(anchor="w", pady=(2, 0))

    def set_value(self, value, hint: str | None = None, tone: str | None = None):
        try:
            self.value_label.configure(text=str(value))
            if hint is not None:
                self.hint_label.configure(text=hint)
            if tone:
                bg_key, fg_key = self.TONES.get(tone, self.TONES["accent"])
                self._tone_bg, self._tone_fg = C[bg_key], C[fg_key]
        except Exception:
            pass


class ActionCard(ctk.CTkFrame):
    """Clickable shortcut tile used on the home page."""

    def __init__(self, master, title: str, desc: str = "", icon: str = "bolt",
                 command=None, tone: str = "accent", **kw):
        super().__init__(
            master, fg_color=C["card"], corner_radius=RADIUS["md"],
            border_width=1, border_color=C["line"], **kw,
        )
        bg_key, fg_key = StatCard.TONES.get(tone, StatCard.TONES["accent"])
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=14)

        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x")

        mark = ctk.CTkFrame(row, width=30, height=30, corner_radius=9,
                            fg_color=C[bg_key])
        mark.pack(side="left", padx=(0, 10))
        mark.pack_propagate(False)
        tk.Label(
            mark, text=glyph(icon), font=icon_font(15),
            fg=C[fg_key], bg=C[bg_key], highlightthickness=0, bd=0,
        ).place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(
            row, text=title,
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=C["text"], anchor="w",
        ).pack(side="left")

        arrow = tk.Label(
            row, text=glyph("chevron_right"), font=icon_font(11),
            fg=C["faint"], bg=C["card"], highlightthickness=0, bd=0,
        )
        arrow.pack(side="right")

        if desc:
            ctk.CTkLabel(
                body, text=desc, font=ctk.CTkFont(size=TP_MICRO),
                text_color=C["muted"], anchor="w", justify="left",
                wraplength=260,
            ).pack(anchor="w", pady=(8, 0))

        self._command = command
        self._base_border = C["line"]
        if command:
            _bind_deep(self, "<Button-1>", self._click)
            _bind_deep(self, "<Enter>", self._enter)
            _bind_deep(self, "<Leave>", self._leave)

    def _click(self, _e=None):
        if self._command:
            try:
                self.after_idle(self._command)
            except Exception:
                self._command()

    def _enter(self, _e=None):
        try:
            self.configure(border_color=C["accent"])
        except Exception:
            pass

    def _leave(self, _e=None):
        try:
            self.configure(border_color=self._base_border)
        except Exception:
            pass


class EmptyState(ctk.CTkFrame):
    """Centered placeholder for empty lists / first-run screens."""

    def __init__(self, master, title: str = "暂无数据", desc: str = "",
                 icon: str = "info", action=None, action_text: str = "", **kw):
        super().__init__(master, fg_color="transparent", **kw)
        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(expand=True)

        mark = ctk.CTkFrame(box, width=52, height=52, corner_radius=16,
                            fg_color=C["bg_subtle"])
        mark.pack(pady=(0, 14))
        mark.pack_propagate(False)
        tk.Label(
            mark, text=glyph(icon), font=icon_font(22),
            fg=C["faint"], bg=C["bg_subtle"], highlightthickness=0, bd=0,
        ).place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(
            box, text=title, font=ctk.CTkFont(size=TP_SECTION, weight="bold"),
            text_color=C["text2"],
        ).pack()
        if desc:
            ctk.CTkLabel(
                box, text=desc, font=ctk.CTkFont(size=TP_MICRO),
                text_color=C["faint"], justify="center", wraplength=360,
            ).pack(pady=(6, 0))
        if action and action_text:
            SoftButton(box, action_text, action, kind="primary", icon="add").pack(
                pady=(16, 0)
            )


def metric_strip(master, items, **kw):
    """Horizontal row of StatCards. ``items`` = [(label, value, hint, icon, tone)]."""
    row = ctk.CTkFrame(master, fg_color="transparent", **kw)
    cards = []
    for i, item in enumerate(items):
        label, value = item[0], item[1]
        hint = item[2] if len(item) > 2 else ""
        icon = item[3] if len(item) > 3 else "gauge"
        tone = item[4] if len(item) > 4 else "accent"
        card = StatCard(row, label, value, hint, icon=icon, tone=tone)
        card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 12, 0))
        row.grid_columnconfigure(i, weight=1, uniform="kpi")
        cards.append(card)
    return row, cards


class ScrolledPanel(ctk.CTkScrollableFrame):
    """Scrollable content panel with themed scrollbar — used by long pages."""

    def __init__(self, master, **kw):
        kw.setdefault("fg_color", "transparent")
        kw.setdefault("scrollbar_button_color", C["line2"])
        kw.setdefault("scrollbar_button_hover_color", C["accent"])
        super().__init__(master, **kw)


# ══════════════════════════════════════════════
#  Model picker — real multi-select + image capability
# ══════════════════════════════════════════════

def _model_image_support(model: dict) -> bool:
    """Explicit declaration wins; otherwise use the model-id heuristic."""
    try:
        from api_manager import guess_image_support, model_supports_image

        if model_supports_image(model):
            return True
        if isinstance(model, dict):
            compat = model.get("compat")
            if isinstance(compat, dict) and (
                "supportsImages" in compat or "supportsImage" in compat
            ):
                return bool(compat.get("supportsImages") or compat.get("supportsImage"))
            if isinstance(model.get("input"), list) and model.get("input"):
                return any(str(x).lower() == "image" for x in model["input"])
            return guess_image_support(str(model.get("id") or ""))
    except Exception:
        pass
    compat = (model or {}).get("compat") or {}
    return bool(isinstance(compat, dict) and compat.get("supportsImages"))


def multi_select_models_dialog(master, models: List[dict],
                               title: str = "选择要加入的模型", callback=None):
    """Batch model picker.

    - real multi-select (Ctrl / Shift / Ctrl+A, plus 全选 / 反选 buttons)
    - live filter box
    - per-row image (vision) capability, toggled in bulk for the selection
    - returns ``list[dict]`` with ``id``, ``contextWindow``, ``reasoning`` and
      ``compat.supportsImages``
    """
    if callback is None:
        def callback(_):
            return None

    try:
        old = getattr(master, "_model_dialog_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            old.focus_force()
            return
    except Exception:
        pass

    state = {"image": {}, "items": []}
    for m in models or []:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id", "")).strip()
        if not mid:
            continue
        state["image"][mid] = _model_image_support(m)
        state["items"].append(m)

    win = ctk.CTkToplevel(master)
    win.title(title)
    win.transient(master)
    win.configure(fg_color=C["bg"])
    win.attributes("-topmost", True)

    shell = ctk.CTkFrame(win, fg_color=C["bg"], corner_radius=0)
    shell.pack(fill="both", expand=True, padx=18, pady=16)

    head = ctk.CTkFrame(shell, fg_color="transparent")
    head.pack(fill="x")
    ctk.CTkLabel(
        head, text=title,
        font=ctk.CTkFont(size=TP_TITLE, weight="bold"),
        text_color=C["text"],
    ).pack(side="left")
    count_lbl = ctk.CTkLabel(
        head, text="", font=ctk.CTkFont(size=TP_CAPTION),
        text_color=C["muted"],
    )
    count_lbl.pack(side="right")

    tools = ctk.CTkFrame(shell, fg_color="transparent")
    tools.pack(fill="x", pady=(12, 10))

    search = SoftEntry(tools, placeholder="搜索模型 ID / 名称…", width=260)
    search.pack(side="left")

    image_hint = ctk.CTkLabel(
        tools, text="",
        font=ctk.CTkFont(size=TP_MICRO), text_color=C["faint"],
    )
    image_hint.pack(side="right")

    # ── table ──
    table_wrap = ctk.CTkFrame(shell, fg_color=C["card"], corner_radius=12,
                              border_width=1, border_color=C["line"])
    table_wrap.pack(fill="both", expand=True)

    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Picker.Treeview", background=C["card"], fieldbackground=C["card"],
                    foreground=C["text2"], rowheight=36, borderwidth=0, font=font(TP_BODY))
    style.configure("Picker.Treeview.Heading", background=C["bg_subtle"],
                    foreground=C["muted"], font=font(TP_MICRO, bold=True),
                    borderwidth=0, relief="flat", padding=(10, 7))
    style.map("Picker.Treeview", background=[("selected", C["row_sel"])],
              foreground=[("selected", C["text"])])

    cols = ("pid", "name", "ctx", "img", "reason")
    tree = ttk.Treeview(table_wrap, columns=cols, show="headings",
                        selectmode="extended", style="Picker.Treeview", height=14)
    widths = {"pid": 340, "name": 300, "ctx": 80, "img": 96, "reason": 72}
    heads = {"pid": "模型 ID", "name": "名称", "ctx": "上下文",
             "img": "图片", "reason": "推理"}
    for col in cols:
        tree.heading(col, text=heads[col], anchor="w")
        tree.column(col, width=widths[col], minwidth=60,
                    anchor="w" if col in ("pid", "name") else "center",
                    stretch=col in ("pid", "name"))
    sb = ctk.CTkScrollbar(table_wrap, command=tree.yview, width=12,
                          fg_color="transparent", button_color=C["line2"],
                          button_hover_color=C["accent"])
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True, padx=(2, 0), pady=2)
    sb.pack(side="right", fill="y", padx=(0, 4), pady=4)

    visible = {"ids": []}

    def ctx_text(m):
        cw = m.get("contextWindow")
        try:
            cw = int(cw)
            return f"{cw // 1000}K" if cw >= 1000 else str(cw)
        except (TypeError, ValueError):
            return "—"

    def render(keep_selection=True):
        chosen = set(tree.selection()) if keep_selection else set()
        tree.delete(*tree.get_children())
        q = search.get().strip().lower()
        visible["ids"] = []
        for m in state["items"]:
            mid = str(m.get("id", ""))
            name = str(m.get("name") or mid)
            if q and q not in mid.lower() and q not in name.lower():
                continue
            img = "✓ 支持" if state["image"].get(mid) else "—"
            reason = "✓" if m.get("reasoning") else "—"
            tree.insert("", "end", iid=mid,
                        values=(mid, name, ctx_text(m), img, reason))
            visible["ids"].append(mid)
        if keep_selection:
            for iid in chosen:
                if tree.exists(iid):
                    tree.selection_add(iid)
        update_count()

    def update_count():
        n = len(tree.selection())
        img_n = sum(1 for iid in tree.selection() if state["image"].get(iid))
        count_lbl.configure(text=f"共 {len(visible['ids'])} 个 · 已选 {n} 个")
        image_hint.configure(
            text=f"选中项中 {img_n} 个标记为图片输入" if n else "提示：Ctrl/Shift 多选，Ctrl+A 全选"
        )

    def on_select(_e=None):
        update_count()
        sync_default_btn()

    tree.bind("<<TreeviewSelect>>", on_select)
    search.bind("<KeyRelease>", lambda _e: render())

    def select_all():
        tree.selection_set(visible["ids"])
        update_count()
        sync_default_btn()

    def invert():
        cur = set(tree.selection())
        tree.selection_set([i for i in visible["ids"] if i not in cur])
        update_count()
        sync_default_btn()

    def mark_image(flag: bool):
        for iid in tree.selection():
            state["image"][iid] = flag
        render()
        update_count()

    def on_double(_e=None):
        iid = tree.focus()
        if not iid:
            return
        state["image"][iid] = not state["image"].get(iid)
        render()

    tree.bind("<Double-1>", on_double)

    bar = ctk.CTkFrame(shell, fg_color="transparent")
    bar.pack(fill="x", pady=(12, 0))

    SoftButton(bar, "全选", select_all, kind="ghost", compact=True, icon="check").pack(side="left")
    SoftButton(bar, "反选", invert, kind="ghost", compact=True, icon="sync").pack(side="left", padx=(6, 0))
    SoftButton(bar, "标记图片", lambda: mark_image(True), kind="outline", compact=True,
               icon="image").pack(side="left", padx=(14, 0))
    SoftButton(bar, "取消图片", lambda: mark_image(False), kind="ghost", compact=True).pack(
        side="left", padx=(6, 0))

    _closed = [False]

    def close():
        if _closed[0]:
            return
        _closed[0] = True
        try:
            del master._model_dialog_win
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

    def collect():
        out = []
        for iid in tree.selection():
            m = next((x for x in state["items"] if str(x.get("id")) == iid), None)
            if m is None:
                out.append({"id": iid})
                continue
            entry = {"id": iid}
            if m.get("contextWindow") is not None:
                entry["contextWindow"] = m.get("contextWindow")
            if m.get("reasoning"):
                entry["reasoning"] = True
            compat = dict(m.get("compat") or {}) if isinstance(m.get("compat"), dict) else {}
            if state["image"].get(iid):
                compat["supportsImages"] = True
            else:
                compat.pop("supportsImages", None)
            if compat:
                entry["compat"] = compat
            out.append(entry)
        return out

    def ok():
        res = collect()
        if not res:
            return
        close()
        callback(res)

    def cancel():
        close()
        callback([])

    default_btn = SoftButton(bar, "设为默认", None, kind="subtle", compact=True, icon="star")

    def set_default():
        res = collect()
        if not res:
            return
        mid = res[0]["id"]
        try:
            app = getattr(master, "master_app", None) or getattr(master, "_app", None)
            provider = getattr(master, "provider_name", "")
            if app and provider:
                app.settings.set_defaults(provider=provider, model=mid)
                app.toast(f"已设为默认模型：{mid}", "ok")
                app.show_tab("api", force=True)
        except Exception:
            pass
        close()
        callback([])

    def sync_default_btn():
        try:
            n = len(tree.selection())
            default_btn.configure(state="normal" if n else "disabled")
        except Exception:
            pass

    default_btn.configure(command=set_default)
    default_btn.pack(side="left", padx=(14, 0))
    SoftButton(bar, "取消", cancel, kind="ghost", compact=True).pack(side="right")
    ok_btn = SoftButton(bar, "加入配置", ok, kind="primary", compact=True, icon="check")
    ok_btn.pack(side="right", padx=(0, 8))

    win.protocol("WM_DELETE_WINDOW", cancel)
    win.bind("<Escape>", lambda _e: cancel())
    tree.bind("<Control-a>", lambda _e: (select_all(), "break")[1])

    master._model_dialog_win = win
    render(keep_selection=False)
    sync_default_btn()

    win.update_idletasks()
    w = min(1180, max(820, master.winfo_width() - 80))
    h = min(680, max(520, master.winfo_height() - 100))
    x = master.winfo_rootx() + (master.winfo_width() - w) // 2
    y = master.winfo_rooty() + (master.winfo_height() - h) // 2
    win.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
    win.minsize(700, 480)

    try:
        win.grab_set()
    except Exception:
        pass
    win.lift()
    win.focus_force()
    search.focus_set()

    def _lift(_e=None):
        try:
            if win.winfo_exists():
                win.lift()
        except Exception:
            pass

    win.bind("<FocusIn>", _lift, add=True)
