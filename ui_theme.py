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
        # Main backgrounds — warm dark slate palette
        "bg": "#0a0a0f",
        "bg_elev": "#14141a",
        "bg_subtle": "#1e1e28",
        "sidebar": "#0c0c14",
        "sidebar_hover": "#1a1a26",
        "card": "#14141a",
        "shadow": "#06060a",  # for simulated card shadow

        # Borders
        "line": "#1e1e28",
        "line2": "#2e2e3a",

        # Text
        "text": "#f5f5f5",
        "text2": "#c8c8d0",
        "muted": "#90909e",
        "faint": "#606070",

        # Accent — vibrant indigo-blue
        "accent": "#6366f1",
        "accent_h": "#818cf8",
        "accent_soft": "#1e1b4b",
        "accent_text": "#eef2ff",

        # Status
        "ok": "#34d399",
        "ok_bg": "#064e3b",
        "danger": "#f87171",
        "danger_bg": "#451a1a",
        "warn": "#fbbf24",
        "warn_bg": "#451a03",

        # Table
        "row": "#14141a",
        "row_alt": "#1a1a24",
        "row_sel": "#1e1b4b",
        "row_hover": "#1c1c28",
    },
    "light": {
        # Main backgrounds — clean warm light
        "bg": "#f8f8fa",
        "bg_elev": "#ffffff",
        "bg_subtle": "#f0f0f4",
        "sidebar": "#f2f2f6",
        "sidebar_hover": "#e4e4ec",
        "card": "#ffffff",
        "shadow": "#e0e0e8",

        # Borders
        "line": "#e4e4ec",
        "line2": "#d0d0d8",

        # Text
        "text": "#0a0a14",
        "text2": "#3a3a48",
        "muted": "#707080",
        "faint": "#a0a0b0",

        # Accent — vibrant indigo-blue
        "accent": "#6366f1",
        "accent_h": "#818cf8",
        "accent_soft": "#e0e7ff",
        "accent_text": "#312e81",

        # Status
        "ok": "#059669",
        "ok_bg": "#d1fae5",
        "danger": "#dc2626",
        "danger_bg": "#fee2e2",
        "warn": "#d97706",
        "warn_bg": "#fef3c7",

        # Table
        "row": "#ffffff",
        "row_alt": "#f8f8fc",
        "row_sel": "#e0e7ff",
        "row_hover": "#f0f0f8",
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
    "display": 26,
    "title": 20,
    "section": 15,
    "body": 13,
    "caption": 11,
    "micro": 10,
}


# ──────────────────────────────────────────────
#  Card — Elevated container with rounded corners
# ──────────────────────────────────────────────
class Card(ctk.CTkFrame):
    """Elevated card. Soft elevation via border only (no nested pack shadow).

    Nested shadow frames break parent pack/grid geometry; keep layout-safe.
    """

    def __init__(self, master, pad: int = 18, shadow: bool = False, **kw):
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

# ──────────────────────────────────────────────
#  SoftButton — Modern rounded button
# ──────────────────────────────────────────────
class SoftButton(ctk.CTkButton):
    """Modern button with multiple styles"""
    
    def __init__(
        self,
        master,
        text: str,
        command: Optional[Callable] = None,
        kind: str = "default",
        compact: bool = False,
        **kw,
    ):
        # Style mapping
        styles = {
            "primary": {
                "fg_color": C["accent"],
                "hover_color": C["accent_h"],
                "text_color": "#ffffff",
            },
            "danger": {
                "fg_color": C["danger_bg"],
                "hover_color": C["danger"],
                "text_color": C["danger"],
            },
            "ghost": {
                "fg_color": "transparent",
                "hover_color": C["bg_subtle"],
                "text_color": C["text2"],
            },
            "default": {
                "fg_color": C["bg_subtle"],
                "hover_color": C["line2"],
                "text_color": C["text"],
            },
        }
        
        style = styles.get(kind, styles["default"])

        height = kw.pop("height", 32 if compact else 40)
        font_size = 12 if compact else 13
        if "font" not in kw:
            kw["font"] = ctk.CTkFont(size=font_size, weight="bold")
        # Compact mode: tighter width based on text length
        if compact and "width" not in kw:
            kw["width"] = max(52, len(text) * 16 + 20)


        super().__init__(
            master,
            text=text,
            command=self._safe_command,
            corner_radius=RADIUS["sm"],
            height=height,
            **style,
            **kw,
        )

        self._user_command = command

    def _safe_command(self):
        """Defer command execution so the click handler completes before
        the widget may be destroyed (avoids 'bad window path name')."""
        if self._user_command:
            # Use after_idle to let tkinter finish internal focus/event processing
            self.after_idle(self._user_command)

