"""
NavButton — lightweight sidebar navigation row (Frame + icon Label + text Label).

Native tk widgets only: no Canvas, no per-widget rounded-rect redraw, so the
whole sidebar renders instantly and hover feels immediate.
"""

import tkinter as tk
from typing import Callable, Optional

from ui_theme import C, glyph, icon_font


class NavButton(tk.Frame):
    """Sidebar navigation button with icon + label + hover/active states."""

    def __init__(
        self,
        parent,
        *,
        text: str,
        command: Callable[[], None],
        bg: str,
        hover_bg: str,
        active_bg: str,
        fg: str,
        active_fg: str,
        font,
        icon: str = "",
        height: int = 40,
        indicator: Optional[tk.Widget] = None,
        **kw,
    ):
        super().__init__(
            parent,
            bg=bg,
            highlightthickness=0,
            bd=0,
            height=height,
            cursor="hand2",
            **kw,
        )
        self.pack_propagate(False)

        self._command = command
        self._active = False
        self._hover = False
        self._bg = bg
        self._hover_bg = hover_bg
        self._active_bg = active_bg
        self._fg = fg
        self._active_fg = active_fg
        self._indicator = indicator

        if icon:
            self.icon_label = tk.Label(
                self,
                text=glyph(icon),
                font=icon_font(14),
                fg=fg,
                bg=bg,
                width=2,
                anchor="center",
                highlightthickness=0,
                bd=0,
                cursor="hand2",
            )
            self.icon_label.pack(side="left", padx=(12, 2), pady=0, fill="y")
        else:
            self.icon_label = None

        self.label = tk.Label(
            self,
            text=text,
            font=font,
            fg=fg,
            bg=bg,
            anchor="w",
            justify="left",
            highlightthickness=0,
            bd=0,
            padx=6 if icon else 16,
            cursor="hand2",
        )
        self.label.pack(side="left", fill="both", expand=True)

        for widget in self._parts():
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)
            widget.bind("<Button-1>", self._on_click)

    def _parts(self):
        parts = [self, self.label]
        if self.icon_label is not None:
            parts.append(self.icon_label)
        return parts

    # ── state ──
    def _paint(self, bg: str, fg: str):
        try:
            self.configure(bg=bg)
            self.label.configure(bg=bg, fg=fg)
            if self.icon_label is not None:
                self.icon_label.configure(
                    bg=bg, fg=fg if self._active else C["muted"]
                )
        except Exception:
            pass

    def _on_enter(self, _e=None):
        if not self._active:
            self._hover = True
            self._paint(self._hover_bg, self._fg)

    def _on_leave(self, _e=None):
        if not self._active:
            self._hover = False
            self._paint(self._bg, self._fg)

    def _on_click(self, _e=None):
        if self._command:
            self._command()

    def set_active(self, active: bool):
        self._active = active
        if active:
            self._paint(self._active_bg, self._active_fg)
            if self.icon_label is not None:
                try:
                    self.icon_label.configure(fg=self._active_fg)
                except Exception:
                    pass
        else:
            self._paint(self._bg, self._fg)
        if self._indicator is not None:
            try:
                self._indicator.configure(
                    fg_color=self._active_fg if active else "transparent"
                )
            except Exception:
                pass

    # Backwards-compatible configure() used by older call sites
    def configure(self, **kw):
        if "fg_color" in kw:
            self._active_bg = kw.pop("fg_color")
        if "text_color" in kw:
            self.label.configure(fg=kw.pop("text_color"))
        if "text" in kw:
            self.label.configure(text=kw.pop("text"))
        super().configure(**kw)

    config = configure
