"""
NavButton — Lightweight Frame+Label sidebar nav button.
Replaces CTkButton for the sidebar to eliminate Canvas widget overhead.
"""
import tkinter as tk
from typing import Callable


class NavButton(tk.Frame):
    """Sidebar navigation button using native tk widgets (Frame+Label).

    Much lighter than CTkButton — no Canvas, no _draw, instant hover.
    """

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
        height: int = 42,
        **kw,
    ):
        super().__init__(
            parent,
            bg=bg,
            highlightthickness=0,
            bd=0,
            height=height,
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
            padx=12,
        )
        self.label.pack(fill="both", expand=True)

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.label.bind("<Enter>", self._on_enter)
        self.label.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.label.bind("<Button-1>", self._on_click)

    def _on_enter(self, _e=None):
        if not self._active:
            self._hover = True
            self.configure(bg=self._hover_bg)
            self.label.configure(bg=self._hover_bg)

    def _on_leave(self, _e=None):
        if not self._active:
            self._hover = False
            self.configure(bg=self._bg)
            self.label.configure(bg=self._bg)

    def _on_click(self, _e=None):
        if self._command:
            self._command()

    def set_active(self, active: bool):
        self._active = active
        if active:
            self.configure(bg=self._active_bg)
            self.label.configure(bg=self._active_bg, fg=self._active_fg)
        else:
            self.configure(bg=self._bg)
            self.label.configure(bg=self._bg, fg=self._fg)

    def configure(self, **kw):
        """Support fg_color / text_color for compatibility with _highlight_nav."""
        if "fg_color" in kw:
            self._active_bg = kw.pop("fg_color")
        if "text_color" in kw:
            self.label.configure(fg=kw.pop("text_color"))
        super().configure(**kw)