# ──────────────────────────────────────────────
#  SoftEntry — Modern input field
# ──────────────────────────────────────────────
class SoftEntry(ctk.CTkEntry):
    """Modern entry with placeholder + focus ring micro-interaction."""

    def __init__(self, master, placeholder: str = "", show: str = "", **kw):
        super().__init__(
            master,
            placeholder_text=placeholder,
            show=show if show else None,
            corner_radius=RADIUS["sm"],
            border_width=1,
            border_color=C["line"],
            fg_color=C["bg_elev"],
            text_color=C["text"],
            placeholder_text_color=C["faint"],
            **kw,
        )
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)

    def _on_focus_in(self, _e=None):
        try:
            self.configure(border_color=C["accent"])
        except Exception:
            pass

    def _on_focus_out(self, _e=None):
        try:
            self.configure(border_color=C["line"])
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

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ── ttk style ──
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "PiTable.Treeview",
            background=C["bg_elev"],
            foreground=C["text"],
            fieldbackground=C["bg_elev"],
            rowheight=row_h,
            borderwidth=0,
            font=font(12),
        )
        style.configure(
            "PiTable.Treeview.Heading",
            background=C["sidebar"],
            foreground=C["text2"],
            font=font(12, bold=True),
            borderwidth=0,
            relief="flat",
            padding=(12, 8),
        )
        style.map(
            "PiTable.Treeview",
            background=[("selected", C["row_sel"])],
            foreground=[("selected", C["text"])],
        )
        style.map(
            "PiTable.Treeview.Heading",
            background=[("active", C["sidebar"])],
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
        self.tree.grid(row=0, column=0, sticky="nsew")

        # Scrollbar
        self.scroll = ctk.CTkScrollbar(
            self,
            orientation="vertical",
            width=16,
            corner_radius=0,
            border_spacing=0,
            fg_color=C["bg_elev"],
            button_color=C["line"],
            button_hover_color=C["accent"],
            command=self.tree.yview,
        )
        self.scroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=self.scroll.set)

        # Configure columns
        mins = list(min_widths or [80] * len(self.columns))
        if len(mins) != len(self.columns):
            mins = [80] * len(self.columns)
        for i, (col_name, w) in enumerate(zip(self.columns, mins)):
            self.tree.column(f"col{i}", width=w, minwidth=48, stretch=True)
            self.tree.heading(f"col{i}", text=col_name, anchor="w")

        # Bind events
        self.tree.bind("<ButtonRelease-1>", self._on_click)
        self.tree.bind("<Double-1>", self._on_dbl)
        self.tree.bind("<Button-3>", self._on_right)
        self.tree.bind("<Button-2>", self._on_right)

    # ── Public API ──

    def set_rows(self, rows: List[dict]):
        self.rows = rows
        self.selected = -1
    def _alive(self):
        try:
            return bool(self.tree.winfo_exists())
        except Exception:
            return False

    def set_rows(self, rows: List[dict]):
        if not self._alive():
            return
        self.rows = rows
        self._sel_guard = True
        try:
            self.tree.delete(*self.tree.get_children())
            for i, row in enumerate(rows):
                vals = list(row.get("values") or [])
                while len(vals) < len(self.columns):
                    vals.append("")
                tag = "even" if i % 2 == 0 else "odd"
                self.tree.insert("", "end", iid=str(i), values=vals[:len(self.columns)], tags=(tag,))
        finally:
            self._sel_guard = False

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
    def __init__(self, master, text: str, kind: str = "info", ms: int = 1600):
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        
        colors = {
            "info": (C["accent"], "#ffffff"),
            "ok": (C["ok"], "#ffffff"),
            "error": (C["danger"], "#ffffff"),
            "warn": (C["warn"], "#000000"),
        }
        
        bg, fg = colors.get(kind, colors["info"])
        
        # Rounded frame
        frame = ctk.CTkFrame(self, fg_color=bg, corner_radius=10)
        frame.pack(padx=2, pady=2)
        
        label = ctk.CTkLabel(
            frame,
            text=text,
            font=ctk.CTkFont(size=13),
            text_color=fg,
        )
        label.pack(padx=20, pady=12)
        
        self.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
        y = master.winfo_rooty() + 56
        self.geometry(f"+{x}+{y}")
        
        self.after(ms, self.destroy)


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


