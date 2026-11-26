#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pi Manager — Modern UI with CustomTkinter
- API list + provider/model management
- Chat session context management
- Dependencies / Device info
"""

# future imports MUST come first per Python rules
from __future__ import annotations

# ⚠️  CRITICAL: DPI awareness MUST be set BEFORE importing any GUI library (tkinter/customtkinter)
# If this is called after importing tkinter, Windows DPI virtualization is already active,
# causing the entire window to be bitmap-stretched and look blurry.
import sys
if sys.platform.startswith("win"):
    try:
        import ctypes
        try:
            # Windows 10 Creators Update+: Per-Monitor V2 (best quality, no bitmap stretching)
            ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
        except Exception:
            try:
                # Windows 8.1+: Per-Monitor DPI awareness
                ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
            except Exception:
                try:
                    # Fallback for older Windows
                    ctypes.windll.user32.SetProcessDPIAware()
                except Exception:
                    pass
    except Exception:
        pass

from typing import Optional

import os
import tkinter as tk

# Fix imports for PyInstaller
if getattr(sys, "frozen", False):
    BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import customtkinter as ctk
from ui_theme import (
    C,
    PAGE_PAD,
    RADIUS,
    SIDEBAR_W,
    SoftButton,
    SoftSelect,
    Toast,
    alert_dialog,
    confirm_dialog,
    font,
    glyph,
    icon_font,
    apply_tk_scaling,
    post_ui,
    start_ui_pump,
)
from nav_button import NavButton

from api_manager import APIConfig
from extension_manager import ContextManager, SettingsManager
from pi_paths import discover_pi_paths
from stats import StatsManager
# dialogs / pages / session_manager: lazy-imported on first use
# Heavy modules (dialogs / pages / sessions) are lazy-imported on first use

class AliasDialog:
    """Lightweight alias input dialog using tk.Toplevel."""

    def __init__(self, master, session_path: str, current: str = ""):
        import tkinter as tk
        self.result = None

        self._top = tk.Toplevel(master)
        self._top.title("设置别名")
        self._top.resizable(False, False)
        self._top.transient(master)
        self._top.overrideredirect(True)
        self._top.attributes("-topmost", True)
        self._top.configure(bg=C["bg"])

        # Size
        w, h = 420, 200
        sw = master.winfo_screenwidth()
        sh = master.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self._top.geometry(f"{w}x{h}+{x}+{y}")

        # Card
        card = tk.Frame(
            self._top, bg=C["card"], highlightthickness=1,
            highlightbackground=C["line"], bd=0,
        )
        card.pack(fill="both", expand=True, padx=2, pady=2)

        tk.Label(
            card, text="会话别名", font=font(14, bold=True),
            fg=C["text"], bg=C["card"],
        ).pack(anchor="w", padx=20, pady=(18, 4))

        tk.Label(
            card, text="设置一个易记的名称，方便下次快速找到这段对话",
            font=font(11), fg=C["muted"], bg=C["card"],
        ).pack(anchor="w", padx=20, pady=(0, 10))

        # Entry
        entry = tk.Entry(
            card, font=font(13), bg=C["bg_subtle"], fg=C["text"],
            insertbackground=C["accent"], relief="flat", bd=8,
            highlightthickness=1, highlightbackground=C["line"],
        )
        entry.pack(fill="x", padx=20, pady=(0, 14))
        entry.insert(0, current)

        # Buttons
        btn_row = tk.Frame(card, bg=C["card"], bd=0, highlightthickness=0)
        btn_row.pack(fill="x", padx=20, pady=(0, 14))

        cancel = SoftButton(
            btn_row, "取消", kind="ghost", height=34, width=88,
            command=lambda: self._close(None),
        )
        cancel.pack(side="right", padx=(8, 0))

        save = SoftButton(
            btn_row, "保存", kind="primary", height=34, width=88,
            command=lambda: self._close(entry.get()),
        )
        save.pack(side="right")

        # Keyboard shortcuts
        self._top.bind("<Return>", lambda _e: self._close(entry.get()))
        self._top.bind("<Escape>", lambda _e: self._close(None))

        # Force focus into the entry (overrideredirect windows need focus_force)
        self._top.after(120, lambda: entry.focus_force())
        self._top.after(150, lambda: entry.selection_range(0, "end"))

    def _close(self, value):
        if self._top:
            self._top.destroy()
            self._top = None
        self.result = value

    def __bool__(self):
        return self.result is not None


class PiManagerApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        # Apply correct Tk scaling based on system DPI FIRST — prevents blurry text
        apply_tk_scaling(self)

        # Suppress 'bad window path name' TclError from customtkinter internal
        # after callbacks (focus_set on destroyed dropdown labels etc.)
        self.report_callback_exception = self._handle_tk_error

        # Configure appearance
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        # Window setup — show window first, load data later
        self.title("pi Manager")
        self._set_app_icon()
        self.geometry("1240x820")
        self.minsize(1040, 700)

        # State
        self.tab = "api"
        self.selected_provider = ""
        self.selected_model = ""
        self._selected_session_path = ""
        self._provider_dialog = None
        self._pages: dict[str, ctk.CTkFrame] = {}
        self._current_page: Optional[ctk.CTkFrame] = None
        self._favorite_sessions: set = set()  # session file paths
        self._current_page: Optional[ctk.CTkFrame] = None
        self._current_theme = "dark"

        # Lazy-init placeholders (loaded in _init_data)
        self.paths = discover_pi_paths()  # needed for layout (prefs path)
        self.api = None
        self.settings = SettingsManager(self.paths)  # lightweight
        self.ctx = ContextManager(self.paths)  # lightweight
        self.stats = StatsManager(self.paths)  # lightweight
        self.sessions = None  # heavy: scans all sessions
        self._path_cache = self.paths
        self._data_loaded = False

        # Thread → UI queue (Tkinter is not thread safe)
        start_ui_pump(self)

        # Window activation → restore the last focused entry (see _track_entry_focus)
        self._last_entry_focus = None
        self.bind_all("<FocusIn>", self._track_entry_focus, add="+")
        self.bind("<FocusIn>", self._restore_entry_focus, add="+")
        self.bind("<Map>", self._restore_entry_focus, add="+")

        # Build UI skeleton first (fast, no data)
        self._build_layout()
        self._center()
        self._setup_shortcuts()

        # Show home tab immediately (no data needed).
        # Defer to after first paint: home page build (~400ms of Canvas rendering) blocks
        # the window from appearing if done synchronously.
        self._show_blank_home()
        # Only rebuild the real home page if the user hasn't navigated elsewhere yet.
        self.after(120, self._build_real_home)
        self.after(50, self._init_data)

    def _show_blank_home(self):
        """Instant placeholder for the home tab so the window paints immediately."""
        try:
            page = ctk.CTkFrame(self.page_host, fg_color="transparent")
            page.pack(fill="both", expand=True)
            self._blank_home = page
            self._current_page = page
            self.tab = "home"
            self._highlight_nav("home")
            self.update_idletasks()
        except Exception:
            pass

    def _build_real_home(self):
        """Replace the blank placeholder with the real home page (post-paint)."""
        blank = getattr(self, "_blank_home", None)
        self._blank_home = None
        if blank is not None:
            try:
                if self._current_page is blank:
                    self._current_page = None
                blank.pack_forget()
                blank.destroy()
            except Exception:
                pass
        # Never cache the placeholder: the real page is rebuilt on next visit
        self._pages.pop("home", None)
        if self.tab == "home":
            self.show_tab("home")

    def _set_app_icon(self):
        """Set the application icon (Windows .ico, macOS .icns)."""
        try:
            import sys
            if getattr(sys, "frozen", False):
                base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
            else:
                base = os.path.dirname(os.path.abspath(__file__))
            ico_path = os.path.join(base, "pi_manager.ico")
            if os.path.isfile(ico_path):
                self.iconbitmap(ico_path)
            # Also set for taskbar (Windows)
            self.wm_iconbitmap(ico_path) if os.path.isfile(ico_path) else None
        except Exception:
            pass  # icon is cosmetic, don't crash on missing file

    def _handle_tk_error(self, exc, val, tb):
        """Suppress TclError from pending after callbacks on destroyed widgets."""
        import traceback, tkinter
        if isinstance(val, tkinter.TclError):
            msg = str(val)
            if "bad window path name" in msg or "invalid command name" in msg:
                return
        traceback.print_exception(exc, val, tb)

    # ── Focus management ────────────────────────────────────────────────
    # Symptom this fixes: type half a sentence, alt-tab away, come back — and no
    # entry accepts keyboard input any more. Overrideredirect / topmost helper
    # windows leave the Windows focus on a dead toplevel, so Tk keeps its own
    # internal focus while the OS delivers keys nowhere.
    def _track_entry_focus(self, event=None):
        widget = getattr(event, "widget", None) if event is not None else None
        if widget is None:
            return
        try:
            cls = widget.winfo_class()
        except Exception:
            return
        if cls in ("Entry", "TEntry", "Text"):
            self._last_entry_focus = widget

    def _restore_entry_focus(self, event=None):
        if event is not None and getattr(event, "widget", None) is not self:
            return
        widget = getattr(self, "_last_entry_focus", None)
        if widget is None:
            return
        try:
            if not widget.winfo_exists():
                return
        except Exception:
            return
        try:
            self.after(30, lambda w=widget: self._safe_focus(w))
        except Exception:
            pass

    @staticmethod
    def _safe_focus(widget):
        try:
            if widget.winfo_exists():
                widget.focus_set()
        except Exception:
            pass

    def _init_data(self):
        """Load essential data after first paint. Sessions deferred until needed."""
        self._path_cache = discover_pi_paths()
        self.paths = self._path_cache
        self.api = APIConfig(self.paths)
        try:
            self.api.ensure_compat_all()
        except Exception:
            pass
        # Load favorites from settings
        try:
            favs = self.settings.data.get("favorite_sessions", [])
            if isinstance(favs, list):
                self._favorite_sessions = set(favs)
        except Exception:
            pass
        self._data_loaded = True

    def _ensure_data(self):
        """Ensure core config is loaded (for tabs that need it)."""
        if not self._data_loaded:
            self._init_data()

    def _ensure_sessions(self):
        """Lazy-create ChatSessionManager only when context/session features need it."""
        self._ensure_data()
        if self.sessions is None:
            from session_manager import ChatSessionManager
            self.sessions = ChatSessionManager(self.paths or self._get_paths())

    def _get_paths(self):
        """Get cached paths, re-scan only if forced."""
        if self._path_cache is None:
            self._path_cache = discover_pi_paths()
        return self._path_cache

    def _center(self):
        """Center the window on the active screen, clamped to the work area.

        The old implementation used a hard-coded 1320x880 plus raw screen size,
        which pushed the window off-screen on 150% DPI / multi-monitor setups.
        """
        self.update_idletasks()
        try:
            sw = int(self.winfo_screenwidth())
            sh = int(self.winfo_screenheight())
        except Exception:
            sw, sh = 1600, 900
        w = max(1024, min(1320, int(sw * 0.78)))
        h = max(700, min(900, int(sh * 0.82)))
        try:
            self.geometry(f"{w}x{h}")
            self.update_idletasks()
            self.eval("tk::PlaceWindow . center")
        except Exception:
            x = max((sw - w) // 2, 0)
            y = max((sh - h) // 2, 0)
            self.geometry(f"{w}x{h}+{x}+{y}")
        try:
            self.update_idletasks()
            x = max(0, min(self.winfo_x(), max(sw - w, 0)))
            y = max(0, min(self.winfo_y(), max(sh - h, 0)))
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def _build_layout(self):
        """Sidebar + top bar + page host. Rebuilt on theme switch."""
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ── Sidebar ──
        self.sidebar = ctk.CTkFrame(
            self, width=SIDEBAR_W, corner_radius=0, fg_color=C["sidebar"], border_width=0
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        # Logo / brand
        logo = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        logo.pack(fill="x", padx=18, pady=(22, 18))

        mark = ctk.CTkFrame(logo, width=38, height=38, corner_radius=11,
                            fg_color=C["accent"])
        mark.pack(side="left", padx=(0, 12))
        mark.pack_propagate(False)
        ctk.CTkLabel(
            mark, text="π", font=ctk.CTkFont(size=21, weight="bold"),
            text_color="#ffffff",
        ).place(relx=0.5, rely=0.5, anchor="center")

        brand = ctk.CTkFrame(logo, fg_color="transparent")
        brand.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            brand, text="pi Manager",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=C["text"], anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand, text="本地 AI 配置控制台",
            font=ctk.CTkFont(size=10), text_color=C["faint"], anchor="w",
        ).pack(anchor="w", pady=(1, 0))

        # Navigation (grouped)
        self.nav_buttons = {}
        self._nav_active_bar = {}
        nav_groups = [
            ("工作区", [
                ("home", "首页", "home"),
                ("api", "API 管理", "api"),
                ("context", "聊天上下文", "context"),
                ("stats", "用量统计", "stats"),
            ]),
            ("工具", [
                ("packages", "依赖包", "packages"),
                ("device", "设备信息", "device"),
                ("subagent", "子代理", "subagent"),
            ]),
            ("系统", [
                ("settings", "设置", "settings"),
            ]),
        ]

        for gi, (group_title, items) in enumerate(nav_groups):
            tk.Label(
                self.sidebar, text=group_title, font=font(10, bold=True),
                fg=C["faint"], bg=C["sidebar"], anchor="w",
                highlightthickness=0, bd=0,
            ).pack(fill="x", padx=26, pady=((16 if gi else 2), 6))

            for key, label, icon_name in items:
                row = tk.Frame(self.sidebar, bg=C["sidebar"], height=40,
                               highlightthickness=0, bd=0)
                row.pack(fill="x", padx=10, pady=1)
                row.pack_propagate(False)

                bar = ctk.CTkFrame(row, width=3, fg_color="transparent", corner_radius=2)
                bar.place(x=0, rely=0.5, anchor="w", relheight=0.58)

                btn = NavButton(
                    row,
                    text=label,
                    icon=icon_name,
                    command=lambda k=key: self.show_tab(k),
                    bg=C["sidebar"],
                    hover_bg=C["sidebar_hover"],
                    active_bg=C["sidebar_hover"],
                    fg=C["muted"],
                    active_fg=C["accent"],
                    font=font(13),
                    height=40,
                )
                btn.pack(fill="both", expand=True, padx=(4, 0))
                self._nav_active_bar[key] = bar
                self.nav_buttons[key] = btn

        # Spacer pushes the launch panel to the bottom
        tk.Frame(self.sidebar, bg=C["sidebar"], highlightthickness=0, bd=0).pack(
            fill="both", expand=True
        )

        # Launch panel host (filled after first paint)
        self._sidebar_launch_host = tk.Frame(
            self.sidebar, bg=C["sidebar"], highlightthickness=0, bd=0
        )
        self._sidebar_launch_host.pack(fill="x", padx=12, pady=(0, 6))
        self.after(120, self._build_sidebar_launch_panel)

        # Footer
        foot = tk.Frame(self.sidebar, bg=C["sidebar"], highlightthickness=0, bd=0)
        foot.pack(side="bottom", fill="x", padx=18, pady=(0, 12))
        tk.Label(
            foot, text="v1.1.0", font=font(10), fg=C["faint"], bg=C["sidebar"],
            anchor="w", highlightthickness=0, bd=0,
        ).pack(side="left")
        tk.Label(
            foot, text=f"Py {sys.version_info.major}.{sys.version_info.minor}",
            font=font(10), fg=C["faint"], bg=C["sidebar"], anchor="e",
            highlightthickness=0, bd=0,
        ).pack(side="right")

        # ── Content area ──
        self.content = ctk.CTkFrame(self, corner_radius=0, fg_color=C["bg"])
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(1, weight=1)

        top_bar = ctk.CTkFrame(self.content, fg_color="transparent", height=44)
        top_bar.grid(row=0, column=0, sticky="ew", padx=PAGE_PAD, pady=(14, 0))
        top_bar.grid_columnconfigure(0, weight=1)

        self.page_crumb = ctk.CTkLabel(
            top_bar, text="", font=ctk.CTkFont(size=12),
            text_color=C["faint"], anchor="w",
        )
        self.page_crumb.grid(row=0, column=0, sticky="w")

        tools = ctk.CTkFrame(top_bar, fg_color="transparent")
        tools.grid(row=0, column=1, sticky="e")

        self.theme_switch = ctk.CTkSwitch(
            tools,
            text="深色" if getattr(self, "_current_theme", "dark") == "dark" else "浅色",
            width=44,
            font=ctk.CTkFont(size=12),
            text_color=C["muted"],
            fg_color=C["line2"],
            progress_color=C["accent"],
            button_color=C["text"],
            button_hover_color=C["accent_h"],
            command=self._toggle_theme,
        )
        self.theme_switch.pack(side="right")
        if getattr(self, "_current_theme", "dark") == "dark":
            self.theme_switch.select()
        else:
            self.theme_switch.deselect()

        # Page host
        self.page_host = ctk.CTkFrame(self.content, fg_color="transparent")
        self.page_host.grid(row=1, column=0, sticky="nsew",
                            padx=PAGE_PAD, pady=(10, 18))
        self.page_host.grid_columnconfigure(0, weight=1)
        self.page_host.grid_rowconfigure(0, weight=1)

    def _toggle_theme(self):
        """Toggle between dark and light mode"""
        if self.theme_switch.get():
            self._current_theme = "dark"
            ctk.set_appearance_mode("dark")
            self._update_theme_colors("dark")
        else:
            self._current_theme = "light"
            ctk.set_appearance_mode("light")
            self._update_theme_colors("light")
        self._sync_theme_label()
        # Rebuild entire UI to apply new colors
        self._rebuild_ui()

    def _sync_theme_label(self):
        try:
            self.theme_switch.configure(
                text="深色" if self._current_theme == "dark" else "浅色"
            )
        except Exception:
            pass

    def _update_theme_colors(self, mode: str):
        """Update color scheme based on mode"""
        from ui_theme import update_colors
        update_colors(mode)

    def _rebuild_ui(self):
        """Rebuild entire UI with new theme colors"""
        for widget in self.winfo_children():
            try:
                widget.destroy()
            except Exception:
                pass
        self._pages = {}
        self._current_page = None
        self._blank_home = None
        self._last_entry_focus = None
        self._sidebar_launch_host = None
        # Clear stale widget references (the widgets were destroyed above)
        for attr in (
            "provider_table", "session_table", "pkg_table", "session_count_lbl",
            "session_search", "_all_session_rows", "sidebar_terminal",
            "sidebar_cwd_lbl", "sidebar_launch_tip", "sidebar_wt_log",
            "session_terminal", "context_expand_btn", "context_resume_btn",
        ):
            if hasattr(self, attr):
                try:
                    delattr(self, attr)
                except Exception:
                    pass
        self._build_layout()
        try:
            if self._current_theme == "light":
                self.theme_switch.deselect()
            else:
                self.theme_switch.select()
        except Exception:
            pass
        self.show_tab(self.tab, force=True)

    def _reload(self):
        self._path_cache = discover_pi_paths()
        self.paths = self._path_cache
        # Reuse the existing APIConfig when the file is unchanged: creating a
        # second instance makes concurrent snapshots overwrite each other.
        try:
            same_file = (
                getattr(self, "api", None) is not None
                and getattr(self.api, "config_file", "") == self.paths.models_file
            )
        except Exception:
            same_file = False
        if same_file:
            try:
                self.api.reload()
            except Exception:
                self.api = APIConfig(self.paths)
        else:
            self.api = APIConfig(self.paths)
        try:
            self.api.ensure_compat_all()
        except Exception:
            pass
        self.settings = SettingsManager(self.paths)
        self.ctx = ContextManager(self.paths)
        # Invalidate sessions so next access rescans
        self.sessions = None
        # Load favorites
        try:
            favs = self.settings.data.get("favorite_sessions", [])
            if isinstance(favs, list):
                self._favorite_sessions = set(favs)
        except Exception:
            pass
        self._data_loaded = True

    def show_tab(self, key: str, force: bool = False):
        # No-op if same tab and page exists
        if (
            not force
            and key == getattr(self, "tab", None)
            and key in self._pages
            and self._pages[key].winfo_exists()
        ):
            self._highlight_nav(key)
            return

        self.tab = key
        self._highlight_nav(key)

        # Hide current page
        if self._current_page is not None:
            try:
                self._current_page.pack_forget()
            except Exception:
                pass

        # Force rebuild: clear cache for this tab
        if force:
            old = self._pages.pop(key, None)
            if old is not None:
                try:
                    old.destroy()
                except Exception:
                    pass
            self._reload()

        # Ensure core data; sessions only when opening context
        self._ensure_data()
        if key == "context":
            self._ensure_sessions()

        # Return cached page if available
        if key in self._pages:
            page = self._pages[key]
            try:
                if page.winfo_exists():
                    page.pack(fill="both", expand=True)
                    self._current_page = page
                    # Refresh data for this tab
                    self._refresh_tab_data(key)
                    return
            except Exception:
                self._pages.pop(key, None)

        # Build new page
        page = ctk.CTkFrame(self.page_host, fg_color="transparent")
        page.pack(fill="both", expand=True)
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(0, weight=1)

        from pages import (
            build_api_page,
            build_context_page,
            build_device_page,
            build_home_page,
            build_packages_page,
            build_settings_page,
            build_stats_page,
            build_subagent_page,
        )

        try:
            if key == "home":
                build_home_page(self, page)
            elif key == "api":
                build_api_page(self, page)
            elif key == "context":
                build_context_page(self, page)
            elif key == "stats":
                build_stats_page(self, page)
            elif key == "packages":
                build_packages_page(self, page)
            elif key == "subagent":
                build_subagent_page(self, page)
            elif key == "settings":
                build_settings_page(self, page)
            else:
                def _build_device(p=page):
                    try:
                        if not p.winfo_exists():
                            return
                        build_device_page(self, p)
                    except Exception:
                        self._report_page_error("device", p)
                self.after(10, _build_device)
        except Exception:
            # Never leave the user staring at a blank page: report + offer retry
            self._report_page_error(key, page)

        self._pages[key] = page
        self._current_page = page

    def _report_page_error(self, key: str, page=None):
        """Surface a page build failure instead of silently swallowing it."""
        import traceback

        err = traceback.format_exc()
        try:
            print(f"[pages] build failed for {key}:\n{err}", file=sys.stderr)
        except Exception:
            pass
        try:
            if page is not None and page.winfo_exists():
                box = ctk.CTkFrame(page, fg_color="transparent")
                box.pack(expand=True)
                ctk.CTkLabel(
                    box, text="页面加载失败",
                    font=ctk.CTkFont(size=16, weight="bold"),
                    text_color=C["danger"],
                ).pack()
                last = err.strip().splitlines()[-1] if err.strip() else "未知错误"
                ctk.CTkLabel(
                    box, text=last,
                    font=ctk.CTkFont(size=11), text_color=C["muted"],
                    wraplength=520, justify="left",
                ).pack(pady=(8, 0))
                SoftButton(
                    box, "重试", lambda k=key: self.show_tab(k, force=True),
                    kind="primary", icon="refresh",
                ).pack(pady=(14, 0))
        except Exception:
            pass
        try:
            self.toast(f"{self._TAB_LABELS.get(key, key)} 加载失败", "error")
        except Exception:
            pass

    def _refresh_tab_data(self, key: str):
        """Refresh data for a cached page without rebuilding the UI."""
        if key == "api":
            self._populate_provider_table()
        elif key == "context":
            self._reload_sessions()
            self._refresh_context_files()
        elif key == "packages":
            self._reload_packages()


    _TAB_LABELS = {
        "home": "首页",
        "api": "API 管理",
        "context": "聊天上下文",
        "stats": "用量统计",
        "packages": "依赖包",
        "device": "设备信息",
        "subagent": "子代理",
        "settings": "设置",
    }

    def _highlight_nav(self, key: str):
        for k, btn in self.nav_buttons.items():
            if k == key:
                btn.set_active(True)
                if k in self._nav_active_bar:
                    self._nav_active_bar[k].configure(fg_color=C["accent"])
            else:
                btn.set_active(False)
                if k in self._nav_active_bar:
                    self._nav_active_bar[k].configure(fg_color="transparent")
        try:
            label = self._TAB_LABELS.get(key, key)
            if getattr(self, "page_crumb", None) is not None:
                self.page_crumb.configure(text=f"pi Manager  ›  {label}")
        except Exception:
            pass

    def toast(self, text: str, kind: str = "info"):
        Toast(self, text, kind=kind)

    # ── API handlers ──
    def _on_provider_select(self, row: dict):
        p = row.get("payload") or {}
        self.selected_provider = p.get("name") or row["values"][0]

    def open_new_provider(self):
        self._open_provider_dialog(mode="new", name="")

    def open_edit_provider(self):
        name = self.selected_provider
        if not name:
            sel = None
            if hasattr(self, "provider_table"):
                sel = self.provider_table.get_selected()
            if sel:
                name = (sel.get("payload") or {}).get("name") or sel["values"][0]
        if not name:
            self.toast("请先选择一个提供商", "warn")
            return
        self._open_provider_dialog(mode="edit", name=name)

    def _open_provider_dialog(self, mode: str, name: str):
        if self._provider_dialog is not None:
            try:
                if self._provider_dialog.winfo_exists():
                    self._provider_dialog.lift()
                    self._provider_dialog.focus_force()
                    return
            except Exception:
                self._provider_dialog = None

        def on_saved(provider_name: str):
            if provider_name:
                self.selected_provider = provider_name

        def on_close():
            self._provider_dialog = None
            if self.tab == "api":
                self.after(50, lambda: self._force_refresh_api())

        from dialogs import ProviderManageDialog

        self._provider_dialog = ProviderManageDialog(
            self,
            api=self.api,
            settings=self.settings,
            provider_name=name,
            mode=mode,
            on_saved=on_saved,
            on_close=on_close,
        )

    def _force_refresh_api(self):
        """Refresh API data without destroying the page (no flash)."""
        if not hasattr(self, "provider_table") or not self.provider_table.winfo_exists():
            self.show_tab("api", force=True)
            return
        self._reload()
        self._populate_provider_table()
        self.selected_provider = ""

    def _populate_provider_table(self):
        """Reload provider rows into existing table without page rebuild."""
        from api_manager import API_TYPES as _AT
        from pages import mask_key
        defaults = self.settings.get_defaults()
        dp = defaults.get("defaultProvider") or ""
        rows = []
        for p in self.api.list_providers():
            api_label = p.get("api") or "openai-completions"
            for v, lab in _AT:
                if v == api_label:
                    api_label = lab
                    break
            is_def = "✓" if p["name"] == dp else ""
            rows.append({
                "values": [
                    p["name"],
                    api_label,
                    str(p["modelCount"]),
                    mask_key(p["apiKey"]),
                    p["baseUrl"] or "—",
                    is_def,
                ],
                "payload": p,
            })
        self.provider_table.set_rows(rows)
        # clear selection highlight
        self.provider_table.selected_set.clear()
        self.provider_table._paint_selected()

    def _popup_option_menu(self, values, command, x_root: int, y_root: int):
        """Show a native context menu near the cursor."""
        menu = tk.Menu(self, tearoff=0)
        try:
            menu.configure(
                bg=C["card"], fg=C["text"],
                activebackground=C["accent"], activeforeground="#ffffff",
                bd=1, relief="solid", selectcolor=C["accent"],
            )
        except Exception:
            pass
        for v in values:
            menu.add_command(label=v, command=lambda v=v: self._popup_choice(command, v))
        try:
            menu.tk_popup(x_root, y_root)
        finally:
            try:
                menu.grab_release()
            except Exception:
                pass

    def _popup_choice(self, command, choice):
        """Invoke the popup command safely (menu may be gone by then)."""
        try:
            command(choice)
        except Exception:
            pass

    def _provider_context_menu(self, row: dict, x: int, y: int):
        p = row.get("payload") or {}
        name = p.get("name") or (row.get("values") or [""])[0]
        if not name:
            return
        self.selected_provider = name
        self._popup_option_menu(
            ["设为默认", "编辑", "删除"],
            lambda choice: self._handle_provider_context(choice, name),
            x,
            y,
        )

    def _resolve_default_model_for_provider(self, provider: str, preferred: str = "") -> str:
        """Pick a model id that exists on the provider (preferred → current → first)."""
        provider = (provider or "").strip()
        if not provider:
            return ""
        try:
            models = self.api.list_models(provider)
        except Exception:
            models = []
        ids = [str(m.get("id") or "").strip() for m in models if m.get("id")]
        if not ids:
            return ""
        preferred = (preferred or "").strip()
        if preferred and preferred in ids:
            return preferred
        try:
            current = (self.settings.get_defaults().get("defaultModel") or "").strip()
        except Exception:
            current = ""
        if current and current in ids:
            return current
        return ids[0]

    def _set_default_provider(self, name: str, model: str = "") -> str:
        """Set default provider and ensure defaultModel is valid for it. Returns model used."""
        name = (name or "").strip()
        if not name:
            raise ValueError("提供商名称不能为空")
        mid = self._resolve_default_model_for_provider(name, preferred=model)
        # Always write both so switching providers cannot leave a stale model id.
        self.settings.set_defaults(provider=name, model=mid)
        return mid

    def _clear_defaults_if_provider(self, name: str) -> None:
        """If deleted provider was the default, clear or switch to another provider."""
        name = (name or "").strip()
        if not name:
            return
        try:
            defaults = self.settings.get_defaults()
        except Exception:
            return
        if (defaults.get("defaultProvider") or "") != name:
            return
        # Prefer another remaining provider
        try:
            others = [p.get("name") for p in self.api.list_providers() if p.get("name") and p.get("name") != name]
        except Exception:
            others = []
        if others:
            self._set_default_provider(others[0])
        else:
            self.settings.set_defaults(provider="", model="")

    def _handle_provider_context(self, choice: str, name: str):
        if choice == "设为默认":
            try:
                mid = self._set_default_provider(name)
            except Exception as e:
                self.toast(f"设置默认失败：{e}", "error")
                return
            if mid:
                self.toast(f"已设为默认: {name} / {mid}", "ok")
            else:
                self.toast(f"已设为默认: {name}（该提供商暂无模型，请先添加）", "warn")
            self._force_refresh_api()
        elif choice == "编辑":
            self.open_edit_provider()
        elif choice == "删除":
            if confirm_dialog(self, "确认删除", f"确定删除提供商 {name}？"):
                self._clear_defaults_if_provider(name)
                self.api.remove_provider(name)
                if self.selected_provider == name:
                    self.selected_provider = ""
                self.toast("已删除", "ok")
                self._force_refresh_api()

    # ── Session handlers ──
    def _reload_sessions(self):
        """Load sessions into the session table (scan in background thread)."""
        self._ensure_sessions()
        if not hasattr(self, "session_table"):
            return
        import threading

        def _scan() -> list:
            sess = self.sessions  # snapshot reference (avoid race with _reload)
            sett = self.settings
            try:
                session_list = sess.list_sessions()
            except Exception:
                session_list = []
            aliases: dict = {}
            try:
                raw = sett.data.get("session_aliases", {})
                if isinstance(raw, dict):
                    aliases = raw
            except Exception:
                pass
            rows = []
            for s in session_list:
                try:
                    path = s.get("path", "") or s.get("file", "")
                    alias = aliases.get(path, "") or ""
                    s["alias"] = alias
                    rows.append({
                        "values": [
                            s.get("timestamp_h") or s.get("modified_h") or "—",
                            s.get("cwd_short") or "—",
                            s.get("preview") or s.get("name") or "—",
                            str(s.get("user_messages") or 0),
                            s.get("model") or "—",
                            alias or "—",
                            s.get("size_h") or "—",
                        ],
                        "payload": s,
                    })
                except Exception:
                    continue
            return rows

        def _apply(rows):
            self._all_session_rows = rows
            self._update_session_filter_options()
            sel_path = getattr(self, "_selected_session_path", "") or ""
            if sel_path and not os.path.isfile(sel_path):
                self._clear_session_selection()
            else:
                payload = getattr(self, "_selected_session_payload", None) or {}
                if isinstance(payload, dict):
                    p = payload.get("path") or ""
                    if p and not os.path.isfile(p):
                        self._clear_session_selection()
            self._filter_sessions()
            self._update_context_expand_btn()

        def _done(rows):
            try:
                _apply(rows)
            except Exception:
                pass

        def _run():
            rows = _scan()
            try:
                post_ui(lambda r=rows: _done(r))
            except Exception:
                pass

        threading.Thread(target=_run, daemon=True).start()

    def _filter_sessions(self, debounce_ms: int = 120):
        """Debounced filter to avoid rebuilding table on every keystroke."""
        if not hasattr(self, "session_table"):
            return
        aid = getattr(self, "_filter_sessions_after", None)
        if aid is not None:
            try:
                self.after_cancel(aid)
            except Exception:
                pass
        self._filter_sessions_after = self.after(
            max(0, int(debounce_ms)), self._filter_sessions_now
        )

    def _filter_sessions_now(self):
        self._filter_sessions_after = None
        if not hasattr(self, "session_table"):
            return
        try:
            if not self.session_table.winfo_exists():
                return
        except Exception:
            return
        rows = list(getattr(self, "_all_session_rows", []) or [])
        q = ""
        if hasattr(self, "session_search"):
            try:
                q = (self.session_search.get() or "").strip().lower()
            except Exception:
                q = ""
        if q:
            filtered = []
            for row in rows:
                s = row.get("payload") or {}
                hay = " ".join([
                    str(s.get("cwd_short") or ""),
                    str(s.get("cwd") or ""),
                    str(s.get("preview") or ""),
                    str(s.get("model") or ""),
                    str(s.get("provider") or ""),
                    str(s.get("name") or ""),
                    str(s.get("timestamp_h") or ""),
                    str(s.get("alias") or ""),  # alias in payload
                ]).lower()
                if q in hay:
                    filtered.append(row)
            rows = filtered

        # 时间范围过滤：全部 / 今天 / 7天 / 30天
        tf = "all"
        try:
            if hasattr(self, "session_time_filter"):
                tf = self.session_time_filter.get() or "all"
        except Exception:
            pass
        if tf and tf != "all":
            import datetime as _dt
            now = _dt.datetime.now()
            if tf == "today":
                cutoff = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elif tf == "7d":
                cutoff = now - _dt.timedelta(days=7)
            else:
                cutoff = now - _dt.timedelta(days=30)
            cutoff_ts = cutoff.timestamp()
            rows = [r for r in rows if (r.get("payload") or {}).get("mtime") and (r.get("payload") or {}).get("mtime") >= cutoff_ts]

        # 模型过滤
        mf = ""
        try:
            if hasattr(self, "session_model_filter"):
                mf = self.session_model_filter.get() or ""
        except Exception:
            pass
        if mf:
            rows = [r for r in rows if str((r.get("payload") or {}).get("model") or "") == mf]

        # 提供商过滤
        pf = ""
        try:
            if hasattr(self, "session_provider_filter"):
                pf = self.session_provider_filter.get() or ""
        except Exception:
            pass
        if pf:
            rows = [r for r in rows if str((r.get("payload") or {}).get("provider") or "") == pf]

        filtering = bool(q or mf or pf or (tf and tf != "all"))
        self.session_table.set_rows(rows)
        if hasattr(self, "session_count_lbl"):
            try:
                if self.session_count_lbl.winfo_exists():
                    total = len(getattr(self, "_all_session_rows", []) or [])
                    if not rows:
                        self.session_count_lbl.configure(text="暂无匹配会话" if filtering else "暂无会话")
                    elif filtering:
                        self.session_count_lbl.configure(text=f"显示 {len(rows)} / 共 {total} 个会话")
                    else:
                        self.session_count_lbl.configure(text=f"共 {len(rows)} 个会话")
            except Exception:
                pass

    def _update_session_filter_options(self):
        """会话加载完成后，重建模型 / 提供商过滤下拉的选项。"""
        rows = list(getattr(self, "_all_session_rows", []) or [])
        models = []
        providers = []
        seen_m, seen_p = set(), set()
        for row in rows:
            s = row.get("payload") or {}
            m = str(s.get("model") or "").strip()
            p = str(s.get("provider") or "").strip()
            if m and m not in seen_m:
                seen_m.add(m)
                models.append(m)
            if p and p not in ("—", "") and p not in seen_p:
                seen_p.add(p)
                providers.append(p)
        models.sort()
        providers.sort()
        model_sel = getattr(self, "session_model_filter", None)
        if model_sel is not None:
            try:
                cur = model_sel.get()
                model_sel.set_options([("", "全部模型")] + [(m, m) for m in models], value=cur if cur in models else "")
            except Exception:
                pass
        prov_sel = getattr(self, "session_provider_filter", None)
        if prov_sel is not None:
            try:
                cur = prov_sel.get()
                prov_sel.set_options([("", "全部提供商")] + [(p, p) for p in providers], value=cur if cur in providers else "")
            except Exception:
                pass

    # ── 全局指令文件（AGENTS.md / SYSTEM.md / APPEND_SYSTEM.md）──

    def _refresh_context_files(self):
        """刷新全局指令文件列表到表格。"""
        table = getattr(self, "context_files_table", None)
        if table is None:
            return
        try:
            if not table.winfo_exists():
                return
        except Exception:
            return
        try:
            items = self.ctx.list_context_files()
        except Exception as e:
            self.toast(f"读取全局指令文件失败：{e}", "error")
            items = []
        self._context_files = items
        rows = []
        for it in items:
            exists = bool(it.get("exists"))
            rows.append({
                "values": [
                    it.get("name") or "—",
                    "存在" if exists else "不存在",
                    it.get("size") or 0,
                    str(it.get("lines") or 0),
                    it.get("preview") or "（空）",
                ],
                "payload": it,
            })
        try:
            table.set_rows(rows)
        except Exception:
            pass
        cur = getattr(self, "_selected_context_file", "") or ""
        if cur:
            for it in items:
                if it.get("name") == cur:
                    self._on_context_file_select({"payload": it})
                    break
        else:
            self._set_context_file_ui("", None)

    def _set_context_file_ui(self, name: str, item):
        """根据选中文件刷新编辑器状态与按钮提示。"""
        self._selected_context_file = name or ""
        editor = getattr(self, "context_file_editor", None)
        status = getattr(self, "context_file_status", None)
        if name and item:
            exists = bool(item.get("exists"))
            try:
                if editor is not None and editor.winfo_exists():
                    editor.configure(state="normal")
                    editor.delete("1.0", "end")
                    editor.insert("1.0", self.ctx.read_file(name))
            except Exception:
                pass
            if status is not None:
                try:
                    s = f"{name} · {'存在' if exists else '不存在（可点新建）'} · {item.get('size') or 0} B · {item.get('lines') or 0} 行"
                    status.configure(text=s, text_color=C["accent"] if exists else C["warn"])
                except Exception:
                    pass
        else:
            try:
                if editor is not None and editor.winfo_exists():
                    editor.configure(state="normal")
                    editor.delete("1.0", "end")
            except Exception:
                pass
            if status is not None:
                try:
                    status.configure(text="未选择文件", text_color=C["faint"])
                except Exception:
                    pass

    def _on_context_file_select(self, row: dict):
        """选中指令文件后加载内容到编辑器。"""
        item = (row or {}).get("payload") or {}
        name = item.get("name") or ""
        if not name:
            return
        try:
            self._set_context_file_ui(name, item)
        except Exception as e:
            self.toast(f"读取文件失败：{e}", "error")

    def _save_context_file(self):
        """保存当前编辑器内容到选中的全局指令文件。"""
        name = getattr(self, "_selected_context_file", "") or ""
        if not name:
            self.toast("请先选择一个指令文件", "warn")
            return
        editor = getattr(self, "context_file_editor", None)
        content = ""
        if editor is not None:
            try:
                content = editor.get("1.0", "end")
            except Exception:
                pass
        try:
            self.ctx.write_file(name, content)
            self.toast(f"已保存：{name}", "ok")
            self._refresh_context_files()
        except Exception as e:
            self.toast(f"保存失败：{e}", "error")

    def _new_context_file(self):
        """新建（若选中文件不存在）一个空的全局指令文件。"""
        name = getattr(self, "_selected_context_file", "") or ""
        if not name:
            self.toast("请先选择一个指令文件", "warn")
            return
        item = None
        for it in getattr(self, "_context_files", []) or []:
            if it.get("name") == name:
                item = it
                break
        if item and item.get("exists"):
            self.toast(f"{name} 已存在，可直接编辑保存", "info")
            return
        try:
            self.ctx.write_file(name, "")
            self.toast(f"已创建：{name}", "ok")
            self._refresh_context_files()
        except Exception as e:
            self.toast(f"创建失败：{e}", "error")

    def _delete_context_file(self):
        """删除选中的全局指令文件（仅当存在）。"""
        name = getattr(self, "_selected_context_file", "") or ""
        if not name:
            self.toast("请先选择一个指令文件", "warn")
            return
        item = None
        for it in getattr(self, "_context_files", []) or []:
            if it.get("name") == name:
                item = it
                break
        if not (item and item.get("exists")):
            self.toast(f"{name} 不存在", "info")
            return
        if not confirm_dialog(self, "确认删除", f"确定删除全局指令文件 {name}？\n删除后 pi 将不再加载该指令。"):
            return
        try:
            ok = self.ctx.delete_file(name)
            if ok:
                self.toast(f"已删除：{name}", "ok")
            else:
                self.toast(f"删除失败：{name}", "error")
            self._refresh_context_files()
        except Exception as e:
            self.toast(f"删除失败：{e}", "error")

    def _open_context_files_dialog(self):
        """打开全局指令文件编辑器弹窗（不占用 context 页空间）。"""
        import customtkinter as ctk
        from ui_theme import DataTable, SoftButton, SoftSelect, C as _C
        old = getattr(self, "_cf_dialog_win", None)
        try:
            if old is not None and old.winfo_exists():
                old.lift()
                old.focus_force()
                return
        except Exception:
            pass
        win = ctk.CTkToplevel(self)
        win.title("全局指令文件编辑")
        win.transient(self)
        win.geometry("760x560")
        try:
            self._cf_dialog_win = win
        except Exception:
            pass
        card = ctk.CTkFrame(win, fg_color=_C["bg_elev"], corner_radius=16)
        card.pack(padx=2, pady=2, fill="both", expand=True)
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(padx=20, pady=16, fill="both", expand=True)

        hdr = ctk.CTkFrame(inner, fg_color="transparent")
        hdr.pack(fill="x")
        ctk.CTkLabel(
            hdr, text="全局指令文件", font=ctk.CTkFont(size=16, weight="bold"), text_color=_C["text"],
        ).pack(side="left")
        ctk.CTkLabel(
            hdr, text="编辑后 pi 会话将加载这些指令", font=ctk.CTkFont(size=11), text_color=_C["faint"],
        ).pack(side="left", padx=(10, 0))
        SoftButton(hdr, "刷新", self._refresh_context_files_dialog, kind="ghost", compact=True).pack(side="right")

        table = DataTable(
            inner,
            columns=["文件", "状态", "大小", "行数", "预览"],
            col_weights=[3, 1, 1, 1, 7],
            min_widths=[140, 56, 56, 48, 260],
            on_select=lambda row: self._on_cf_dialog_select(row, table, editor, status),
            row_h=32,
        )
        table.pack(fill="x", pady=(10, 0))

        editor = ctk.CTkTextbox(
            inner, height=200, wrap="word",
            fg_color=_C["bg"], text_color=_C["text"], font=ctk.CTkFont(size=12),
            corner_radius=8, border_width=1, border_color=_C["line"],
        )
        editor.pack(fill="both", expand=True, pady=(10, 0))

        act = ctk.CTkFrame(inner, fg_color="transparent")
        act.pack(fill="x", pady=(10, 0))
        status = ctk.CTkLabel(act, text="未选择文件", font=ctk.CTkFont(size=11), text_color=_C["faint"])
        status.pack(side="left", fill="x", expand=True)
        SoftButton(act, "删除", lambda: self._delete_cf_dialog(table, editor, status), kind="danger", compact=True).pack(side="right", padx=(6, 0))
        SoftButton(act, "新建", lambda: self._new_cf_dialog(table, editor, status), kind="default", compact=True).pack(side="right", padx=(6, 0))
        SoftButton(act, "保存", lambda: self._save_cf_dialog(table, editor, status), kind="primary", compact=True).pack(side="right", padx=(6, 0))
        self._cf_dialog_table = table
        self._cf_dialog_editor = editor
        self._cf_dialog_status = status
        self._selected_context_file = ""
        self._refresh_context_files_dialog()

    def _refresh_context_files_dialog(self):
        """刷新弹窗里的指令文件列表。"""
        table = getattr(self, "_cf_dialog_table", None)
        if table is None:
            return
        try:
            items = self.ctx.list_context_files()
        except Exception:
            items = []
        self._context_files = items
        rows = []
        for it in items:
            exists = bool(it.get("exists"))
            rows.append({
                "values": [
                    it.get("name") or "—",
                    "存在" if exists else "不存在",
                    it.get("size") or 0,
                    str(it.get("lines") or 0),
                    it.get("preview") or "（空）",
                ],
                "payload": it,
            })
        try:
            table.set_rows(rows)
        except Exception:
            pass

    def _on_cf_dialog_select(self, row, table, editor, status):
        item = (row or {}).get("payload") or {}
        name = item.get("name") or ""
        if not name:
            return
        self._selected_context_file = name
        try:
            content = self.ctx.read_file(name)
            editor.delete("1.0", "end")
            editor.insert("1.0", content)
            exists = bool(item.get("exists"))
            status.configure(text=f"{name} · {'已存在，可编辑保存' if exists else '不存在，点「新建」创建'}")
        except Exception as e:
            self.toast(f"读取失败：{e}", "error")

    def _save_cf_dialog(self, table, editor, status):
        name = getattr(self, "_selected_context_file", "") or ""
        if not name:
            self.toast("请先选择一个指令文件", "warn")
            return
        try:
            content = editor.get("1.0", "end")
            self.ctx.write_file(name, content)
            self.toast(f"已保存：{name}", "ok")
            self._refresh_context_files_dialog()
        except Exception as e:
            self.toast(f"保存失败：{e}", "error")

    def _new_cf_dialog(self, table, editor, status):
        name = getattr(self, "_selected_context_file", "") or ""
        if not name:
            self.toast("请先选择一个指令文件", "warn")
            return
        try:
            item = None
            for it in getattr(self, "_context_files", []) or []:
                if it.get("name") == name:
                    item = it
                    break
            if item and item.get("exists"):
                self.toast(f"{name} 已存在，可直接编辑保存", "info")
                return
            self.ctx.write_file(name, "")
            self.toast(f"已创建：{name}", "ok")
            self._refresh_context_files_dialog()
        except Exception as e:
            self.toast(f"创建失败：{e}", "error")

    def _delete_cf_dialog(self, table, editor, status):
        name = getattr(self, "_selected_context_file", "") or ""
        if not name:
            self.toast("请先选择一个指令文件", "warn")
            return
        if not confirm_dialog(self, "确认删除", f"确定删除全局指令文件 {name}？"):
            return
        try:
            ok = self.ctx.delete_file(name)
            if ok:
                self.toast(f"已删除：{name}", "ok")
            else:
                self.toast(f"删除失败：{name}", "error")
            editor.delete("1.0", "end")
            self._selected_context_file = ""
            self._refresh_context_files_dialog()
        except Exception as e:
            self.toast(f"删除失败：{e}", "error")

    # ── 会话对比 ──
    def _compare_selected_sessions(self):
        """对比勾选的 2 个会话（消息数 / Token / 时长 / 模型分布 / 首末消息）。"""
        table = getattr(self, "session_table", None)
        if not table:
            self.toast("请先切换到聊天上下文", "warn")
            return
        try:
            selected = table.get_selected_rows() if hasattr(table, "get_selected_rows") else []
        except Exception:
            selected = []
        if len(selected) != 2:
            self.toast("请勾选恰好 2 个会话进行对比", "warn")
            return
        s1 = (selected[0].get("payload") or {})
        s2 = (selected[1].get("payload") or {})
        try:
            from dialogs import compare_sessions_dialog
            compare_sessions_dialog(self, s1, s2)
        except Exception as e:
            alert_dialog(self, "对比失败", str(e), "error")

    def _set_session_meta(self, s: dict):
        s = s or {}
        self._selected_session_payload = s

        def _clip(text: str, n: int = 120) -> str:
            text = (text or "").replace("\n", " ").strip() or "—"
            return text if len(text) <= n else text[: n - 1] + "…"

        time_text = s.get("timestamp_h") or s.get("modified_h") or "—"
        model_text = s.get("model") or "—"
        provider = s.get("provider") or ""
        if provider and provider not in ("—", ""):
            model_text = f"{provider} / {model_text}"
        msgs_text = (
            f"{s.get('user_messages') or 0} 用户 · "
            f"{s.get('assistant_messages') or 0} 助手 · "
            f"共 {s.get('messages') or 0} 条"
        )
        tokens = s.get("tokens") or 0
        size_h = s.get("size_h") or "—"
        tokens_text = f"≈{tokens} tokens · {size_h}" if tokens else size_h
        # Show alias if set
        path_key = s.get("path") or ""
        alias = ""
        try:
            aliases = self.settings.data.get("session_aliases", {}) or {}
            if isinstance(aliases, dict):
                alias = aliases.get(path_key, "") or ""
        except Exception:
            pass

        if hasattr(self, "meta_time"):
            self.meta_time.configure(text=time_text)
        if hasattr(self, "meta_model"):
            self.meta_model.configure(text=_clip(model_text, 48))
        if hasattr(self, "meta_msgs"):
            self.meta_msgs.configure(text=msgs_text)
        if hasattr(self, "meta_tokens"):
            self.meta_tokens.configure(text=tokens_text)
        if hasattr(self, "session_id_lbl"):
            self.session_id_lbl.configure(text=f"会话 ID：{s.get('id') or '—'}")
        if hasattr(self, "session_cwd_lbl"):
            if alias:
                self.session_cwd_lbl.configure(text=f"别名：{alias}  |  工作区：{path_key or '—'}")
            else:
                self.session_cwd_lbl.configure(text=f"工作区：{path_key or '—'}")
        if hasattr(self, "session_path_lbl"):
            self.session_path_lbl.configure(text=f"路径：{path_key or '—'}")

    def _has_selected_session(self) -> bool:
        path = getattr(self, "_selected_session_path", "") or ""
        if path and os.path.isfile(path):
            return True
        payload = getattr(self, "_selected_session_payload", None) or {}
        if isinstance(payload, dict):
            p = payload.get("path") or ""
            if p and os.path.isfile(p):
                # Keep path field in sync when only payload remains
                if not path:
                    self._selected_session_path = p
                return True
        return False

    def _clear_session_selection(self) -> None:
        """Clear selected session state (path + payload + detail)."""
        self._selected_session_path = ""
        self._selected_session_payload = None
        if getattr(self, "_context_detail_expanded", False):
            self._context_detail_expanded = False

    def _update_context_expand_btn(self):
        has_sel = self._has_selected_session()
        expanded = bool(getattr(self, "_context_detail_expanded", False))

        btn = getattr(self, "context_expand_btn", None)
        if btn is not None:
            try:
                if expanded:
                    btn.configure(text="收起详情", state="normal")
                elif has_sel:
                    btn.configure(text="展开详情", state="normal")
                else:
                    btn.configure(text="展开详情", state="disabled")
            except Exception:
                pass

        resume = getattr(self, "context_resume_btn", None)
        if resume is not None:
            try:
                resume.configure(
                    text="对话",
                    state="normal" if has_sel else "disabled",
                )
            except Exception:
                pass

    def _apply_context_detail_layout(self):
        """Show detail as a full overlay covering the list; hide when collapsed."""
        expanded = bool(getattr(self, "_context_detail_expanded", False))
        shell = getattr(self, "_context_right_shell", None)
        left = getattr(self, "_context_left", None)
        root = getattr(self, "_context_root", None)
        if shell is None or left is None or root is None:
            return

        try:
            try:
                shell.pack_forget()
            except Exception:
                pass
            try:
                left.pack_forget()
            except Exception:
                pass
            # Also clear place() if used
            try:
                shell.place_forget()
            except Exception:
                pass

            if expanded and self._has_selected_session():
                # Keep list packed underneath, detail covers it completely
                left.pack(side="left", fill="both", expand=True)
                shell.configure(width=1)
                shell.place(in_=root, relx=0, rely=0, relwidth=1, relheight=1)
                try:
                    shell.lift()
                except Exception:
                    pass
                self._context_right_w = max(root.winfo_width(), 800)
                payload = getattr(self, "_selected_session_payload", None) or {}
                if payload:
                    self._set_session_meta(payload)
                    self._render_session_preview(payload)
            else:
                self._context_detail_expanded = False
                left.pack(side="left", fill="both", expand=True)
        except Exception:
            pass

        self._update_context_expand_btn()

        sync = getattr(self, "_sync_context_wrap", None)
        if callable(sync):
            try:
                self.after(20, sync)
            except Exception:
                pass

        if hasattr(self, "session_table") and not expanded:
            try:
                self.after(30, self.session_table._sync_column_widths)
            except Exception:
                pass

    def _toggle_context_detail(self):
        if not self._has_selected_session():
            self._context_detail_expanded = False
            self._update_context_expand_btn()
            self.toast("请先选择一个会话", "warn")
            return
        self._context_detail_expanded = not bool(getattr(self, "_context_detail_expanded", False))
        self._apply_context_detail_layout()

    def _open_context_reader(self):
        """Open detail pane for current selection (compat)."""
        if not self._has_selected_session():
            sel = self.session_table.get_selected() if hasattr(self, "session_table") else None
            if sel:
                self._on_session_select(sel)
        if not self._has_selected_session():
            self.toast("请先选择一个会话", "warn")
            return
        self._context_detail_expanded = True
        self._apply_context_detail_layout()

    def _set_context_compaction_open(self, open_: bool):
        self._context_cmp_open = bool(open_)
        content = getattr(self, "_context_cmp_content", None)
        btn = getattr(self, "cmp_toggle_btn", None)
        if content is not None:
            try:
                if self._context_cmp_open:
                    if not content.winfo_ismapped():
                        content.pack(fill="x", pady=(8, 0))
                else:
                    content.pack_forget()
            except Exception:
                pass
        if btn is not None:
            try:
                btn.configure(text="收起设置" if self._context_cmp_open else "展开设置")
            except Exception:
                pass

    def _toggle_context_compaction(self):
        self._set_context_compaction_open(not bool(getattr(self, "_context_cmp_open", True)))

    def _render_session_preview(self, s: dict):
        s = s or {}
        import threading
        path = s.get("path") or ""

        def _load():
            sess = self.sessions
            try:
                msgs = sess.load_messages(path, limit=300)
            except TypeError:
                try:
                    msgs = sess.load_messages(path)
                    msgs = self.sessions.load_messages(path)
                except Exception:
                    msgs = []
            except Exception:
                msgs = []
            try:
                post_ui(lambda m=msgs: _render(m))
            except Exception:
                pass

        def _render(msgs):
            lines = []
            for i, m in enumerate(msgs, 1):
                role = m.get("role") or ""
                if role == "user":
                    tag = "你"
                elif role == "assistant":
                    tag = "助手"
                else:
                    tag = "工具"
                text = (m.get("text") or "").strip()
                if not text:
                    continue
                model = (m.get("model") or "").strip()
                head = f"#{i} {tag}"
                if model and role == "assistant":
                    head += f" · {model}"
                lines.append(f"{head}\n{text}\n")

            body = "\n".join(lines) if lines else "（此会话暂无可预览消息）"
            if hasattr(self, "session_preview"):
                try:
                    self.session_preview.configure(state="normal")
                    self.session_preview.delete("1.0", "end")
                    self.session_preview.insert("1.0", body)
                    self.session_preview.configure(state="disabled")
                except Exception:
                    pass

        threading.Thread(target=_load, daemon=True).start()

    def _on_session_select(self, row: dict):
        s = row.get("payload") or {}
        self._selected_session_path = s.get("path") or ""
        self._selected_session_payload = s
        # Selecting only enables the header button; does not auto-open detail
        self._update_context_expand_btn()
        # If detail already open, refresh content
        if getattr(self, "_context_detail_expanded", False):
            self._set_session_meta(s)
            self._render_session_preview(s)

    def _manager_prefs_path(self) -> str:
        return os.path.join(self.paths.agent_dir, "pi-api-manager.json")

    def _load_manager_prefs(self) -> dict:
        path = self._manager_prefs_path()
        try:
            if os.path.isfile(path):
                import json
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
        return {}

    def _save_manager_prefs(self, data: dict) -> None:
        path = self._manager_prefs_path()
        try:
            import json
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _build_sidebar_launch_panel(self) -> None:
        """Compact launch card: terminal + working directory + one-click start.

        The previous version stacked a wall of wrapped hint text inside a 248 px
        sidebar, which produced an unreadable column of single characters. Only
        the essentials stay visible; the install/repair output moves behind a
        collapsible “高级” toggle.
        """
        host = getattr(self, "_sidebar_launch_host", None)
        if host is None:
            return
        try:
            if not host.winfo_exists():
                return
        except Exception:
            return
        for child in host.winfo_children():
            try:
                child.destroy()
            except Exception:
                pass

        card = ctk.CTkFrame(
            host, fg_color=C["bg_subtle"], corner_radius=RADIUS["md"],
            border_width=1, border_color=C["line"],
        )
        card.pack(fill="x")

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=12, pady=12)

        # ── header row ──
        head = ctk.CTkFrame(inner, fg_color="transparent")
        head.pack(fill="x")

        tk.Label(
            head, text=glyph("bolt"), font=icon_font(12), fg=C["accent"],
            bg=C["bg_subtle"], highlightthickness=0, bd=0,
        ).pack(side="left", padx=(0, 6))
        tk.Label(
            head, text="快速启动 pi", font=font(11, bold=True),
            fg=C["text2"], bg=C["bg_subtle"], highlightthickness=0, bd=0,
        ).pack(side="left")

        advanced_btn = SoftButton(
            head, "高级", None, kind="ghost", compact=True, height=24, width=54,
        )
        advanced_btn.pack(side="right")

        # ── terminal ──
        self.sidebar_terminal = SoftSelect(
            inner,
            options=self._get_terminal_options(),
            value=self._get_preferred_terminal(),
            on_change=self._on_terminal_pref_change,
            width=200,
            height=30,
            font=ctk.CTkFont(size=11),
        )
        self.sidebar_terminal.pack(fill="x", pady=(10, 6))

        # ── working directory ──
        cwd_row = ctk.CTkFrame(
            inner, fg_color=C["card"], corner_radius=RADIUS["sm"], height=32,
            border_width=1, border_color=C["line"],
        )
        cwd_row.pack(fill="x")
        cwd_row.pack_propagate(False)

        tk.Label(
            cwd_row, text=glyph("folder"), font=icon_font(11), fg=C["muted"],
            bg=C["card"], highlightthickness=0, bd=0,
        ).pack(side="left", padx=(8, 5))
        self.sidebar_cwd_lbl = tk.Label(
            cwd_row, text="~", font=font(10), fg=C["text2"], bg=C["card"],
            anchor="w", justify="left", highlightthickness=0, bd=0,
        )
        self.sidebar_cwd_lbl.pack(side="left", fill="x", expand=True)
        arrow = tk.Label(
            cwd_row, text=glyph("chevron_right"), font=icon_font(9), fg=C["faint"],
            bg=C["card"], highlightthickness=0, bd=0, cursor="hand2",
        )
        arrow.pack(side="right", padx=(4, 8))
        for widget in (cwd_row, self.sidebar_cwd_lbl, arrow):
            widget.bind("<Button-1>", lambda _e: self._pick_launch_cwd())

        SoftButton(
            inner, "启动 pi", self._launch_pi_in_directory, kind="primary",
            icon="play", height=34,
        ).pack(fill="x", pady=(8, 0))

        # ── advanced (collapsed by default) ──
        adv = ctk.CTkFrame(inner, fg_color="transparent")

        try:
            from platform_util import is_windows, windows_terminal_installed

            if is_windows() and windows_terminal_installed():
                tip = "已检测到 Windows Terminal，体验最佳。"
            elif is_windows():
                tip = "未检测到 Windows Terminal，可点下方一键安装。"
            else:
                tip = "将使用系统终端打开 pi。"
        except Exception:
            tip = "选择目录后点击「启动 pi」。"

        self.sidebar_launch_tip = tk.Label(
            adv, text=tip, font=font(10), fg=C["faint"], bg=C["bg_subtle"],
            anchor="w", justify="left", wraplength=190,
            highlightthickness=0, bd=0,
        )

        try:
            from platform_util import is_windows

            if is_windows():
                self.sidebar_launch_tip.pack(fill="x", pady=(0, 6))
                SoftButton(
                    adv, "安装 / 配置 Windows Terminal",
                    self._install_configure_windows_terminal,
                    kind="outline", compact=True, icon="download",
                ).pack(fill="x", pady=(0, 6))
                self.sidebar_wt_log = ctk.CTkTextbox(
                    adv,
                    height=84,
                    font=ctk.CTkFont(family="Consolas", size=9),
                    fg_color=C["card"],
                    text_color=C["muted"],
                    border_width=0,
                    corner_radius=RADIUS["sm"],
                    wrap="word",
                )
                self.sidebar_wt_log.pack(fill="x")
                try:
                    self.sidebar_wt_log.insert(
                        "1.0", "安装 / 配置日志会显示在这里。\n不会自动打开微软商店。\n"
                    )
                    self.sidebar_wt_log.configure(state="disabled")
                except Exception:
                    pass
        except Exception:
            pass

        state = {"open": False}

        def toggle_advanced():
            state["open"] = not state["open"]
            if state["open"]:
                adv.pack(fill="x", pady=(10, 0))
                try:
                    advanced_btn.configure(text="收起")
                except Exception:
                    pass
            else:
                adv.pack_forget()
                try:
                    advanced_btn.configure(text="高级")
                except Exception:
                    pass

        advanced_btn._user_command = toggle_advanced

        self._update_launch_cwd_label()

    def _refresh_sidebar_terminal_ui(self, select_terminal: str = "") -> None:
        """Reload terminal dropdown + tip after WT install."""
        try:
            from platform_util import clear_windows_terminal_cache, is_windows, windows_terminal_installed

            clear_windows_terminal_cache()
            opts = self._get_terminal_options()
            preferred = select_terminal or self._get_preferred_terminal()
            avail = {v for v, _ in opts}
            if preferred not in avail and opts:
                preferred = opts[0][0]
            if hasattr(self, "sidebar_terminal") and self.sidebar_terminal is not None:
                try:
                    self.sidebar_terminal.set_options(opts, preferred)
                except Exception:
                    pass
            if hasattr(self, "session_terminal") and self.session_terminal is not None:
                try:
                    self.session_terminal.set_options(opts, preferred)
                except Exception:
                    pass
            if hasattr(self, "sidebar_launch_tip") and self.sidebar_launch_tip is not None and is_windows():
                if windows_terminal_installed():
                    tip = (
                        "已检测到 Windows Terminal（体验最好）。\n"
                        "选中后点「启动 pi」即可。\n"
                        "若启动失败，再到「应用执行别名」开启 wt.exe。"
                    )
                else:
                    tip = (
                        "未检测到 Windows Terminal。\n"
                        "推荐安装后使用，体验最好：\n"
                        "可点下方「安装/配置」一键处理。"
                    )
                self.sidebar_launch_tip.configure(text=tip)
        except Exception:
            pass

    def _set_terminal_pref_silent(self, term_id: str) -> None:
        """Save preferred terminal without toast (used after install)."""
        if not term_id:
            return
        prefs = self._load_manager_prefs()
        prefs["terminal"] = term_id
        self._save_manager_prefs(prefs)
        for attr in ("sidebar_terminal", "session_terminal"):
            widget = getattr(self, attr, None)
            if widget is None:
                continue
            try:
                if widget.get() != term_id:
                    widget.set(term_id)
            except Exception:
                pass

    def _wt_log_clear(self) -> None:
        box = getattr(self, "sidebar_wt_log", None)
        if box is None:
            return
        try:
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.configure(state="disabled")
        except Exception:
            pass

    def _wt_log_append(self, line: str) -> None:
        """Append one log line on the UI thread."""
        box = getattr(self, "sidebar_wt_log", None)
        if box is None:
            return
        text = (line or "").rstrip()
        if not text:
            return
        try:
            import time as _t

            stamp = _t.strftime("%H:%M:%S")
            box.configure(state="normal")
            box.insert("end", f"[{stamp}] {text}\n")
            box.see("end")
            box.configure(state="disabled")
        except Exception:
            pass

    def _install_configure_windows_terminal(self) -> None:
        """One-click install/configure Windows Terminal; progress in sidebar log."""
        import threading
        import time

        started_at = getattr(self, "_wt_install_started_at", 0) or 0
        if getattr(self, "_wt_install_busy", False):
            if time.time() - float(started_at) < 360:
                self._wt_log_append("仍在进行中，请稍候…")
                return
            self._wt_install_busy = False
        self._wt_install_busy = True
        self._wt_install_started_at = time.time()
        self._wt_log_clear()
        self._wt_log_append("开始：检测 / 修复 Windows Terminal")
        self._wt_log_append("默认不打开微软商店；过程日志见本区域")

        def worker():
            result: dict = {"ok": False, "message": "未知错误", "installed": False}
            lines: list = []

            def progress(msg: str) -> None:
                lines.append(str(msg))
                try:
                    post_ui(lambda m=str(msg): self._wt_log_append(m))
                except Exception:
                    pass

            try:
                from platform_util import install_or_configure_windows_terminal

                result = (
                    install_or_configure_windows_terminal(
                        open_store=False,
                        progress_cb=progress,
                    )
                    or result
                )
            except Exception as e:
                result = {
                    "ok": False,
                    "message": f"安装失败：{e}",
                    "installed": False,
                }
                progress(f"异常: {e}")

            def done():
                try:
                    self._wt_install_busy = False
                    installed = bool(result.get("installed"))
                    ok = bool(result.get("ok"))
                    msg = str(result.get("message") or "完成")
                    for part in msg.splitlines():
                        if part.strip():
                            self._wt_log_append(part.strip())
                    detail = str(result.get("detail") or "").strip()
                    if detail and not ok:
                        self._wt_log_append("—— 详细输出（末尾）——")
                        for line in detail.splitlines()[-30:]:
                            if line.strip():
                                self._wt_log_append(line.strip()[:240])
                    if installed and ok:
                        self._set_terminal_pref_silent("windows_terminal")
                        self._refresh_sidebar_terminal_ui(select_terminal="windows_terminal")
                        self._wt_log_append("完成：可用，请点「启动 pi」")
                    else:
                        try:
                            self._set_terminal_pref_silent("cmd")
                        except Exception:
                            pass
                        self._refresh_sidebar_terminal_ui(select_terminal="cmd")
                        self._wt_log_append("完成：仍不可用，已切换到命令提示符")
                except Exception as e:
                    self._wt_install_busy = False
                    self._wt_log_append(f"界面刷新失败: {e}")

            try:
                post_ui(done)
            except Exception:
                self._wt_install_busy = False

        threading.Thread(target=worker, daemon=True).start()

    def _get_terminal_options(self):
        from platform_util import list_terminals
        items = list_terminals()
        # SoftSelect expects (value, label)
        return [(x["id"], x["label"]) for x in items] or [("auto", "默认终端")]

    def _get_preferred_terminal(self) -> str:
        from platform_util import default_terminal_id, list_terminals
        prefs = self._load_manager_prefs()
        term = str(prefs.get("terminal") or "")
        avail = {x["id"] for x in list_terminals()}
        if term and term in avail:
            return term
        return default_terminal_id()

    def _on_terminal_pref_change(self, term_id: str):
        prefs = self._load_manager_prefs()
        prefs["terminal"] = term_id
        self._save_manager_prefs(prefs)
        # Keep sidebar + context page selectors in sync
        for attr in ("sidebar_terminal", "session_terminal"):
            widget = getattr(self, attr, None)
            if widget is None:
                continue
            try:
                if widget.get() != term_id:
                    widget.set(term_id)
            except Exception:
                pass
        try:
            labels = dict(self._get_terminal_options())
            self.toast(f"终端已切换为：{labels.get(term_id, term_id)}", "ok")
        except Exception:
            pass

    def _get_launch_cwd(self) -> str:
        prefs = self._load_manager_prefs()
        cwd = str(prefs.get("launch_cwd") or "").strip()
        if cwd and os.path.isdir(cwd):
            return os.path.abspath(cwd)
        return os.path.abspath(os.path.expanduser("~"))

    def _set_launch_cwd(self, path: str) -> None:
        path = os.path.abspath(os.path.expanduser((path or "").strip()))
        if not path or not os.path.isdir(path):
            self.toast("目录无效", "warn")
            return
        prefs = self._load_manager_prefs()
        prefs["launch_cwd"] = path
        self._save_manager_prefs(prefs)
        self._update_launch_cwd_label(path)

    def _update_launch_cwd_label(self, path: Optional[str] = None) -> None:
        lbl = getattr(self, "sidebar_cwd_lbl", None)
        if lbl is None:
            return
        path = path if path is not None else self._get_launch_cwd()
        display = path
        home = os.path.expanduser("~")
        try:
            if path == home or path == os.path.abspath(home):
                display = "~"
            elif path.startswith(os.path.abspath(home) + os.sep):
                display = "~" + path[len(os.path.abspath(home)) :]
        except Exception:
            pass
        # Keep sidebar narrow
        if len(display) > 28:
            display = "…" + display[-26:]
        try:
            lbl.configure(text=display)
            # Full path on hover when supported
            try:
                lbl.configure(cursor="hand2")
            except Exception:
                pass
            self._launch_cwd_full = path
        except Exception:
            pass

    def _pick_launch_cwd(self) -> None:
        from tkinter import filedialog

        initial = self._get_launch_cwd()
        path = filedialog.askdirectory(
            parent=self,
            title="选择 pi 工作目录",
            initialdir=initial if os.path.isdir(initial) else os.path.expanduser("~"),
        )
        if path:
            self._set_launch_cwd(path)

    def _resolve_launch_terminal(self) -> str:
        terminal = self._get_preferred_terminal()
        for attr in ("sidebar_terminal", "session_terminal"):
            widget = getattr(self, attr, None)
            if widget is None:
                continue
            try:
                val = widget.get()
                if val:
                    return val
            except Exception:
                pass
        return terminal

    def _launch_pi_in_directory(self) -> None:
        """Open a new terminal in the chosen directory and start pi (non-blocking)."""
        import threading
        import time

        cwd = self._get_launch_cwd()
        if not os.path.isdir(cwd):
            self.toast("请先选择有效的工作目录", "warn")
            return
        requested = self._resolve_launch_terminal()

        started_at = getattr(self, "_launch_pi_started_at", 0) or 0
        if getattr(self, "_launch_pi_busy", False):
            if time.time() - float(started_at) < 120:
                self.toast("正在启动，请稍候…", "info")
                return
            self._launch_pi_busy = False
        self._launch_pi_busy = True
        self._launch_pi_started_at = time.time()
        labels0 = {}
        try:
            labels0 = dict(self._get_terminal_options())
        except Exception:
            pass
        self.toast(
            f"正在用 {labels0.get(requested, requested)} 启动 pi…",
            "info",
        )

        def worker():
            err: Optional[str] = None
            cmd = ""
            used = requested
            try:
                cmd = self.sessions.start_in_pi(cwd=cwd, terminal=requested)
                marker = "# terminal="
                if marker in cmd:
                    used = cmd.split(marker, 1)[1].split()[0].strip() or requested
            except FileNotFoundError as e:
                err = str(e) or "工作目录或 pi 不存在"
            except Exception as e:
                err = f"启动 pi 失败：{e}"

            def done():
                try:
                    self._launch_pi_busy = False
                    if err:
                        self.toast(err, "error")
                        return
                    labels = dict(self._get_terminal_options())
                    short = cwd
                    home = os.path.expanduser("~")
                    try:
                        abs_home = os.path.abspath(home)
                        ap = os.path.abspath(cwd)
                        if ap.startswith(abs_home + os.sep):
                            short = "~" + ap[len(abs_home):]
                        elif ap == abs_home:
                            short = "~"
                    except Exception:
                        pass
                    used_label = labels.get(used, used)
                    if used != requested and requested == "windows_terminal":
                        import tempfile as _tf
                        logp = os.path.join(_tf.gettempdir(), "pi_wt_launch.log")
                        self.toast(
                            f"Windows Terminal 无法启动（常见原因：应用许可证损坏）\n"
                            f"已改用 {used_label} 启动 pi\n"
                            f"{short}\n"
                            "请点「安装/配置」强制修复，或在管理员 PowerShell：\n"
                            "winget install --id Microsoft.WindowsTerminal -e --source winget --force\n"
                            f"日志: {logp}",
                            "warn",
                        )
                    else:
                        self.toast(f"已用 {used_label} 启动 pi\n{short}", "ok")
                    self._last_launch_cmd = cmd
                except Exception as e:
                    self._launch_pi_busy = False
                    try:
                        self.toast(f"启动结束，但提示失败：{e}", "warn")
                    except Exception:
                        pass

            try:
                post_ui(done)
            except Exception:
                self._launch_pi_busy = False

        threading.Thread(target=worker, daemon=True).start()

    def _resume_selected_session(self):
        """Launch pi agent in a new terminal, resuming the selected session."""
        if not self._has_selected_session():
            self.toast("请先选择一个会话", "warn")
            self._update_context_expand_btn()
            return

        s = getattr(self, "_selected_session_payload", None) or {}
        path = s.get("path") or getattr(self, "_selected_session_path", "") or ""
        if not path and hasattr(self, "session_table"):
            sel = self.session_table.get_selected()
            if sel:
                s = sel.get("payload") or {}
                path = s.get("path") or ""
                self._selected_session_payload = s
                self._selected_session_path = path

        if not path:
            self.toast("请先选择一个会话", "warn")
            return

        cwd = s.get("cwd") or ""
        if not cwd or not os.path.isdir(cwd):
            # fallback: short path may not be absolute; try cwd_short only if absolute
            alt = s.get("cwd_short") or ""
            if alt and os.path.isdir(alt):
                cwd = alt
            else:
                cwd = os.path.expanduser("~")

        terminal = self._resolve_launch_terminal()
        import threading

        def _work():
            try:
                cmd = self.sessions.resume_in_pi(path, cwd=cwd, terminal=terminal)
                err = None
            except FileNotFoundError:
                cmd = ""
                err = "missing"
            except Exception as e:
                cmd = ""
                err = str(e)
            try:
                post_ui(lambda c=cmd, e=err: _done(c, e))
            except Exception:
                pass

        def _done(cmd, err):
            if err == "missing":
                self._clear_session_selection()
                self._update_context_expand_btn()
                self.toast("会话文件不存在，可能已被删除", "error")
                return
            if err:
                self.toast(f"启动 pi 失败：{err}", "error")
                return
            labels = dict(self._get_terminal_options())
            used = terminal
            marker = "# terminal="
            if marker in (cmd or ""):
                used = cmd.split(marker, 1)[1].split()[0].strip() or terminal
            self.toast(f"已用 {labels.get(used, used)} 启动 pi 并进入该对话", "ok")
            self._last_resume_cmd = cmd

        threading.Thread(target=_work, daemon=True).start()

    def _delete_selected_session(self):
        path = getattr(self, "_selected_session_path", "") or ""
        if not path and hasattr(self, "session_table"):
            sel = self.session_table.get_selected()
            if sel:
                path = (sel.get("payload") or {}).get("path") or ""
        if not path:
            self.toast("请先选择一个会话", "warn")
            return

        name = os.path.basename(path)
        if not confirm_dialog(self, "确认删除会话", f"删除后无法在 pi 中继续该对话。\n\n{name}"):
            return

        if self.sessions.delete_session(path):
            self._clear_session_selection()
            self.toast("会话已删除", "ok")
            self.show_tab("context", force=True)
        else:
            alert_dialog(self, "删除失败", "无法删除该会话文件", "error")

    def _session_context_menu(self, row: dict, x: int, y: int):
        s = row.get("payload") or {}
        path = s.get("path") or ""
        if not path:
            return
        self._selected_session_path = path
        self._selected_session_payload = s
        self._update_context_expand_btn()

        self._popup_option_menu(
            ["进入对话", "设置别名", "预览会话", "导出会话", "在资源管理器中显示", "复制会话 ID", "删除会话"],
            lambda choice: self._handle_session_context(choice, path, s),
            x,
            y,
        )

    def _handle_session_context(self, choice: str, path: str, s: dict):
        if choice == "进入对话":
            self._selected_session_path = path
            self._selected_session_payload = s
            self._resume_selected_session()
        elif choice == "设置别名":
            self._set_session_alias(path)
        elif choice == "预览会话":
            self._on_session_select({"payload": s})
            self._context_detail_expanded = True
            self._apply_context_detail_layout()
        elif choice == "在资源管理器中显示":
            try:
                self.sessions.open_path(path)
            except Exception as e:
                alert_dialog(self, "打开失败", str(e), "error")
        elif choice == "复制会话 ID":
            try:
                self.clipboard_clear()
                self.clipboard_append(s.get("id") or path)
                self.toast("已复制会话 ID", "ok")
            except Exception:
                pass
        elif choice == "导出会话":
            self._export_single_session(path)
        elif choice == "删除会话":
            self._delete_selected_session()

    def _set_session_alias(self, path: str):
        """Open a dialog to set an alias for a session."""
        try:
            # Load current alias
            aliases = self.settings.data.get("session_aliases", {}) or {}
            current = aliases.get(path, "") if isinstance(aliases, dict) else ""

            dlg = AliasDialog(self, path, current)
            self.wait_window(dlg._top)
            new_alias = dlg.result
            if dlg.result is None:
                return  # cancelled

            new_alias = (new_alias or "").strip()
            aliases = self.settings.data.get("session_aliases", {}) or {}
            if not isinstance(aliases, dict):
                aliases = {}
            if new_alias:
                aliases[path] = new_alias
            else:
                aliases.pop(path, None)
            self.settings.data["session_aliases"] = aliases
            self.settings.save()

            self._reload_sessions()
            self.toast("别名已更新" if new_alias else "别名已清除", "ok")
        except Exception as e:
            self.toast(f"设置别名失败: {e}", "error")

    def _open_sessions_dir(self):
        try:
            self.sessions.open_sessions_dir()
            self.toast("已打开会话目录", "ok")
        except Exception as e:
            alert_dialog(self, "打开失败", str(e), "error")

    def _device_context_menu(self, row: dict, x: int = 0, y: int = 0):
        """Right-click on device info table row."""
        payload = row.get("payload") or {}
        action = payload.get("action")
        path = payload.get("path")
        label = payload.get("label", "")

        if not action or not path:
            return

        import tkinter as tk
        menu = tk.Menu(self, tearoff=0)
        menu.configure(bg=C["bg_elev"], fg=C["text"], activebackground=C["accent"], activeforeground="#ffffff")

        if os.path.isfile(path):
            menu.add_command(
                label=f"打开文件 — {label}",
                command=lambda p=path: self._open_file_or_dir(p),
            )
            menu.add_command(
                label=f"打开所在文件夹",
                command=lambda p=path: self._open_file_or_dir(os.path.dirname(p)),
            )
        elif os.path.isdir(path):
            menu.add_command(
                label=f"打开文件夹 — {label}",
                command=lambda p=path: self._open_file_or_dir(p),
            )

        menu.add_separator()
        menu.add_command(
            label="复制路径",
            command=lambda p=path: self._copy_to_clipboard(p),
        )

        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _open_file_or_dir(self, path: str):
        """Open a file or directory in the system file manager."""
        try:
            from platform_util import open_path
            open_path(path)
            self.toast("已打开", "ok")
        except Exception as e:
            alert_dialog(self, "打开失败", str(e), "error")

    def _copy_to_clipboard(self, text: str):
        """Copy text to clipboard."""
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.toast("已复制到剪贴板", "ok")
        except Exception:
            alert_dialog(self, "复制失败", "无法访问剪贴板", "error")

    def _save_context_settings(self):
        try:
            reserve = int((self.cmp_reserve.get() or "16384").strip())
            keep = int((self.cmp_keep.get() or "20000").strip())
        except ValueError:
            self.toast("token 数量请填写整数", "warn")
            return

        try:
            self.ctx.set_compaction(
                enabled=bool(self.cmp_enabled.get()),
                reserve_tokens=reserve,
                keep_recent_tokens=keep,
            )
            if hasattr(self, "think_level"):
                self.ctx.set_thinking_level(self.think_level.get() or "medium")
            self.toast("压缩设置已保存", "ok")
        except Exception as e:
            alert_dialog(self, "保存失败", str(e), "error")

    def _open_agent_dir(self):
        try:
            self.ctx.open_in_explorer(self.paths.agent_dir)
            self.toast("已打开配置目录", "ok")
        except Exception as e:
            alert_dialog(self, "打开失败", str(e), "error")

    # ── Packages ──
    def _reload_packages(self):
        """Refresh package data into the existing table."""
        if not hasattr(self, "pkg_table") or not self.pkg_table.winfo_exists():
            return
        rows = []
        for p in self.settings.list_packages():
            rows.append({
                "values": [p["name"], p["kind"], "已安装" if p["installed"] else "仅配置"],
                "payload": p,
            })
        self.pkg_table.set_rows(rows)

    def _add_package(self):
        val = self.pkg_entry.get()
        if not val:
            self.toast("请输入包名", "warn")
            return
        try:
            self.settings.add_package(val)
            self.toast("已添加依赖", "ok")
            self.show_tab("packages", force=True)
        except Exception as e:
            alert_dialog(self, "添加失败", str(e), "error")

    def _remove_package(self):
        sel = self.pkg_table.get_selected()
        if not sel:
            self.toast("请先选择一个依赖", "warn")
            return
        name = (sel.get("payload") or {}).get("name") or sel["values"][0]
        if not confirm_dialog(self, "确认删除", f"确定删除依赖包？\n\n{name}"):
            return
        if self.settings.remove_package(name):
            self.toast("已删除", "ok")
            self.show_tab("packages", force=True)
        else:
            alert_dialog(self, "删除失败", "未找到该项", "error")

    def _install_package(self):
        """Run npm install for the selected package."""
        sel = self.pkg_table.get_selected()
        if not sel:
            self.toast("请先选择一个依赖", "warn")
            return
        raw = (sel.get("payload") or {}).get("raw") or sel["values"][0]
        name = (sel.get("payload") or {}).get("name") or raw
        self.toast(f"正在安装 {name} …", "info")
        import threading

        def _work():
            try:
                self.settings.install_package(raw)
                ok = True
                msg = f"{name} 安装完成"
            except Exception as e:
                ok = False
                msg = str(e)
            try:
                post_ui(lambda o=ok, m=msg: _done(o, m))
            except Exception:
                pass

        def _done(ok, msg):
            if ok:
                self.toast(msg, "ok")
                try:
                    self.show_tab("packages", force=True)
                except Exception:
                    pass
            else:
                alert_dialog(self, "安装失败", msg, "error")

        threading.Thread(target=_work, daemon=True).start()

    # ── Batch session operations ──

    def _batch_delete_sessions(self):
        table = getattr(self, "session_table", None)
        if not table:
            self.toast("请先切换到聊天上下文", "warn")
            return
        selected = table.get_selected_rows() if hasattr(table, "get_selected_rows") else []
        if not selected:
            self.toast("请先勾选要删除的会话", "warn")
            return
        paths = []
        for row in selected:
            p = (row.get("payload") or {}).get("path") or ""
            if p:
                paths.append(p)
        if not paths:
            self.toast("未找到有效的会话路径", "warn")
            return
        if not confirm_dialog(self, "批量删除", f"确定删除 {len(paths)} 个会话？\n删除后无法恢复。"):
            return
        deleted = self.sessions.delete_sessions(paths)
        self._clear_session_selection()
        self.toast(f"已删除 {deleted} 个会话", "ok")
        self.show_tab("context", force=True)

    def _export_single_session(self, path: str):
        """Export a single session as portable .jsonl to the Desktop export folder."""
        try:
            out = self.sessions.export_session(path)
            self.toast(f"已导出会话\n{out}", "ok")
        except Exception as e:
            alert_dialog(self, "导出失败", str(e), "error")

    def _import_session(self):
        """Import a .jsonl/.json session file back into pi sessions."""
        from tkinter import filedialog
        src = filedialog.askopenfilename(
            title="选择要导入的会话文件",
            filetypes=[("pi 会话", "*.jsonl *.json"), ("所有文件", "*.*")],
        )
        if not src:
            return
        try:
            dest = self.sessions.import_session(src)
            self._reload_sessions()
            self.toast(f"已导入会话\n{os.path.basename(dest)}", "ok")
        except Exception as e:
            alert_dialog(self, "导入失败", str(e), "error")

    def _batch_export_sessions(self):
        table = getattr(self, "session_table", None)
        if not table:
            self.toast("请先切换到聊天上下文", "warn")
            return
        selected = table.get_selected_rows() if hasattr(table, "get_selected_rows") else []
        if not selected:
            self.toast("请先勾选要导出的会话", "warn")
            return
        import threading, datetime
        from platform_util import desktop_dir
        out_dir = os.path.join(desktop_dir(), "pi-sessions-export")
        self.toast("正在导出…", "info")

        def _work():
            sess = self.sessions
            try:
                os.makedirs(out_dir, exist_ok=True)
            except Exception:
                pass
            count = 0
            for row in selected:
                p = (row.get("payload") or {}).get("path") or ""
                if not p or not os.path.isfile(p):
                    continue
                try:
                    msgs = sess.load_messages(p, limit=500)
                    lines = [f"# pi Session Export", f"", f"**File:** `{os.path.basename(p)}`", f"**Exported:** {datetime.datetime.now().isoformat()}", f"", "---", ""]
                    for i, m in enumerate(msgs, 1):
                        role = m.get("role") or "?"
                        text = (m.get("text") or "").strip()
                        if not text:
                            continue
                        model = m.get("model") or ""
                        head = f"### #{i} {role}" + (f" ({model})" if model else "")
                        lines.append(head)
                        lines.append("")
                        lines.append(text)
                        lines.append("")
                    out_name = os.path.splitext(os.path.basename(p))[0] + ".md"
                    out_path = os.path.join(out_dir, out_name)
                    with open(out_path, "w", encoding="utf-8") as f:
                        f.write("\n".join(lines))
                    count += 1
                except Exception:
                    pass
            try:
                post_ui(lambda c=count: _done(c))
            except Exception:
                pass

        def _done(count):
            if count:
                self.toast(f"已导出 {count} 个会话到 {out_dir}", "ok")
            else:
                alert_dialog(self, "导出失败", "未能导出任何会话", "error")

        threading.Thread(target=_work, daemon=True).start()

    def _select_all_sessions(self):
        table = getattr(self, "session_table", None)
        if not table:
            return
        all_rows = getattr(self, "_all_session_rows", []) or []
        if not all_rows:
            return
        tree = getattr(table, "tree", None)
        if tree is None:
            return
        selected = set(tree.selection())
        if len(selected) == len(all_rows) and selected:
            tree.selection_remove(*tree.get_children())
        else:
            tree.selection_set(*tree.get_children())
        if hasattr(table, "selected_set"):
            table.selected_set = set(range(len(all_rows))) if not selected else set()
        if hasattr(table, "_paint_selected"):
            table._paint_selected()

    # ── Config backup / restore ──

    def _backup_config(self):
        import zipfile, datetime
        from platform_util import desktop_dir
        agent_dir = self.paths.agent_dir
        out_dir = desktop_dir()
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = os.path.join(out_dir, f"pi-config-backup-{ts}.zip")
        files = ["models.json", "settings.json", "auth.json"]
        try:
            with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for fn in files:
                    fp = os.path.join(agent_dir, fn)
                    if os.path.isfile(fp):
                        zf.write(fp, fn)
            self.toast(f"已备份到 {out_path}", "ok")
        except Exception as e:
            alert_dialog(self, "备份失败", str(e), "error")

    def _restore_config(self):
        import zipfile, shutil
        from tkinter import filedialog
        path = filedialog.askopenfilename(
            title="选择备份文件",
            filetypes=[("ZIP 文件", "*.zip"), ("所有文件", "*.*")],
        )
        if not path:
            return
        if not confirm_dialog(self, "恢复配置", f"将从 {os.path.basename(path)} 恢复配置，\n当前配置将被覆盖。确定继续？"):
            return
        agent_dir = self.paths.agent_dir
        try:
            with zipfile.ZipFile(path, "r") as zf:
                for fn in zf.namelist():
                    if fn in ("models.json", "settings.json", "auth.json"):
                        dst = os.path.join(agent_dir, fn)
                        if os.path.isfile(dst):
                            shutil.copy2(dst, dst + ".pre-restore.bak")
                        zf.extract(fn, agent_dir)
            self.api.reload()
            self.settings.reload()
            self.toast("配置已恢复", "ok")
            self.show_tab("home", force=True)
        except Exception as e:
            alert_dialog(self, "恢复失败", str(e), "error")

    # ── Provider import / export ──

    def _export_provider(self):
        name = self.selected_provider
        if not name:
            self.toast("请先选择一个提供商", "warn")
            return
        p = self.api.get_provider(name)
        if not p:
            self.toast("提供商不存在", "warn")
            return
        # Remove API key for sharing
        export = {
            "name": name,
            "api": p.get("api", "openai-completions"),
            "baseUrl": p.get("baseUrl", ""),
            "models": [{"id": m.get("id"), "name": m.get("name", "")} for m in (p.get("models") or [])],
            "compat": p.get("compat"),
        }
        import json as _json
        text = _json.dumps(export, ensure_ascii=False, indent=2)
        # Copy to clipboard
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.toast("提供商配置已复制到剪贴板(不含 API Key)", "ok")
        except Exception:
            alert_dialog(self, "导出失败", "无法复制到剪贴板", "error")

    def _import_provider(self):
        try:
            text = self.clipboard_get()
        except Exception:
            alert_dialog(self, "导入失败", "剪贴板为空", "error")
            return
        import json as _json
        try:
            data = _json.loads(text)
        except Exception:
            alert_dialog(self, "导入失败", "剪贴板内容不是有效 JSON", "error")
            return
        name = (data.get("name") or "").strip()
        if not name:
            alert_dialog(self, "导入失败", "缺少提供商名称", "error")
            return
        if name in self.api.providers:
            if not confirm_dialog(self, "名称冲突", f"提供商 {name} 已存在，是否覆盖？"):
                return
        try:
            self.api.upsert_provider(
                name=name,
                api_key="",
                base_url=data.get("baseUrl", ""),
                api=data.get("api", "openai-completions"),
                models=data.get("models"),
            )
            if data.get("compat"):
                prov = self.api.providers.get(name, {})
                if isinstance(prov, dict):
                    prov["compat"] = data["compat"]
                    self.api.data["providers"] = self.api.providers
                    self.api.save()
            self.toast(f"已导入提供商 {name}（请手动填写 API Key）", "ok")
            self._force_refresh_api()
        except Exception as e:
            alert_dialog(self, "导入失败", str(e), "error")

    # ── Model comparison ──

    def _compare_models(self):
        table = getattr(self, "provider_table", None)
        if not table:
            self.toast("请先切换到 API 管理", "warn")
            return
        selected = table.get_selected_rows() if hasattr(table, "get_selected_rows") else []
        if len(selected) < 2:
            self.toast("请勾选至少 2 个提供商进行对比", "warn")
            return
        lines = ["# 提供商对比\n"]
        for i, row in enumerate(selected[:6], 1):
            p = row.get("payload") or {}
            name = p.get("name") or row.get("values", ["?"])[0]
            lines.append(f"## {i}. {name}")
            lines.append(f"- API 类型: {p.get('api', '?')}")
            lines.append(f"- Base URL: {p.get('baseUrl', '?')}")
            lines.append(f"- 模型数: {p.get('modelCount', '?')}")
            lines.append(f"- API Key: {'已配置' if p.get('hasKey') else '未配置'}")
            lines.append("")
        msg = "\n".join(lines)
        alert_dialog(self, "提供商对比", msg, "ok")

    # ── Keyboard shortcuts ──

    def _setup_shortcuts(self):
        mod = "Command" if sys.platform == "darwin" else "Control"
        self.bind(f"<{mod}-n>", lambda e: self._open_provider_dialog("new", ""))
        self.bind(f"<{mod}-f>", self._focus_search)
        self.bind(f"<{mod}-b>", lambda e: self._backup_config())
        self.bind(f"<{mod}-r>", lambda e: self.show_tab(self.tab, force=True))
        for i, key in enumerate(
            ["home", "api", "context", "stats", "packages", "device", "subagent", "settings"],
            start=1,
        ):
            self.bind(f"<{mod}-Key-{i}>", lambda e, k=key: self.show_tab(k))
        self.bind("<Escape>", self._escape_pressed)
        # Refresh the visible page when the window regains focus after外部改动
        self.bind("<FocusIn>", self._on_window_focus, add="+")

    def _escape_pressed(self, _e=None):
        """Escape closes the active modal first; it never quits the app."""
        try:
            grab = self.grab_current()
        except Exception:
            grab = None
        if grab is not None:
            try:
                grab.event_generate("<Escape>")
                return "break"
            except Exception:
                pass
        return None

    def _on_window_focus(self, event=None):
        if event is not None and getattr(event, "widget", None) is not self:
            return
        # Only cheap refreshes here — never rebuild a page on focus.
        return None

    def _focus_search(self, event=None):
        for attr in ("session_search", "provider_search", "pkg_search"):
            widget = getattr(self, attr, None)
            if widget is None:
                continue
            try:
                if widget.winfo_exists():
                    widget.focus_set()
                    return "break"
            except Exception:
                continue
        return None


def main():
    app = PiManagerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