def multi_select_models_dialog(master, models: List[dict], title: str = "选择要加入的模型", callback=None):
    """Non-blocking model selection dialog. Calls callback(list[dict]) on close."""
    if callback is None:
        callback = lambda _: None
    
    try:
        old = getattr(master, "_model_dialog_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            old.focus_force()
            return
    except Exception:
        pass
    
    win = ctk.CTkToplevel(master)
    win.title(title)
    win.transient(master)
    win.resizable(False, False)
    win.attributes("-topmost", True)
    
    card = ctk.CTkFrame(win, fg_color=C["bg_elev"], corner_radius=16)
    card.pack(padx=2, pady=2, fill="both", expand=True)
    
    inner = ctk.CTkFrame(card, fg_color="transparent")
    inner.pack(padx=20, pady=18, fill="both", expand=True)
    
    ctk.CTkLabel(
        inner,
        text=title,
        font=ctk.CTkFont(size=17, weight="bold"),
        text_color=C["text"],
    ).pack(anchor="w")
    
    ctk.CTkLabel(
        inner,
        text="按住 ⌘ 或 Ctrl 可多选。已存在的模型会自动跳过。",
        font=ctk.CTkFont(size=12),
        text_color=C["muted"],
    ).pack(anchor="w", pady=(6, 12))
    
    # Dedupe models
    items: List[Tuple[str, str]] = []
    seen = set()
    for m in models:
        mid = str(m.get("id", "")).strip()
        if not mid or mid in seen:
            continue
        seen.add(mid)
        name = str(m.get("name", mid)).strip() or mid
        ctx = m.get("contextWindow")
        items.append((mid, name, ctx))
    # Header + scrollable list
    all_state = [False]
    cb_all_var = ctk.IntVar(value=0)
    sel_vars: List[tk.IntVar] = []
    row_frames: List[tk.Frame] = []
    
    header = ctk.CTkFrame(inner, fg_color="transparent", height=32)
    header.pack(fill="x")
    header.pack_propagate(False)
    header.grid_columnconfigure(0, weight=0, minsize=42)
    header.grid_columnconfigure(1, weight=3)
    header.grid_columnconfigure(2, weight=2)
    header.grid_columnconfigure(3, weight=1)
    
    def _apply_row_color_safe(_row, _sv, _idx):
        try:
            if _sv.get():
                _bg = C["row_sel"]
            else:
                _bg = C["row_alt"] if _idx % 2 == 1 else C["row"]
            _row.configure(bg=_bg)
            for child in _row.winfo_children():
                child.configure(bg=_bg)
        except Exception:
            pass
    
    def _on_all_change():
        v = cb_all_var.get()
        for sv in sel_vars:
            sv.set(v)
        all_state[0] = v == 1
        for i, (rf, sv) in enumerate(zip(row_frames, sel_vars)):
            _apply_row_color_safe(rf, sv, i)
    
    select_all_cb = ctk.CTkCheckBox(
        header, text="", variable=cb_all_var, command=_on_all_change,
        width=22, height=22, corner_radius=4,
        fg_color=C["accent"], hover_color=C["accent_h"],
        border_color=C["line2"],
    )
    select_all_cb.grid(row=0, column=0, padx=(4, 8), sticky="w")
    
    ctk.CTkLabel(
        header, text="模型 ID",
        font=ctk.CTkFont(size=12, weight="bold"),
        text_color=C["muted"], anchor="w",
    ).grid(row=0, column=1, sticky="ew", padx=(0, 8))
    ctk.CTkLabel(
        header, text="名称",
        font=ctk.CTkFont(size=12, weight="bold"),
        text_color=C["muted"], anchor="w",
    ).grid(row=0, column=2, sticky="ew", padx=(0, 6))
    ctk.CTkLabel(
        header, text="上下文",
        font=ctk.CTkFont(size=12, weight="bold"),
        text_color=C["muted"], anchor="w",
    ).grid(row=0, column=3, sticky="ew", padx=(0, 6))
    list_window = ctk.CTkFrame(inner, fg_color=C["bg_subtle"], corner_radius=10)
    list_window.pack(fill="both", expand=True, pady=(4, 0))
    
    scroll_canvas = tk.Canvas(list_window, bg=C["bg_subtle"], highlightthickness=0, bd=0)
    vbar = tk.Scrollbar(list_window, orient="vertical", command=scroll_canvas.yview)
    vbar.pack(side="right", fill="y")
    scroll_canvas.pack(side="left", fill="both", expand=True)
    scroll_canvas.configure(yscrollcommand=vbar.set)
    
    rows_host = tk.Frame(scroll_canvas, bg=C["bg_subtle"], highlightthickness=0, bd=0)
    rows_win = scroll_canvas.create_window(0, 0, window=rows_host, anchor="nw")
    
    def _on_scroll():
        try:
            scroll_canvas.configure(scrollregion=scroll_canvas.bbox("all"))
            w = scroll_canvas.winfo_width()
            if w > 1:
                scroll_canvas.itemconfigure(rows_win, width=w)
        except Exception:
            pass
    rows_host.bind("<Configure>", lambda _e: _on_scroll())
    scroll_canvas.bind("<Configure>", lambda e: scroll_canvas.itemconfigure(rows_win, width=e.width))
    
    def _wheel(e):
        try:
            if e.delta:
                if sys.platform == 'darwin':
                    scroll_canvas.yview_scroll(int(-e.delta * 2), "units")
                else:
                    scroll_canvas.yview_scroll(int(-e.delta / 120), "units")
            elif getattr(e, "num", 0) == 4:
                scroll_canvas.yview_scroll(-1, "units")
            elif getattr(e, "num", 0) == 5:
                scroll_canvas.yview_scroll(1, "units")
        except Exception:
            pass
    scroll_canvas.bind("<MouseWheel>", _wheel)
    scroll_canvas.bind("<Button-4>", _wheel)
    scroll_canvas.bind("<Button-5>", _wheel)
    
    # tk.Checkbutton style
    _cb_style = {
        "bg": C["bg_subtle"],
        "fg": C["accent"],
        "selectcolor": C["bg_elev"],
        "activebackground": C["bg_subtle"],
        "activeforeground": C["accent"],
        "highlightthickness": 0,
        "bd": 0,
        "relief": "flat",
        "indicatoron": True,
        "anchor": "w",
    }
    
    def _redraw_rows():
        for rf in row_frames:
            try:
                rf.destroy()
            except Exception:
                pass
        row_frames.clear()
        sel_vars.clear()
        for i, (mid, name, ctx) in enumerate(items):
            sv = tk.IntVar(value=1 if all_state[0] else 0)
            bg = C["row_alt"] if i % 2 == 1 else C["row"]
            row = tk.Frame(rows_host, bg=bg, highlightthickness=0, bd=0, height=32)
            row.pack(fill="x", padx=2, pady=1)
            row.pack_propagate(False)
            row.grid_columnconfigure(1, weight=3)
            row.grid_columnconfigure(2, weight=2)
            row.grid_columnconfigure(3, weight=1)

            def _toggle(_sv=sv, _row=row, _i=i):
                if _sv.get():
                    _sv.set(0)
                else:
                    _sv.set(1)
                _apply_row_color(_row, _sv, _i)
                _sync_all_state()
            row.bind("<Button-1>", lambda _e, _f=_toggle: _f())
            
            def _apply_row_color(_row, _sv, _idx):
                try:
                    if _sv.get():
                        _row.configure(bg=C["row_sel"])
                        for child in _row.winfo_children():
                            child.configure(bg=C["row_sel"])
                    else:
                        _bg = C["row_alt"] if _idx % 2 == 1 else C["row"]
                        _row.configure(bg=_bg)
                        for child in _row.winfo_children():
                            child.configure(bg=_bg)
                except Exception:
                    pass
            
            cb = tk.Checkbutton(
                row, variable=sv,
                command=lambda _sv=sv, _row=row, _i=i: (_apply_row_color(_row, _sv, _i), _sync_all_state()),
                **{**_cb_style, "bg": bg},
            )
            cb.grid(row=0, column=0, padx=(8, 6), pady=4, sticky="w")
            
            lbl_id = tk.Label(
                row, text=mid, anchor="w", justify="left",
                font=font(12), fg=C["text"], bg=bg, highlightthickness=0, bd=0,
            )
            lbl_id.grid(row=0, column=1, sticky="ew", padx=(0, 8))
            
            lbl_name = tk.Label(
                row, text=name, anchor="w", justify="left",
                font=font(11), fg=C["muted"], bg=bg, highlightthickness=0, bd=0,
            )
            lbl_name.grid(row=0, column=2, sticky="ew", padx=(0, 6))

            ctx_text = ""
            if ctx:
                try:
                    cval = int(ctx)
                    ctx_text = f"{cval / 1000:.0f}K" if cval >= 1000 else str(cval)
                except (TypeError, ValueError):
                    ctx_text = str(ctx)
            lbl_ctx = tk.Label(
                row, text=ctx_text, anchor="w", justify="left",
                font=font(11), fg=C["accent_text"] if ctx_text else C["muted"],
                bg=bg, highlightthickness=0, bd=0,
            )
            lbl_ctx.grid(row=0, column=3, sticky="ew", padx=(0, 8))

            def _row_wheel(e, _f=_wheel): _f(e)
            for w in (row, cb, lbl_id, lbl_name, lbl_ctx):
                w.bind("<MouseWheel>", _row_wheel, add=True)
                w.bind("<Button-4>", _row_wheel, add=True)
                w.bind("<Button-5>", _row_wheel, add=True)
            
            sel_vars.append(sv)
            row_frames.append(row)
            _apply_row_color(row, sv, i)
        _on_scroll()
    
    def _sync_all_state():
        try:
            n_sel = sum(1 for sv in sel_vars if sv.get())
            if n_sel == 0:
                cb_all_var.set(0)
                all_state[0] = False
            elif n_sel == len(sel_vars):
                cb_all_var.set(1)
                all_state[0] = True
            else:
                cb_all_var.set(0)
                all_state[0] = False
        except Exception:
            pass
    
    def _get_selected() -> List[dict]:
        out = []
        for sv, (mid, _name, ctx) in zip(sel_vars, items):
            if sv.get():
                entry: dict = {"id": mid}
                if ctx is not None:
                    entry["contextWindow"] = ctx
                out.append(entry)
        return out
    
    if items:
        _redraw_rows()
    
    bar = ctk.CTkFrame(inner, fg_color="transparent")
    bar.pack(fill="x", pady=(14, 0))
    
    _closed = [False]
    
    # Prevent GC from destroying the window after function returns
    master._model_dialog_win = win
    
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
        win.destroy()
    
    def ok():
        result = _get_selected()
        close()
        callback(result)
    
    def cancel():
        close()
        callback([])
    
    def set_default_and_close():
        selected = _get_selected()
        if selected:
            mid = str(selected[0].get("id", "") if isinstance(selected[0], dict) else selected[0])
            try:
                app = getattr(master, 'master_app', None)
                if app and getattr(master, 'provider_name', ''):
                    app.settings.set_defaults(provider=master.provider_name, model=mid)
                    app.toast(f"已设为默认模型: {mid}", "ok")
                    app.show_tab("api", force=True)
            except Exception:
                pass
        close()
        callback([])
    
    SoftButton(bar, "取消", cancel, kind="ghost").pack(side="left")
    SoftButton(bar, "设为默认模型", set_default_and_close, kind="default").pack(side="left", padx=(10, 0))
    ctk.CTkFrame(bar, fg_color="transparent").pack(side="left", expand=True, fill="x")
    SoftButton(bar, "加入配置", ok, kind="primary").pack(side="right")
    
    win.protocol("WM_DELETE_WINDOW", cancel)
    win.bind("<Escape>", lambda _e: cancel())
    
    win.update_idletasks()
    w, h = 780, 580
    x = master.winfo_rootx() + (master.winfo_width() - w) // 2
    y = master.winfo_rooty() + (master.winfo_height() - h) // 2
    win.geometry(f"{w}x{h}+{x}+{y}")
    
    try:
        win.grab_set()
    except Exception:
        pass
    win.lift()
    win.focus_force()

    # Keep the dialog on top — transient windows on Windows sink behind the
    # parent once they lose focus, which looks like the dialog "vanished".
    def _lift_on_focus(_e=None):
        try:
            if win.winfo_exists():
                win.lift()
                win.attributes("-topmost", True)
        except Exception:
            pass

    win.bind("<FocusIn>", _lift_on_focus, add=True)
    win.after(80, _lift_on_focus)
