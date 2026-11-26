#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tab page builders for pi Manager — CustomTkinter version"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import tkinter as tk
from typing import TYPE_CHECKING

import customtkinter as ctk

from api_manager import API_TYPES, get_device_info
from ui_theme import (
    C,
    Card,
    DataTable,
    SoftButton,
    SoftEntry,
    SoftSelect,
    confirm_dialog,
    font,
)

if TYPE_CHECKING:
    from main import PiManagerApp


def mask_key(key: str) -> str:
    key = key or ""
    if not key:
        return "未配置"
    if len(key) <= 8:
        return "••••••••"
    return f"{key[:4]}••••{key[-4:]}"


def header(parent, title: str, subtitle: str, actions=None):
    """Modern page header using native tk widgets for speed."""
    wrap = tk.Frame(parent, bg=C["bg"], highlightthickness=0, bd=0)
    wrap.pack(fill="x", pady=(0, 20))
    wrap.buttons = {}

    top = tk.Frame(wrap, bg=C["bg"], highlightthickness=0, bd=0)
    top.pack(fill="x")

    left = tk.Frame(top, bg=C["bg"], highlightthickness=0, bd=0)
    left.pack(side="left", fill="x")

    tk.Label(
        left,
        text=title,
        font=font(26, bold=True),
        fg=C["text"],
        bg=C["bg"],
        anchor="w",
        justify="left",
        highlightthickness=0,
        bd=0,
    ).pack(anchor="w")

    if subtitle:
        tk.Label(
            left,
            text=subtitle,
            font=font(13),
            fg=C["muted"],
            bg=C["bg"],
            anchor="w",
            justify="left",
            highlightthickness=0,
            bd=0,
        ).pack(anchor="w", pady=(6, 0))

    if actions:
        right = tk.Frame(top, bg=C["bg"], highlightthickness=0, bd=0)
        right.pack(side="right")

        row1 = tk.Frame(right, bg=C["bg"], highlightthickness=0, bd=0)
        row1.pack(anchor="e", pady=(6, 0))
        row2 = None
        if len(actions) > 4:
            row2 = tk.Frame(right, bg=C["bg"], highlightthickness=0, bd=0)
            row2.pack(anchor="e", pady=(2, 0))

        for i, item in enumerate(actions):
            if len(item) == 4:
                text, cmd, kind, name = item
            else:
                text, cmd, kind = item
                name = None
            target = row2 if row2 and i >= 4 else row1
            btn = SoftButton(target, text, cmd, kind=kind, compact=True)
            btn.pack(side="left", padx=(6, 0))
            if name:
                wrap.buttons[name] = btn

    return wrap


def group(parent, title: str) -> Card:
    """Section card with title header."""
    card = Card(parent, pad=18)
    head = ctk.CTkFrame(card.inner, fg_color="transparent")
    head.pack(fill="x", pady=(0, 16))

    ctk.CTkLabel(
        head,
        text=title,
        font=ctk.CTkFont(size=15, weight="bold"),
        text_color=C["text"],
    ).pack(side="left")

    return card


# ──────────────────────────────────────────────
#  API Page
# ──────────────────────────────────────────────
def build_api_page(app: "PiManagerApp", page: ctk.CTkFrame) -> None:
    defaults = app.settings.get_defaults()
    dp = defaults.get("defaultProvider") or ""
    dm = defaults.get("defaultModel") or ""
    default_note = f"默认：{dp or '—'}  /  {dm or '—'}"
    if dp:
        try:
            ids = [m.get("id") for m in app.api.list_models(dp)]
        except Exception:
            ids = []
        if dm and dm not in ids:
            default_note += f"  ⚠ 模型 “{dm}” 不在该提供商中"
        elif not dm:
            default_note += "  ⚠ 未设置默认模型"
    header(
        page,
        "API 管理",
        f"{default_note}  ·  双击或右键打开管理弹窗",
        actions=[
            ("新建", app.open_new_provider, "primary"),
            ("修改", app.open_edit_provider, "default"),
            ("导出", app._export_provider, "ghost"),
            ("导入", app._import_provider, "ghost"),
            ("对比", app._compare_models, "default"),
            ("刷新", lambda: app._force_refresh_api(), "ghost"),
        ]
    )

    card = Card(page, pad=0)
    card.pack(fill="both", expand=True)

    # Table header
    th = ctk.CTkFrame(card.body, fg_color="transparent")
    th.pack(fill="x", padx=20, pady=(20, 10))

    ctk.CTkLabel(
        th,
        text="提供商列表",
        font=ctk.CTkFont(size=15, weight="bold"),
        text_color=C["text"],
    ).pack(side="left")

    ctk.CTkLabel(
        th,
        text="双击打开 · 右键管理 / 删除",
        font=ctk.CTkFont(size=11),
        text_color=C["faint"],
    ).pack(side="right")

    # Provider table
    app.provider_table = DataTable(
        card.body,
        columns=["提供商", "API 类型", "模型数", "API Key", "Base URL", "默认"],
        col_weights=[3, 3, 1, 3, 4, 1],
        min_widths=[110, 120, 64, 120, 140, 56],
        on_select=app._on_provider_select,
        on_context_menu=app._provider_context_menu,
        multi_select=False,
        row_h=52,
    )
    app.provider_table.pack(fill="both", expand=True, padx=2, pady=(0, 2))

    # Build rows
    rows = []
    for p in app.api.list_providers():
        api_label = p.get("api") or "openai-completions"
        for v, lab in API_TYPES:
            if v == api_label:
                api_label = lab
                break
        is_def = "✓" if p["name"] == dp else ""
        rows.append(
            {
                "values": [
                    p["name"],
                    api_label,
                    str(p["modelCount"]),
                    mask_key(p["apiKey"]),
                    p["baseUrl"] or "—",
                    is_def,
                ],
                "payload": p,
            }
        )
    app.provider_table.set_rows(rows)

    # Select current provider
    if app.selected_provider:
        for i, row in enumerate(app.provider_table.rows):
            if (row.get("payload") or {}).get("name") == app.selected_provider:
                app.provider_table.select(i)
                break


# ──────────────────────────────────────────────
#  Context Page
# ──────────────────────────────────────────────
def build_context_page(app: "PiManagerApp", page: ctk.CTkFrame) -> None:
    hdr = header(
        page,
        "聊天上下文",
        "默认只显示会话列表 · 选中后可展开详情 / 一键进入该次 pi 对话",
        actions=[
            ("对话", app._resume_selected_session, "primary", "resume_session"),
            ("会话对比", app._compare_selected_sessions, "default"),
            ("展开详情", app._toggle_context_detail, "default", "expand_detail"),
            ("删除", app._delete_selected_session, "danger"),
            ("会话目录", app._open_sessions_dir, "ghost"),
            ("全选", app._select_all_sessions, "ghost"),
            ("导出MD", app._batch_export_sessions, "ghost"),
            ("导入", app._import_session, "ghost"),
            ("批量删除", app._batch_delete_sessions, "danger"),
        ],
    )
    app.context_expand_btn = hdr.buttons.get("expand_detail")
    app.context_resume_btn = hdr.buttons.get("resume_session")
    app._context_detail_expanded = False
    app._selected_session_path = ""
    app._selected_session_payload = {}

    root = ctk.CTkFrame(page, fg_color="transparent")
    root.pack(fill="both", expand=True)
    app._context_root = root

    DETAIL_W = 440
    app._context_right_collapsed_w = DETAIL_W
    app._context_right_w = DETAIL_W

    # Detail pane — hidden by default; when open it covers the list completely
    right_shell = tk.Frame(root, bg=C["bg"], highlightthickness=0, bd=0)
    app._context_right_shell = right_shell

    right = ctk.CTkFrame(right_shell, fg_color=C["bg"], corner_radius=0)
    right.pack(fill="both", expand=True)
    app._context_right = right
    right.grid_columnconfigure(0, weight=1)
    right.grid_rowconfigure(0, weight=1)

    # List (full width by default)
    left = Card(root, pad=0)
    left.pack(side="left", fill="both", expand=True)
    app._context_left = left

    th = ctk.CTkFrame(left.body, fg_color="transparent")
    th.pack(fill="x", padx=16, pady=(16, 8))  # 8px grid
    title_box = ctk.CTkFrame(th, fg_color="transparent")
    title_box.pack(side="left", fill="x", expand=True)
    ctk.CTkLabel(
        title_box,
        text="会话列表",
        font=ctk.CTkFont(size=16, weight="bold"),
        text_color=C["text"],
    ).pack(anchor="w")
    app.session_count_lbl = ctk.CTkLabel(
        title_box,
        text="加载中…",
        font=ctk.CTkFont(size=11),
        text_color=C["faint"],
    )
    app.session_count_lbl.pack(anchor="w", pady=(2, 0))

    search_box = ctk.CTkFrame(th, fg_color="transparent")
    search_box.pack(side="right")

    ctk.CTkLabel(
        search_box,
        text="终端",
        font=ctk.CTkFont(size=11),
        text_color=C["muted"],
    ).pack(side="left", padx=(0, 6))

    term_opts = app._get_terminal_options()
    app.session_terminal = SoftSelect(
        search_box,
        options=term_opts,
        value=app._get_preferred_terminal(),
        on_change=app._on_terminal_pref_change,
        width=150,
    )
    app.session_terminal.pack(side="left", padx=(0, 10))

    app.session_search = SoftEntry(search_box, placeholder="搜索工作区 / 预览 / 模型", width=220)
    app.session_search.pack(side="left")
    app.session_search.bind("<KeyRelease>", lambda _e: app._filter_sessions())

    # 搜索增强：时间范围 / 模型 / 提供商过滤
    filter_row = ctk.CTkFrame(th, fg_color="transparent")
    filter_row.pack(side="bottom", fill="x", pady=(10, 0))

    ctk.CTkLabel(
        filter_row, text="时间", font=ctk.CTkFont(size=11), text_color=C["muted"],
    ).pack(side="left", padx=(0, 6))
    app.session_time_filter = SoftSelect(
        filter_row,
        options=[("all", "全部"), ("today", "今天"), ("7d", "7天"), ("30d", "30天")],
        value="all",
        on_change=lambda _v: app._filter_sessions(0),
        width=100,
    )
    app.session_time_filter.pack(side="left", padx=(0, 12))

    ctk.CTkLabel(
        filter_row, text="模型", font=ctk.CTkFont(size=11), text_color=C["muted"],
    ).pack(side="left", padx=(0, 6))
    app.session_model_filter = SoftSelect(
        filter_row, options=[("", "全部模型")], value="",
        on_change=lambda _v: app._filter_sessions(0),
        width=170,
    )
    app.session_model_filter.pack(side="left", padx=(0, 12))

    ctk.CTkLabel(
        filter_row, text="提供商", font=ctk.CTkFont(size=11), text_color=C["muted"],
    ).pack(side="left", padx=(0, 6))
    app.session_provider_filter = SoftSelect(
        filter_row, options=[("", "全部提供商")], value="",
        on_change=lambda _v: app._filter_sessions(0),
        width=150,
    )
    app.session_provider_filter.pack(side="left")

    tip = ctk.CTkLabel(
        left.body,
        text="选中会话后：顶部「对话」用 pi 打开该次会话 ·「展开详情」查看内容 · 未选中时按钮置灰",
        font=ctk.CTkFont(size=11),
        text_color=C["faint"],
    )
    tip.pack(anchor="w", padx=18, pady=(0, 6))

    app.session_table = DataTable(
        left.body,
        columns=["时间", "工作区", "预览", "消息", "模型", "别名", "大小"],
        col_weights=[2, 3, 4, 1, 2, 2, 1],
        min_widths=[100, 130, 120, 56, 100, 80, 64],
        on_select=app._on_session_select,
        on_context_menu=app._session_context_menu,
        multi_select=True,
        row_h=52,
    )
    # ── 全局指令文件（弹窗编辑）──
    cf_card = Card(left.body, pad=12)
    cf_card.pack(fill="x", padx=10, pady=(0, 10))

    cf_head = ctk.CTkFrame(cf_card.inner, fg_color="transparent")
    cf_head.pack(fill="x")
    ctk.CTkLabel(
        cf_head, text="全局指令文件",
        font=ctk.CTkFont(size=14, weight="bold"), text_color=C["text"],
    ).pack(side="left")
    ctk.CTkLabel(
        cf_head, text="AGENTS.md / SYSTEM.md / APPEND_SYSTEM.md · 每个 pi 会话都会加载",
        font=ctk.CTkFont(size=11), text_color=C["faint"],
    ).pack(side="left", padx=(12, 0))
    app.context_files_btn = SoftButton(cf_head, "编辑", app._open_context_files_dialog, kind="primary", compact=True)
    app.context_files_btn.pack(side="right")

    cf_status = ctk.CTkLabel(
        cf_card.inner, text="", font=ctk.CTkFont(size=11), text_color=C["faint"],
    )
    cf_status.pack(anchor="w", pady=(8, 0))

    def _refresh_cf_status():
        try:
            items = app.ctx.list_context_files()
            parts = []
            for it in items:
                mark = "✓" if it.get("exists") else "✗"
                parts.append(f"{mark} {it.get('name')}")
            cf_status.configure(text="  ".join(parts) + "  · 点击「编辑」查看/修改")
        except Exception:
            cf_status.configure(text="读取失败")

    _refresh_cf_status()


    app.session_table.pack(fill="both", expand=True, padx=2, pady=(0, 2))



    # ── Detail body ──
    prev_card = Card(right, pad=14)
    prev_card.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
    for child in list(prev_card.inner.winfo_children()):
        child.destroy()
    prev_card.inner.pack_forget()
    body = ctk.CTkFrame(prev_card, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=14, pady=14)
    body.grid_columnconfigure(0, weight=1)
    body.grid_rowconfigure(3, weight=1)

    ctk.CTkLabel(
        body,
        text="会话详情",
        font=ctk.CTkFont(size=15, weight="bold"),
        text_color=C["text"],
        anchor="w",
    ).grid(row=0, column=0, sticky="ew", pady=(0, 8))

    app.session_meta_grid = ctk.CTkFrame(body, fg_color="transparent")
    app.session_meta_grid.grid(row=1, column=0, sticky="ew", pady=(0, 8))
    app.session_meta_grid.grid_columnconfigure(0, weight=1, uniform="meta")
    app.session_meta_grid.grid_columnconfigure(1, weight=1, uniform="meta")
    app._meta_value_labels = []

    def _meta_chip(parent, r, c, title):
        box = ctk.CTkFrame(parent, fg_color=C["bg_subtle"], corner_radius=10, height=62)
        box.grid(row=r, column=c, sticky="nsew", padx=(0 if c == 0 else 6, 0 if c == 1 else 6), pady=3)
        box.grid_propagate(False)
        ctk.CTkLabel(
            box, text=title, font=ctk.CTkFont(size=11), text_color=C["muted"], anchor="w"
        ).pack(fill="x", padx=12, pady=(8, 0))
        val = ctk.CTkLabel(
            box,
            text="—",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=C["text"],
            anchor="w",
            justify="left",
            wraplength=max(DETAIL_W // 2 - 48, 120),
        )
        val.pack(fill="x", padx=12, pady=(2, 8))
        app._meta_value_labels.append(val)
        return val

    app.meta_time = _meta_chip(app.session_meta_grid, 0, 0, "时间")
    app.meta_model = _meta_chip(app.session_meta_grid, 0, 1, "模型")
    app.meta_msgs = _meta_chip(app.session_meta_grid, 1, 0, "消息")
    app.meta_tokens = _meta_chip(app.session_meta_grid, 1, 1, "Token / 大小")

    app.session_extra = ctk.CTkFrame(body, fg_color=C["bg_subtle"], corner_radius=10)
    app.session_extra.grid(row=2, column=0, sticky="ew", pady=(0, 8))
    app.session_id_lbl = ctk.CTkLabel(
        app.session_extra, text="会话 ID：—", font=ctk.CTkFont(size=11),
        text_color=C["muted"], anchor="w", justify="left", wraplength=DETAIL_W - 48,
    )
    app.session_id_lbl.pack(fill="x", padx=12, pady=(10, 2))
    app.session_cwd_lbl = ctk.CTkLabel(
        app.session_extra, text="工作区：—", font=ctk.CTkFont(size=12),
        text_color=C["text"], anchor="w", justify="left", wraplength=DETAIL_W - 48,
    )
    app.session_cwd_lbl.pack(fill="x", padx=12, pady=2)
    app.session_path_lbl = ctk.CTkLabel(
        app.session_extra, text="路径：—", font=ctk.CTkFont(size=11),
        text_color=C["faint"], anchor="w", justify="left", wraplength=DETAIL_W - 48,
    )
    app.session_path_lbl.pack(fill="x", padx=12, pady=(2, 10))
    app.session_meta_lbl = app.session_cwd_lbl

    preview_wrap = ctk.CTkFrame(body, fg_color="transparent")
    preview_wrap.grid(row=3, column=0, sticky="nsew")
    preview_wrap.grid_columnconfigure(0, weight=1)
    preview_wrap.grid_rowconfigure(1, weight=1)
    ctk.CTkLabel(
        preview_wrap, text="对话内容", font=ctk.CTkFont(size=12, weight="bold"),
        text_color=C["text2"], anchor="w",
    ).grid(row=0, column=0, sticky="ew", pady=(0, 6))
    app.session_preview_hint = ctk.CTkLabel(
        preview_wrap, text="", font=ctk.CTkFont(size=11), text_color=C["faint"],
    )  # kept for compatibility
    app.session_preview = ctk.CTkTextbox(
        preview_wrap,
        fg_color=C["bg"],
        text_color=C["text"],
        font=ctk.CTkFont(size=12),
        corner_radius=10,
        border_width=1,
        border_color=C["line"],
        wrap="word",
    )
    app.session_preview.grid(row=1, column=0, sticky="nsew")
    app.session_preview.configure(state="disabled")

    # Compaction footer
    cmp_card = Card(right, pad=12)
    cmp_card.grid(row=1, column=0, sticky="ew")
    app._context_cmp_card = cmp_card
    for child in list(cmp_card.inner.winfo_children()):
        child.destroy()
    cmp_card.inner.pack_forget()
    cmp_body = ctk.CTkFrame(cmp_card, fg_color="transparent")
    cmp_body.pack(fill="both", expand=True, padx=12, pady=12)

    cmp_head = ctk.CTkFrame(cmp_body, fg_color="transparent")
    cmp_head.pack(fill="x")
    ctk.CTkLabel(
        cmp_head, text="自动压缩设置", font=ctk.CTkFont(size=13, weight="bold"), text_color=C["text"],
    ).pack(side="left")
    app.cmp_toggle_btn = SoftButton(
        cmp_head, "收起设置", app._toggle_context_compaction, kind="ghost", compact=True,
    )
    app.cmp_toggle_btn.pack(side="right")
    app._context_cmp_open = True

    app._context_cmp_content = ctk.CTkFrame(cmp_body, fg_color="transparent")
    app._context_cmp_content.pack(fill="x", pady=(8, 0))
    app._cmp_help_lbl = ctk.CTkLabel(
        app._context_cmp_content,
        text="上下文将满时自动摘要旧对话，保留最近内容。",
        font=ctk.CTkFont(size=12), text_color=C["muted"], anchor="w", justify="left",
        wraplength=DETAIL_W - 48,
    )
    app._cmp_help_lbl.pack(fill="x", pady=(0, 8))

    cmp = app.ctx.get_compaction()
    app.cmp_enabled = ctk.CTkCheckBox(
        app._context_cmp_content, text="启用 auto-compaction",
        font=ctk.CTkFont(size=12), text_color=C["text"],
        fg_color=C["accent"], hover_color=C["accent_h"],
    )
    app.cmp_enabled.pack(anchor="w")
    if cmp.get("enabled", True):
        app.cmp_enabled.select()

    fields = ctk.CTkFrame(app._context_cmp_content, fg_color="transparent")
    fields.pack(fill="x", pady=(8, 0))
    fields.grid_columnconfigure(0, weight=1, uniform="cmp")
    fields.grid_columnconfigure(1, weight=1, uniform="cmp")

    def num_field(parent, r, c, label, value, ph):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=r, column=c, sticky="ew", padx=(0 if c == 0 else 8, 0 if c == 1 else 8))
        ctk.CTkLabel(box, text=label, font=ctk.CTkFont(size=11), text_color=C["muted"], anchor="w").pack(fill="x", pady=(0, 4))
        e = ctk.CTkEntry(
            box, placeholder_text=ph, fg_color=C["bg_elev"], text_color=C["text"],
            corner_radius=8, border_width=1, border_color=C["line"], height=34,
        )
        e.pack(fill="x")
        e.insert(0, str(value))
        return e

    app.cmp_reserve = num_field(fields, 0, 0, "reserveTokens", cmp.get("reserveTokens", 16384), "16384")
    app.cmp_keep = num_field(fields, 0, 1, "keepRecentTokens", cmp.get("keepRecentTokens", 20000), "20000")
    SoftButton(
        app._context_cmp_content, "保存压缩设置", app._save_context_settings, kind="primary", compact=True,
    ).pack(anchor="w", pady=(12, 0))

    def _sync_wrap(_event=None):
        try:
            if not right_shell.winfo_ismapped():
                return
            w = max(right_shell.winfo_width(), DETAIL_W, 400)
            # Debounce: skip if width barely changed (reduces relayout churn)
            if abs(w - getattr(app, "_sync_wrap_last_w", 0)) < 5:
                return
            app._sync_wrap_last_w = w
            app._context_right_w = w
            wrap = max(w - 64, 180)
            half = max(w // 2 - 48, 120)
            for lbl in (app.session_cwd_lbl, app.session_path_lbl, app.session_id_lbl, app._cmp_help_lbl):
                lbl.configure(wraplength=wrap)
            for lbl in app._meta_value_labels:
                lbl.configure(wraplength=half)
        except Exception:
            pass

    app._sync_context_wrap = _sync_wrap
    right_shell.bind("<Configure>", _sync_wrap)

    app._all_session_rows = []
    app._update_context_expand_btn()
    app._reload_sessions()


# ──────────────────────────────────────────────
#  Packages Page
# ──────────────────────────────────────────────
def build_packages_page(app: "PiManagerApp", page: ctk.CTkFrame) -> None:
    header(
        page,
        "依赖包",
        "自动读取 settings.json · 支持添加与删除",
        actions=[("刷新", lambda: app.show_tab("packages", force=True), "ghost")],
    )

    defaults = app.settings.get_defaults()
    ctk.CTkLabel(
        page,
        text=f"当前默认模型：{defaults.get('defaultProvider') or '—'}  /  {defaults.get('defaultModel') or '—'}",
        font=ctk.CTkFont(size=13),
        text_color=C["muted"],
    ).pack(anchor="w", pady=(0, 16))

    # Add package card
    add_card = Card(page, pad=18)
    add_card.pack(fill="x", pady=(0, 18))

    ctk.CTkLabel(
        add_card.inner,
        text="添加依赖包",
        font=ctk.CTkFont(size=12),
        text_color=C["muted"],
    ).pack(anchor="w")

    row = ctk.CTkFrame(add_card.inner, fg_color="transparent")
    row.pack(fill="x", pady=(8, 0))

    app.pkg_entry = ctk.CTkEntry(
        row,
        placeholder_text="例如 npm:pi-rtk-optimizer",
        fg_color=C["bg_elev"],
        text_color=C["text"],
        corner_radius=8,
        border_width=1,
        border_color=C["line"],
    )
    app.pkg_entry.pack(side="left", fill="x", expand=True)

    SoftButton(row, "添加", app._add_package, kind="primary").pack(side="left", padx=(10, 0))
    SoftButton(row, "安装", app._install_package, kind="default").pack(side="left", padx=(8, 0))
    SoftButton(row, "删除所选", app._remove_package, kind="danger").pack(side="left", padx=(8, 0))

    # Package list
    list_card = Card(page, pad=0)
    list_card.pack(fill="both", expand=True)

    app.pkg_table = DataTable(
        list_card.body,
        columns=["包名称", "类型", "本地状态"],
        col_weights=[7, 2, 2],
        min_widths=[180, 90, 90],
        row_h=52,
    )
    app.pkg_table.pack(fill="both", expand=True, padx=2, pady=2)

    tip = ctk.CTkLabel(
        list_card.body,
        text="💡 仅配置 = 已加入配置但未安装到本地 · 选中后点「安装」执行 npm install",
        font=ctk.CTkFont(size=11),
        text_color=C["faint"],
    )
    tip.pack(pady=(4, 8))
    rows = []
    for p in app.settings.list_packages():
        rows.append(
            {
                "values": [p["name"], p["kind"], "已安装" if p["installed"] else "仅配置"],
                "payload": p,
            }
        )
    app.pkg_table.set_rows(rows)


def _build_ops_tools(app, parent):
    """运维工具：定时备份 / 日志查看 / 版本检查 / 一键诊断 / 配置快照 diff。"""
    import threading
    import tkinter as tk

    # ── 1. 定时备份 ──
    raw_ab = app.settings.data.get("auto_backup")
    ab = raw_ab if isinstance(raw_ab, dict) else {}
    bak_box = tk.Frame(parent, bg=C["card"])
    bak_box.pack(fill="x", pady=(8, 0))
    bak_row = tk.Frame(bak_box, bg=C["card"])
    bak_row.pack(fill="x")
    tk.Label(bak_row, text="定时备份", font=font(12, bold=True), fg=C["text"], bg=C["card"]).pack(side="left")
    ab_enabled = ctk.CTkCheckBox(
        bak_row, text="启用", font=ctk.CTkFont(size=12), text_color=C["text"],
        fg_color=C["accent"], hover_color=C["accent_h"],
    )
    ab_enabled.pack(side="left", padx=(12, 0))
    if ab.get("enabled"):
        ab_enabled.select()
    ctk.CTkLabel(bak_row, text="间隔(小时)", font=ctk.CTkFont(size=11), text_color=C["muted"]).pack(side="left", padx=(12, 6))
    ab_interval = ctk.CTkEntry(
        bak_row, width=70, fg_color=C["bg_elev"], text_color=C["text"],
        corner_radius=8, border_width=1, border_color=C["line"], height=32,
    )
    ab_interval.pack(side="left")
    ab_interval.insert(0, str(ab.get("interval_hours", 24)))
    ab_status = ctk.CTkLabel(bak_row, text="", font=ctk.CTkFont(size=11), text_color=C["muted"])
    ab_status.pack(side="left", padx=(12, 0))
    last = ab.get("last_backup") or ""
    ab_status.configure(text=f"上次备份 {last}" if last else "尚未备份")

    def _do_backup():
        try:
            import zipfile, datetime
            from platform_util import desktop_dir
            agent_dir = app.paths.agent_dir
            bak_dir = os.path.join(desktop_dir(), "pi-config-backup")
            os.makedirs(bak_dir, exist_ok=True)
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            out = os.path.join(bak_dir, f"pi-config-{ts}.zip")
            files = ["models.json", "settings.json", "auth.json"]
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
                for fn in files:
                    fp = os.path.join(agent_dir, fn)
                    if os.path.isfile(fp):
                        zf.write(fp, fn)
            ab["last_backup"] = time.strftime("%Y-%m-%d %H:%M")
            ab["dir"] = bak_dir
            app.settings.data["auto_backup"] = ab
            app.settings.save()
            ab_status.configure(text=f"上次备份 {ab['last_backup']}")
            app.toast(f"已备份到 {bak_dir}", "ok")
        except Exception as e:
            app.toast(f"备份失败：{e}", "error")

    def _save_auto_backup():
        try:
            ab["enabled"] = bool(ab_enabled.get())
            try:
                ab["interval_hours"] = max(1, int(ab_interval.get() or "24"))
            except ValueError:
                ab["interval_hours"] = 24
            app.settings.data["auto_backup"] = ab
            app.settings.save()
            app.toast(f"定时备份已{'启用' if ab['enabled'] else '停用'}（每 {ab['interval_hours']} 小时）", "ok")
        except Exception as e:
            app.toast(f"保存失败：{e}", "error")

    SoftButton(bak_row, "立即备份", _do_backup, kind="default", compact=True).pack(side="left", padx=(12, 0))
    SoftButton(bak_row, "保存设置", _save_auto_backup, kind="primary", compact=True).pack(side="left", padx=(6, 0))

    # ── 2. 一键诊断 ──
    sep = tk.Frame(parent, bg=C["line"], height=1)
    sep.pack(fill="x", pady=(12, 8))
    diag_head = tk.Frame(parent, bg=C["card"])
    diag_head.pack(fill="x")
    ctk.CTkLabel(diag_head, text="一键诊断", font=ctk.CTkFont(size=12, weight="bold"), text_color=C["text"]).pack(side="left")
    diag_btn = SoftButton(diag_head, "运行诊断", lambda: _run_diag(), kind="primary", compact=True)
    diag_btn.pack(side="right")
    diag_box = tk.Frame(parent, bg=C["card"])
    diag_box.pack(fill="x", pady=(6, 0))

    def _run_diag():
        diag_box.winfo_children()[0].destroy() if diag_box.winfo_children() else None
        busy = ctk.CTkLabel(diag_box, text="诊断中…", font=ctk.CTkFont(size=12), text_color=C["muted"])
        busy.pack(anchor="w")

        def _check():
            import platform, shutil as _sh
            results = []
            try:
                py_ver = platform.python_version()
                results.append(("Python 版本", py_ver, py_ver >= "3.10"))
            except Exception:
                results.append(("Python 版本", "未知", False))
            pi_bin = _sh.which("pi")
            results.append(("pi 可执行", pi_bin or "未找到", bool(pi_bin)))
            try:
                import subprocess as sp
                v = sp.run(["pi", "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
                results.append(("pi 版本", v or "未知", bool(v)))
            except Exception:
                results.append(("pi 版本", "获取失败", False))
            results.append(("models.json", "存在" if os.path.isfile(app.paths.models_file) else "缺失", os.path.isfile(app.paths.models_file)))
            results.append(("settings.json", "存在" if os.path.isfile(app.paths.settings_file) else "缺失", os.path.isfile(app.paths.settings_file)))
            ag = os.path.join(app.paths.agent_dir, "agents")
            results.append(("agents 目录", "存在" if os.path.isdir(ag) else "缺失", os.path.isdir(ag)))
            from extension_manager import ContextManager
            ctx = ContextManager(app.paths)
            wf = ctx.SUBAGENT_WORKFLOW_START in ctx.read_file("APPEND_SYSTEM.md")
            results.append(("子代理工作流", "已开启" if wf else "未开启", wf))
            sd = os.path.join(app.paths.agent_dir, "sessions")
            n = 0
            if os.path.isdir(sd):
                for _r, _d, _fs in os.walk(sd):
                    n += len([f for f in _fs if f.endswith(".jsonl")])
            results.append(("会话文件", f"{n} 个", n > 0))
            try:
                import tkinter as _tk
                _tk.TkVersion
                results.append(("tkinter", "可用", True))
            except Exception:
                results.append(("tkinter", "不可用", False))
            app.after(0, lambda: _render_diag(results))

        def _render_diag(results):
            for w in list(diag_box.winfo_children()):
                w.destroy()
            for label, val, ok in results:
                row = tk.Frame(diag_box, bg=C["card"])
                row.pack(fill="x", pady=1)
                mark = "✅" if ok else "❌"
                ctk.CTkLabel(row, text=f"{mark} {label}", font=ctk.CTkFont(size=12), text_color=C["text"]).pack(side="left")
                ctk.CTkLabel(row, text=val, font=ctk.CTkFont(size=11), text_color=C["muted"]).pack(side="right")

        threading.Thread(target=_check, daemon=True).start()

    # ── 3. 版本检查 ──
    sep2 = tk.Frame(parent, bg=C["line"], height=1)
    sep2.pack(fill="x", pady=(12, 8))
    ver_head = tk.Frame(parent, bg=C["card"])
    ver_head.pack(fill="x")
    ctk.CTkLabel(ver_head, text="版本检查", font=ctk.CTkFont(size=12, weight="bold"), text_color=C["text"]).pack(side="left")
    ver_lbl = ctk.CTkLabel(ver_head, text="", font=ctk.CTkFont(size=11), text_color=C["muted"])
    ver_lbl.pack(side="left", padx=(12, 0))
    SoftButton(ver_head, "检查更新", lambda: _check_version(), kind="primary", compact=True).pack(side="right")

    def _check_version():
        ver_lbl.configure(text="检查中…")
        import subprocess as sp, urllib.request

        def _work():
            cur = ""
            latest = ""
            try:
                cur = sp.run(["pi", "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
            except Exception:
                cur = "未知"
            try:
                with urllib.request.urlopen("https://registry.npmjs.org/@earendil-works/pi-coding-agent/latest", timeout=15) as r:
                    import json as _j
                    latest = _j.loads(r.read().decode("utf-8")).get("version", "")
            except Exception:
                latest = "获取失败"
            app.after(0, lambda: _show(cur, latest))

        def _show(cur, latest):
            try:
                cur_v = tuple(int(x) for x in cur.split(".")[:3] if x.isdigit())
                lat_v = tuple(int(x) for x in latest.split(".")[:3] if x.isdigit())
                has_update = bool(lat_v) and lat_v > cur_v
            except Exception:
                has_update = False
            if has_update:
                ver_lbl.configure(text=f"当前 {cur} · 最新 {latest} · 有新版本", text_color=C["warn"])
            elif latest and latest != "获取失败":
                ver_lbl.configure(text=f"当前 {cur} · 最新 {latest} · 已是最新", text_color=C["ok"])
            else:
                ver_lbl.configure(text=f"当前 {cur} · {latest}", text_color=C["muted"])

        threading.Thread(target=_work, daemon=True).start()

    # ── 4. 配置快照 diff ──
    sep3 = tk.Frame(parent, bg=C["line"], height=1)
    sep3.pack(fill="x", pady=(12, 8))
    diff_head = tk.Frame(parent, bg=C["card"])
    diff_head.pack(fill="x")
    ctk.CTkLabel(diff_head, text="配置快照对比", font=ctk.CTkFont(size=12, weight="bold"), text_color=C["text"]).pack(side="left")
    app._snap_data = {}
    SoftButton(diff_head, "保存快照", lambda: _snap(), kind="default", compact=True).pack(side="right")
    SoftButton(diff_head, "对比快照", lambda: _diff(), kind="primary", compact=True).pack(side="right", padx=(6, 0))
    diff_lbl = ctk.CTkLabel(parent, text="保存当前 models/settings 快照，之后对比显示差异", font=ctk.CTkFont(size=11), text_color=C["faint"])
    diff_lbl.pack(anchor="w", pady=(4, 0))
    diff_box = tk.Frame(parent, bg=C["card"])
    diff_box.pack(fill="x", pady=(4, 0))

    def _snap():
        try:
            app._snap_data = {}
            for fn in ("models.json", "settings.json", "auth.json"):
                fp = os.path.join(app.paths.agent_dir, fn)
                if os.path.isfile(fp):
                    with open(fp, "r", encoding="utf-8", errors="replace") as f:
                        app._snap_data[fn] = f.read()
            for w in list(diff_box.winfo_children()):
                w.destroy()
            ctk.CTkLabel(diff_box, text=f"已保存 {len(app._snap_data)} 个文件快照", font=ctk.CTkFont(size=12), text_color=C["ok"]).pack(anchor="w")
        except Exception as e:
            app.toast(f"快照失败：{e}", "error")

    def _diff():
        for w in list(diff_box.winfo_children()):
            w.destroy()
        if not app._snap_data:
            ctk.CTkLabel(diff_box, text="请先保存快照", font=ctk.CTkFont(size=12), text_color=C["warn"]).pack(anchor="w")
            return
        for fn, old in app._snap_data.items():
            fp = os.path.join(app.paths.agent_dir, fn)
            if not os.path.isfile(fp):
                continue
            with open(fp, "r", encoding="utf-8", errors="replace") as f:
                new = f.read()
            if old == new:
                ctk.CTkLabel(diff_box, text=f"✅ {fn}：无变化", font=ctk.CTkFont(size=12), text_color=C["ok"]).pack(anchor="w")
            else:
                ol = old.splitlines()
                nl = new.splitlines()
                added = len(nl) - len(ol)
                ctk.CTkLabel(
                    diff_box, text=f"⚠️ {fn}：内容有变化（{len(ol)} → {len(nl)} 行{', +' + str(added) if added >= 0 else str(added)})",
                    font=ctk.CTkFont(size=12), text_color=C["warn"],
                ).pack(anchor="w")

    # ── 5. 日志查看 ──
    sep4 = tk.Frame(parent, bg=C["line"], height=1)
    sep4.pack(fill="x", pady=(12, 8))
    log_head = tk.Frame(parent, bg=C["card"])
    log_head.pack(fill="x")
    ctk.CTkLabel(log_head, text="日志查看", font=ctk.CTkFont(size=12, weight="bold"), text_color=C["text"]).pack(side="left")
    SoftButton(log_head, "刷新日志", lambda: _load_logs(), kind="ghost", compact=True).pack(side="right")
    log_list_row = tk.Frame(parent, bg=C["card"])
    log_list_row.pack(fill="x", pady=(6, 0))
    log_sel = SoftSelect(log_list_row, options=[("", "（无日志）")], value="", width=280)
    log_sel.pack(side="left")
    log_view = tk.Text(parent, height=6, bg=C["bg_elev"], fg=C["text"], relief="flat", borderwidth=1, highlightthickness=1, highlightbackground=C["line"], highlightcolor=C["line"], font=font(12))
    log_view.pack(fill="x", pady=(6, 0))

    def _load_logs():
        import glob
        logs = []
        for pat in (os.path.join(app.paths.agent_dir, "logs", "*.log"), os.path.join(app.paths.agent_dir, "*.log")):
            logs.extend(glob.glob(pat))
        logs = sorted(set(logs))
        if not logs:
            log_sel.set_options([("", "（未找到日志文件）")])
            log_view.delete("1.0", "end")
            log_view.insert("1.0", "未找到 pi 日志文件。\n通常位于 ~/.pi/agent/logs/ 或 ~/.pi/agent/*.log")
            return
        opts = [(p, os.path.basename(p)) for p in logs]
        log_sel.set_options(opts)
        log_sel.set(opts[0][0])
        _show_log(opts[0][0])

    def _show_log(path):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            log_view.delete("1.0", "end")
            log_view.insert("1.0", content[-8000:] if len(content) > 8000 else content)
        except Exception as e:
            log_view.delete("1.0", "end")
            log_view.insert("1.0", f"读取失败：{e}")

    log_sel.on_change = _show_log
    _load_logs()


# ──────────────────────────────────────────────
#  Device Page — async render to avoid UI freeze
# ──────────────────────────────────────────────
def build_device_page(app: "PiManagerApp", page: ctk.CTkFrame) -> None:
    header(
        page,
        "设备信息",
        "本机与 pi 配置路径一览 · 运维工具",
        actions=[("刷新", lambda: app.show_tab("device", force=True), "ghost")],
    )
    # Scrollable container for all content
    body = ctk.CTkScrollableFrame(
        page, fg_color=C["bg"], corner_radius=0,
        scrollbar_fg_color=C["bg"],
        scrollbar_button_color=C["line"],
        scrollbar_button_hover_color=C["accent"],
    )
    body.pack(fill="both", expand=True)

    # ── 运维工具 ──
    ops_card = Card(body, pad=18)
    ops_card.pack(fill="x", pady=(0, 18))
    ctk.CTkLabel(
        ops_card.inner, text="运维工具",
        font=ctk.CTkFont(size=15, weight="bold"), text_color=C["text"],
    ).pack(anchor="w")
    _build_ops_tools(app, ops_card.inner)

    card = Card(body, pad=0)
    card.pack(fill="both", expand=True)

    # Show loading placeholder
    loading_lbl = ctk.CTkLabel(
        card.body,
        text="正在获取设备信息…",
        font=ctk.CTkFont(size=14),
        text_color=C["muted"],
    )
    loading_lbl.pack(pady=40)

    def _collect():
        """Collect device info in background thread."""
        try:
            device_rows = get_device_info(app.paths)
        except Exception:
            device_rows = []

        defaults_data = {}
        settings_data = {}
        sessions_dir = ""
        try:
            defaults_data = app.settings.get_defaults()
            settings_data = app.settings.data
            sessions_dir = os.path.join(getattr(app.paths, "agent_dir", "") or "", "sessions")
        except Exception:
            pass

        rows = []
        rows.append({
            "values": [
                "当前默认模型",
                f"{defaults_data.get('defaultProvider') or '—'} / {defaults_data.get('defaultModel') or '—'}",
            ],
            "payload": {"action": "open", "path": app.paths.models_file, "label": "models.json"},
        })
        rows.append({
            "values": [
                "主题",
                str(defaults_data.get("theme") or settings_data.get("theme") or "—"),
            ],
            "payload": {"action": "open", "path": app.paths.settings_file, "label": "settings.json"},
        })
        rows.append({
            "values": ["会话目录", sessions_dir or "—"],
            "payload": {"action": "open", "path": sessions_dir, "label": "会话目录"},
        })
        for item in device_rows:
            label = item["label"]
            path = item["value"]
            # Determine if path is actionable
            action = None
            if label in ("models.json", "settings.json") and os.path.isfile(path):
                action = "open"
            elif label in ("pi 根目录", "agent 目录", "packages 目录", "用户目录", "会话目录") and os.path.isdir(path):
                action = "open"
            rows.append({
                "values": [label, path],
                "payload": {"action": action, "path": path, "label": label} if action else {},
            })

        # Schedule UI update on main thread
        app.after(0, lambda rows=rows: _render(rows))

    def _render(rows):
        """Render the table on the main thread."""
        try:
            if not page.winfo_exists() or not card.winfo_exists() or not loading_lbl.winfo_exists():
                return
        except Exception:
            return
        
        loading_lbl.destroy()
        table = DataTable(
            card.body,
            columns=["项目", "值"],
            col_weights=[2, 7],
            min_widths=[140, 260],
            row_h=48,
            on_context_menu=app._device_context_menu,
        )
        table.pack(fill="both", expand=True, padx=2, pady=2)
        table.set_rows(rows)

    # Run collection in background
    threading.Thread(target=_collect, daemon=True).start()


def build_stats_page(app: "PiManagerApp", parent: ctk.CTkFrame):
    import math
    from stats import StatsManager

    sm = getattr(app, "stats", None) or StatsManager(app.paths)
    app.stats = sm

    header(parent, "用量统计", "按提供商、模型、日期聚合的请求数与 Token 消耗")

    # Scrollable container for all content
    body = ctk.CTkScrollableFrame(
        parent, fg_color=C["bg"], corner_radius=0,
        scrollbar_fg_color=C["bg"],
        scrollbar_button_color=C["line"],
        scrollbar_button_hover_color=C["accent"],
    )
    body.pack(fill="both", expand=True)

    # ── Loading label ──
    loading = tk.Label(body, text="正在扫描会话…", font=font(11), fg=C["muted"], bg=C["bg"])
    loading.pack(pady=30)

    # ── Summary cards row ──
    cards_frame = tk.Frame(body, bg=C["bg"], highlightthickness=0, bd=0)
    cards_frame.pack(fill="x", pady=(0, 12))
    cards_frame.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="sc")

    def _stat_card(parent, col, title, color):
        box = tk.Frame(
            parent, bg=C["card"], highlightthickness=1,
            highlightbackground=C["line"], bd=0,
        )
        box.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 0 if col == 3 else 6))
        # Accent bar
        bar = tk.Frame(box, bg=color, width=3, highlightthickness=0, bd=0)
        bar.pack(side="left", fill="y", padx=(0, 12), pady=12)
        # Title + value
        inner = tk.Frame(box, bg=C["card"], highlightthickness=0, bd=0)
        inner.pack(side="left", fill="both", expand=True, pady=12)
        tk.Label(inner, text=title, font=font(11), fg=C["muted"], bg=C["card"]).pack(anchor="w")
        lbl = tk.Label(inner, text="—", font=font(24, bold=True), fg=C["text"], bg=C["card"])
        lbl.pack(anchor="w", pady=(2, 0))
        return lbl

    def _human_num(n: int) -> str:
        if n < 1000:
            return str(n)
        if n < 1000000:
            return f"{n / 1000:.1f}K"
        return f"{n / 1000000:.1f}M"

    sc_total_req = _stat_card(cards_frame, 0, "总请求数", C["accent"])
    sc_total_tok = _stat_card(cards_frame, 1, "总 Token", C["ok"])
    sc_total_err = _stat_card(cards_frame, 2, "错误数", C["danger"])
    sc_total_ses = _stat_card(cards_frame, 3, "会话数", C["warn"])

    # Timestamp label
    ts_lbl = tk.Label(body, text="", font=font(10), fg=C["faint"], bg=C["bg"])
    ts_lbl.pack(anchor="e", pady=(0, 8))

    # ── Charts area ──
    charts = tk.Frame(body, bg=C["bg"], highlightthickness=0, bd=0)
    charts.pack(fill="x")
    charts.grid_columnconfigure(0, weight=1)
    charts.grid_columnconfigure(1, weight=1)

    # Provider chart
    prov_card = Card(charts, pad=14)
    prov_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
    tk.Label(prov_card.inner, text="按提供商", font=font(13, bold=True), fg=C["text"], bg=C["card"]).pack(anchor="w", pady=(0, 10))
    prov_bars = tk.Frame(prov_card.inner, bg=C["card"], highlightthickness=0, bd=0)
    prov_bars.pack(fill="both", expand=True)

    # Model chart
    model_card = Card(charts, pad=14)
    model_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
    tk.Label(model_card.inner, text="按模型", font=font(13, bold=True), fg=C["text"], bg=C["card"]).pack(anchor="w", pady=(0, 10))
    model_bars = tk.Frame(model_card.inner, bg=C["card"], highlightthickness=0, bd=0)
    model_bars.pack(fill="both", expand=True)

    # Trend chart
    trend_card = Card(body, pad=14)
    trend_card.pack(fill="x", pady=(10, 0))
    tk.Label(trend_card.inner, text="每日趋势", font=font(13, bold=True), fg=C["text"], bg=C["card"]).pack(anchor="w", pady=(0, 8))
    trend_canvas = tk.Canvas(
        trend_card.inner, bg=C["card"], highlightthickness=0, bd=0, height=160,
    )
    trend_canvas.pack(fill="x")

    # Recent sessions table
    recent_card = Card(body, pad=12)
    recent_card.pack(fill="both", expand=True, pady=(10, 0))
    tk.Label(recent_card.inner, text="最近会话", font=font(13, bold=True), fg=C["text"], bg=C["card"]).pack(anchor="w", pady=(0, 8))
    recent_table = DataTable(
        recent_card.inner,
        columns=["⭐", "标题", "工作区", "模型", "请求数", "日期"],
        col_weights=[1, 4, 4, 3, 1, 2],
        min_widths=[36, 100, 120, 80, 56, 80],
        row_h=40,
    )
    recent_table.pack(fill="both", expand=True)
    recent_table.pack_propagate(False)

    # ── Async data loading ──
    def _draw_trend(canvas, by_day):
        canvas.delete("all")
        w = canvas.winfo_width() or 600
        h = canvas.winfo_height() or 160
        if w < 10 or h < 10:
            canvas.after(100, lambda: _draw_trend(canvas, by_day))
            return
        if not by_day:
            canvas.create_text(
                w // 2, h // 2, text="暂无数据",
                fill=C["muted"], font=font(12),
            )
            return
        pad_l, pad_r, pad_t, pad_b = 50, 20, 20, 30
        plot_w = w - pad_l - pad_r
        plot_h = h - pad_t - pad_b
        max_v = max((d["requests"] for d in by_day), default=1)
        # Grid
        for i in range(5):
            y = pad_t + int(plot_h * i / 4)
            canvas.create_line(pad_l, y, pad_l + plot_w, y, fill=C["line"], dash=(2, 4))
            canvas.create_text(pad_l - 8, y, text=str(int(max_v * (4 - i) / 4)),
                anchor="e", fill=C["muted"], font=font(9))
        # Points + line
        n = len(by_day)
        points = []
        for i, d in enumerate(by_day):
            x = pad_l + int(plot_w * i / max(n - 1, 1))
            y = pad_t + int(plot_h * (1 - d["requests"] / max(max_v, 1)))
            points.append((x, y))
        if len(points) >= 2:
            area_pts = [points[0][0], pad_t + plot_h]
            for px, py in points:
                area_pts.extend([px, py])
            area_pts.extend([points[-1][0], pad_t + plot_h])
            canvas.create_polygon(*area_pts, fill=C["accent_soft"], outline="")
        for i in range(len(points) - 1):
            canvas.create_line(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1],
                fill=C["accent"], width=2)
        for x, y in points:
            canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=C["accent"], outline="#ffffff", width=1)
        # Date labels
        step = max(1, n // 6)
        for i in range(0, n, step):
            d = by_day[i]
            x = pad_l + int(plot_w * i / max(n - 1, 1))
            canvas.create_text(x, pad_t + plot_h + 14, text=(d["date"] or "")[-5:],
                fill=C["text2"], font=font(9))

    _loaded = False

    def _load_data():
        nonlocal _loaded
        if _loaded:
            return
        _loaded = True
        import threading
        def _scan():
            try:
                data = sm.collect()
            except Exception:
                data = None
            app.after(0, lambda d=data: _render_data(d))
        def _render_data(data):
            if data is None:
                try:
                    loading.configure(text="加载失败")
                except Exception:
                    pass
                return
            try:
                if not parent.winfo_exists():
                    return
                loading.destroy()
            except Exception:
                return
            _fill_stats(data)
        threading.Thread(target=_scan, daemon=True).start()

    def _fill_stats(data):
        totals = data.get("totals", {})
        sc_total_req.configure(text=_human_num(totals.get("requests", 0)))
        sc_total_tok.configure(text=_human_num(totals.get("tokens", 0)))
        sc_total_err.configure(text=str(totals.get("errors", 0)))
        sc_total_ses.configure(text=str(totals.get("sessions", 0)))

        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        ts_lbl.configure(text=f"统计时间: {ts}")

        # Bar charts
        _draw_bar_chart(prov_bars, data.get("by_provider", []), "provider", "requests", C["accent"])
        _draw_bar_chart(model_bars, data.get("by_model", []), "model", "requests", C["accent_h"])

        # Trend
        _draw_trend(trend_canvas, data.get("by_day", []))
        trend_canvas.bind("<Configure>", lambda e: _draw_trend(trend_canvas, data.get("by_day", [])))

        # Recent table
        recent_rows = []
        favs = set(getattr(app, "_favorite_sessions", set()))
        for s in data.get("recent_sessions", [])[:30]:
            path = s.get("file", "")
            is_fav = "★" if path in favs else "☆"
            recent_rows.append({
                "values": [
                    is_fav,
                    s.get("name", "") or s.get("file", "")[:30],
                    s.get("cwd", "")[:40],
                    s.get("model", "—"),
                    str(s.get("requests", 0)),
                    (s.get("date", "") or "")[:10],
                ],
                "payload": s,
            })
        recent_table.set_rows(recent_rows)

        # Favorite toggle on click
        def _on_recent_click(row):
            s = row.get("payload", {})
            path = s.get("file", "")
            if not path:
                return
            favs = getattr(app, "_favorite_sessions", set())
            if path in favs:
                favs.discard(path)
            else:
                favs.add(path)
            app._favorite_sessions = favs
            # Save to settings
            try:
                app.settings.data["favorite_sessions"] = sorted(favs)
                app.settings.save()
            except Exception:
                pass
            # Refresh the row
            is_fav = "★" if path in favs else "☆"
            for i, row_data in enumerate(recent_table.rows):
                if row_data.get("payload", {}).get("file", "") == path:
                    row_data["values"][0] = is_fav
                    recent_table.set_rows(recent_table.rows)
                    break

        recent_table.on_select = _on_recent_click
    def _draw_bar_chart(parent, items, name_key, value_key, color):
        for w in list(parent.winfo_children()):
            w.destroy()
        if not items:
            tk.Label(parent, text="暂无数据", font=font(11), fg=C["muted"], bg=C["card"]).pack()
            return
        max_val = max((item.get(value_key, 0) for item in items), default=1)
        for item in items[:10]:
            val = item.get(value_key, 0)
            name = str(item.get(name_key, "?"))[:24]
            pct = val / max(max_val, 1)
            row = tk.Frame(parent, bg=C["card"], highlightthickness=0, bd=0)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=name, font=font(11), fg=C["text2"], bg=C["card"],
                anchor="w", width=18).pack(side="left")
            bar_w = max(2, int(pct * 120))
            bar = tk.Frame(row, bg=color, height=18, width=bar_w, highlightthickness=0, bd=0)
            bar.pack(side="left", padx=(6, 0))
            bar.pack_propagate(False)
            tk.Label(row, text=str(val), font=font(10, bold=True), fg=C["text"],
                bg=C["card"]).pack(side="left", padx=(6, 0))

    from datetime import datetime
    app.after(10, _load_data)

    # ── Horizontal bar chart helper ──
    BAR_COLORS = ["#3b82f6", "#60a5fa", "#2563eb", "#93c5fd", "#1d4ed8", "#bfdbfe", "#1e40af", "#dbeafe"]

    def _build_hbar(container, label, val, max_val, color_idx):
        """Build a clean horizontal bar row using CTkFrames."""
        row = ctk.CTkFrame(container, fg_color="transparent", height=32)
        row.pack(fill="x", pady=2)
        row.pack_propagate(False)

        # Label
        ctk.CTkLabel(
            row, text=label, font=font(11), text_color=C["text2"],
            anchor="w", width=120,
        ).pack(side="left", padx=(0, 8))

        pct = min(val / max(max_val, 1), 1.0)
        avail_w = container.winfo_width() or 400
        bar_width = max(int((avail_w - 150) * pct), 2 if pct > 0 else 0)

        # Bar track
        track = ctk.CTkFrame(
            row, fg_color=C["bg_subtle"], corner_radius=6,
            height=20,
        )
        track.pack(side="left", fill="x", expand=True)
        track.pack_propagate(False)

        if bar_width > 0:
            bar = ctk.CTkFrame(
                track, fg_color=BAR_COLORS[color_idx % len(BAR_COLORS)],
                corner_radius=6, height=20, width=bar_width,
            )
            bar.place(relx=0, rely=0, relheight=1)
            bar.pack_propagate(False)

        # Value label placed in row after track
        ctk.CTkLabel(
            row, text=f"{val:,}", font=font(10, bold=True),
            text_color=C["text2"], width=60, anchor="e",
        ).pack(side="right", padx=(4, 8))


    def _format_tokens(n):
        if n >= 1_000_000:
            return f"{n / 1_000_000:.1f}M"
        if n >= 1_000:
            return f"{n / 1_000:.1f}K"
        return str(n)



def build_home_page(app: "PiManagerApp", parent: ctk.CTkFrame):
    """🏠 Home dashboard with quick overview and actions."""
    import webbrowser

    header(parent, "pi Manager", "一站式管理配置、会话与用量")

    body = ctk.CTkFrame(parent, fg_color="transparent")
    body.pack(fill="both", expand=True)

    # ── Quick stats row — refined cards ──
    qs = app.stats.get_quick_stats()
    stats_frame = ctk.CTkFrame(body, fg_color="transparent")
    stats_frame.pack(fill="x", pady=(0, 24))
    stats_frame.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="hs")

    stat_items = [
        ("提供商", qs["provider_count"], C["accent"]),
        ("模型", qs["model_count"], C["ok"]),
        ("总会话", qs["total_sessions"], C["warn"]),
        ("最近7天", qs["recent_sessions"], C["accent"]),
    ]
    for i, (label, val, color) in enumerate(stat_items):
        box = ctk.CTkFrame(
            stats_frame, fg_color=C["card"], corner_radius=12,
            border_width=1, border_color=C["line"]
        )
        box.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0 if i == 3 else 10))

        ctk.CTkLabel(
            box, text=label, font=font(11, bold=True),
            text_color=C["muted"]
        ).pack(pady=(20, 4))

        ctk.CTkLabel(
            box, text=str(val), font=font(40, bold=True), text_color=color,
        ).pack(pady=(0, 6))

        # Bottom accent line — thicker
        ctk.CTkFrame(
            box, fg_color=color, height=3, corner_radius=2
        ).pack(fill="x", padx=20, pady=(0, 20))

    # ── Section: Quick Actions ──
    ctk.CTkLabel(
        body, text="快速操作", font=font(14, bold=True), text_color=C["text"],
    ).pack(anchor="w", pady=(0, 16))

    act_grid = ctk.CTkFrame(body, fg_color="transparent")
    act_grid.pack(fill="x")
    act_grid.grid_columnconfigure((0, 1, 2), weight=1, uniform="ha")

    actions = [
        ("API 管理", "管理提供商与模型", lambda: app.show_tab("api")),
        ("聊天上下文", "浏览与预览会话", lambda: app.show_tab("context")),
        ("用量统计", "查看请求与Token消耗", lambda: app.show_tab("stats")),
        ("依赖包", "管理pi扩展", lambda: app.show_tab("packages")),
        ("设备信息", "查看系统与pi配置", lambda: app.show_tab("device")),
        ("备份配置", "保存与恢复配置", app._backup_config),
    ]

    for i, (title, desc, cmd) in enumerate(actions):
        row = i // 3
        col = i % 3
        card = ctk.CTkFrame(
            act_grid,
            fg_color=C["card"],
            corner_radius=14,
            border_width=1,
            border_color=C["line"],
            cursor="hand2",
        )
        card.grid(row=row, column=col, sticky="nsew", padx=4, pady=4)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=18, pady=16)

        ctk.CTkLabel(
            inner, text=title, font=font(14, bold=True), text_color=C["text"],
        ).pack(anchor="w")
        ctk.CTkLabel(
            inner, text=desc, font=font(11), text_color=C["muted"],
        ).pack(anchor="w", pady=(4, 0))

        # Hover — accent border + subtle lift
        def _on_enter(e, c=card):
            try:
                c.configure(fg_color=C["bg_subtle"], border_color=C["accent"])
            except Exception:
                pass
        def _on_leave(e, c=card):
            try:
                c.configure(fg_color=C["card"], border_color=C["line"])
            except Exception:
                pass
        card.bind("<Enter>", _on_enter)
        card.bind("<Leave>", _on_leave)
        inner.bind("<Enter>", _on_enter)
        inner.bind("<Leave>", _on_leave)
        for w in inner.winfo_children():
            try:
                w.bind("<Enter>", _on_enter)
                w.bind("<Leave>", _on_leave)
                w.bind("<Button-1>", lambda e, c=cmd: c())
            except Exception:
                pass
        card.bind("<Button-1>", lambda e, c=cmd: c())
        inner.bind("<Button-1>", lambda e, c=cmd: c())

    # ── Footer ──
    ctk.CTkFrame(body, fg_color=C["line"], height=1).pack(fill="x", pady=(24, 0))
    footer = ctk.CTkFrame(body, fg_color="transparent")
    footer.pack(fill="x", pady=(12, 8))
    try:
        import platform
        py_ver = platform.python_version()
        os_name = platform.system()
        ctk.CTkLabel(
            footer,
            text=f"Python {py_ver}  ·  {os_name}  ·  pi Manager",
            font=font(10),
            text_color=C["faint"],
        ).pack(side="left")



    except Exception:

        pass





# ──────────────────────────────────────────────

# ──────────────────────────────────────────────
#  Subagent Page — 主代理 / 子代理模型配置
# ──────────────────────────────────────────────

def _rewrite_agent_frontmatter(text: str, new_model: str):
    """重写单份 markdown 的 frontmatter model 字段；无 frontmatter 返回 None。"""
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    if bom:
        text = text[len(bom):]
    if not text.startswith("---"):
        return None
    lines = text.split("\n")
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return None
    fm = lines[1:end]
    model_idx = None
    for i, ln in enumerate(fm):
        if re.match(r"^[ \t]*model:", ln):
            model_idx = i
            break
    if new_model:
        if model_idx is not None:
            indent = re.match(r"^[ \t]*", fm[model_idx]).group(0)
            fm[model_idx] = f"{indent}model: {new_model}"
        else:
            # 插到 name: / description: 之后，保持 frontmatter 可读性
            insert_after = None
            for i, ln in enumerate(fm):
                if re.match(r"^[ \t]*name:", ln):
                    insert_after = i
                    break
            if insert_after is None:
                for i, ln in enumerate(fm):
                    if re.match(r"^[ \t]*description:", ln):
                        insert_after = i
                        break
            if insert_after is not None:
                fm.insert(insert_after + 1, f"model: {new_model}")
            else:
                fm.insert(0, f"model: {new_model}")
    else:
        if model_idx is not None:
            del fm[model_idx]
    return bom + "\n".join(lines[:1] + fm + lines[end:])


def _update_agent_models(agent_dir: str, provider: str, model: str, enabled: bool):
    """批量更新 agents/*.md 的 frontmatter model 字段。

    enabled=True  → 写入 ``model: provider/model``（文件缺失则插入）
    enabled=False → 删除 model 字段（子代理继承主代理模型）
    保留 frontmatter 其余字段与正文。返回 (更新数, 失败数)。
    """
    agents_path = os.path.join(agent_dir, "agents")
    if not os.path.isdir(agents_path):
        raise FileNotFoundError(f"agents 目录不存在：{agents_path}")
    md_files = sorted(
        f for f in os.listdir(agents_path)
        if f.lower().endswith(".md") and os.path.isfile(os.path.join(agents_path, f))
    )
    new_model = f"{provider}/{model}" if enabled and provider and model else ""
    updated = 0
    failed = 0
    for name in md_files:
        path = os.path.join(agents_path, name)
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
            rewritten = _rewrite_agent_frontmatter(text, new_model)
            if rewritten is None or rewritten == text:
                continue
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(rewritten)
            updated += 1
        except Exception:
            failed += 1
    return updated, failed


def _parse_agent_md(text: str) -> dict:
    """从 agent md 的 YAML frontmatter 中提取 name / description / model / tools。"""
    meta = {"name": "", "description": "", "model": "", "tools": []}
    if not text.startswith("---"):
        return meta
    lines = text.split("\n")
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return meta
    for ln in lines[1:end]:
        if ":" not in ln:
            continue
        k, _, v = ln.partition(":")
        k = k.strip()
        v = v.strip()
        if k == "name":
            meta["name"] = v
        elif k == "description":
            meta["description"] = v
        elif k == "model":
            meta["model"] = v
        elif k == "tools":
            meta["tools"] = [t.strip() for t in v.split(",") if t.strip()]
    return meta


def _agents_dir(app) -> str:
    return os.path.join(getattr(app.paths, "agent_dir", "") or "", "agents")


CHEAP_MODEL_HINTS = ("flash", "lite", "mini", "turbo", "compact", "small", "fast", "nano")

DEFAULT_AGENTS = [
    ("worker", "通用执行工人子代理 —— 实际写代码/改文件", "read, grep, find, ls, bash, write, replace", "你是 worker 子代理，负责实际干活：读取文件、理解任务、用 write/replace 实现功能、修复 bug。完成后简要汇报改了什么、为什么这么改。不要擅自扩大任务范围。"),
    ("reviewer", "代码审查子代理 —— 检查 bug、安全、质量问题", "read, grep, find, ls, bash", "你是 reviewer 子代理，负责审查改动：读 diff 和相关文件，找出 bug、安全隐患、性能问题、代码风格问题。输出问题清单（按严重程度排序），不要修改文件。"),
    ("scout", "侦察子代理 —— 只读搜索信息、调研代码结构", "read, grep, find, ls, bash", "你是 scout 子代理，负责只读侦察：搜索文件、阅读代码、调研现有实现。输出发现的事实和结论，不要修改任何文件。"),
    ("planner", "规划子代理 —— 制定实现方案与步骤", "read, grep, find, ls, bash", "你是 planner 子代理，负责制定实现方案：分析需求、拆解步骤、列出涉及文件与依赖关系。输出清晰的实施计划，不要修改文件。"),
]

def _agent_md(name: str, desc: str, tools: str, prompt: str, model_line: str = "") -> str:
    model_field = f"model: {model_line}\n" if model_line else ""
    return (
        "---\n"
        f"name: {name}\n"
        f"description: {desc}\n"
        + model_field
        + f"tools: {tools}\n"
        "thinkingLevel: medium\n"
        "---\n"
        f"{prompt}\n"
    )

def _ensure_default_agents(agent_dir: str, model: str = "") -> int:
    """确保 agents 目录存在，缺失的默认子代理自动创建。返回创建的个数。"""
    agents_path = os.path.join(agent_dir, "agents")
    try:
        os.makedirs(agents_path, exist_ok=True)
    except OSError:
        return 0
    created = 0
    for name, desc, tools, prompt in DEFAULT_AGENTS:
        path = os.path.join(agents_path, f"{name}.md")
        if os.path.isfile(path):
            continue
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(_agent_md(name, desc, tools, prompt, model))
            created += 1
        except OSError:
            continue
    return created

def _pick_cheap_model(providers) -> tuple:
    """从所有 provider 中挑一个便宜快速的模型，返回 (provider, model)。"""
    # 1) 名字带 flash/lite/mini/turbo 等的优先
    for p in providers:
        for m in p.get("models") or []:
            mid = str(m.get("id") or m.get("name") or "").lower()
            if any(k in mid for k in CHEAP_MODEL_HINTS):
                return p["name"], str(m.get("id") or m.get("name"))
    # 2) 回退：第一个有模型的 provider 的第一个模型
    for p in providers:
        models = p.get("models") or []
        if models:
            return p["name"], str(models[0].get("id") or models[0].get("name"))
    return "", ""


def build_subagent_page(app: "PiManagerApp", page: ctk.CTkFrame) -> None:
    """子代理设置：主代理 / 子代理模型配置 + 默认开启开关。"""
    header(
        page,
        "子代理",
        "配置主代理与子代理分别使用的模型 · 支持一键批量应用到 agents 目录",
        actions=[("刷新", lambda: app.show_tab("subagent", force=True), "ghost")],
    )

    # Scrollable container for all content
    body = ctk.CTkScrollableFrame(
        page, fg_color=C["bg"], corner_radius=0,
        scrollbar_fg_color=C["bg"],
        scrollbar_button_color=C["line"],
        scrollbar_button_hover_color=C["accent"],
    )
    body.pack(fill="both", expand=True)

    defaults = app.settings.get_defaults()
    sub = app.settings.get_subagent_settings()
    enabled = bool(sub.get("enabled", False))
    main_provider = (sub.get("main_provider") or "").strip() or (defaults.get("defaultProvider") or "").strip()
    main_model = (sub.get("main_model") or "").strip() or (defaults.get("defaultModel") or "").strip()
    sub_provider = (sub.get("sub_provider") or "").strip()
    sub_model = (sub.get("sub_model") or "").strip()

    # ── 一键智能配置（傻瓜式主入口）──
    quick_card = Card(body, pad=18)
    quick_card.pack(fill="x", pady=(0, 18))

    quick_top = ctk.CTkFrame(quick_card.inner, fg_color="transparent")
    quick_top.pack(fill="x")
    ctk.CTkLabel(
        quick_top, text="⚡ 一键智能配置",
        font=ctk.CTkFont(size=16, weight="bold"), text_color=C["text"],
    ).pack(side="left")
    quick_status = ctk.CTkLabel(
        quick_top,
        font=ctk.CTkFont(size=12),
    )
    quick_status.pack(side="right")

    ctk.CTkLabel(
        quick_card.inner,
        text="选择主代理与子代理使用的模型（已按推荐预填，可直接点「一键配置」，也可自行修改），随后自动创建子代理并开启自动工作流。",
        font=ctk.CTkFont(size=12), text_color=C["muted"], anchor="w", justify="left",
        wraplength=900,
    ).pack(fill="x", pady=(6, 12))

    # 模型选择（预填推荐值，可手动改）
    sel_grid = ctk.CTkFrame(quick_card.inner, fg_color="transparent")
    sel_grid.pack(fill="x", pady=(0, 14))
    sel_grid.grid_columnconfigure(0, weight=1, uniform="qsel")
    sel_grid.grid_columnconfigure(1, weight=1, uniform="qsel")

    def _prov_opts() -> list:
        try:
            return [(p["name"], p["name"]) for p in app.api.list_providers()]
        except Exception:
            return []

    def _mod_opts(provider) -> list:
        try:
            return [(m["id"], m["id"]) for m in app.api.list_models(provider)]
        except Exception:
            return []

    prov_opts = _prov_opts()

    def _quick_sel_block(parent, col, title):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 10, 10 if col == 0 else 0))
        ctk.CTkLabel(
            box, text=title,
            font=ctk.CTkFont(size=12, weight="bold"), text_color=C["text"], anchor="w",
        ).pack(fill="x", pady=(0, 6))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x")
        # Model 下拉先建（provider on_change 回调引用它）
        model_sel = SoftSelect(
            row, options=[("", "暂无可选 Model")], value="", width=250,
            font=ctk.CTkFont(size=12),
        )
        model_sel.pack(side="left")
        prov_sel = SoftSelect(
            row, options=prov_opts or [("", "暂无可选 Provider")], value="", width=200,
            font=ctk.CTkFont(size=12),
            on_change=lambda p: model_sel.set_options(
                _mod_opts(p) or [("", "暂无可选 Model")], value=""
            ),
        )
        prov_sel.pack(side="left", padx=(0, 10))
        return box, prov_sel, model_sel

    _main_block, q_main_prov_sel, q_main_model_sel = _quick_sel_block(
        sel_grid, 0, "主代理模型（监工：负责验收 / 点评）",
    )
    _sub_block, q_sub_prov_sel, q_sub_model_sel = _quick_sel_block(
        sel_grid, 1, "子代理模型（工人：实际干活，建议选便宜快速的）",
    )

    # 预填默认值：主代理 = pi 当前默认；子代理 = 已存配置或推荐便宜模型
    # 注意：quick card 选择器用 _q_ 前缀，避免与高级配置区同名变量冲突
    try:
        prov_names = [o[0] for o in prov_opts]
        if main_provider not in prov_names and prov_names:
            main_provider = prov_names[0]
        q_main_prov_sel.set(main_provider or (prov_names[0] if prov_names else ""))
        q_main_model_sel.set_options(
            _mod_opts(q_main_prov_sel.get()) or [("", "暂无可选 Model")],
            value=main_model if main_model else "",
        )
        rec_p, rec_m = (sub_provider, sub_model) if (sub_provider and sub_model) else _pick_cheap_model(app.api.list_providers())
        if not rec_p or not rec_m:
            rec_p, rec_m = q_main_prov_sel.get(), q_main_model_sel.get()
        if rec_p not in prov_names and prov_names:
            rec_p = prov_names[0]
        q_sub_prov_sel.set(rec_p or (prov_names[0] if prov_names else ""))
        q_sub_model_sel.set_options(
            _mod_opts(q_sub_prov_sel.get()) or [("", "暂无可选 Model")],
            value=rec_m if rec_m else "",
        )
    except Exception:
        pass

    def _sub_agent_count() -> int:
        try:
            import os as _os
            ap = _os.path.join(app.paths.agent_dir, "agents")
            if not _os.path.isdir(ap):
                return 0
            return sum(1 for f in _os.listdir(ap) if f.lower().endswith(".md"))
        except Exception:
            return 0

    def _refresh_quick_status() -> None:
        try:
            st = app.settings.get_subagent_settings()
            d = app.settings.get_defaults()
            mp = (st.get("main_provider") or d.get("defaultProvider") or "").strip()
            mm = (st.get("main_model") or d.get("defaultModel") or "").strip()
            sp = (st.get("sub_provider") or "").strip()
            sm = (st.get("sub_model") or "").strip()
            n = _sub_agent_count()
            on = bool(st.get("enabled", False))
            if on and mp and mm and sp and sm:
                quick_status.configure(
                    text=f"✓ 已配置 · 主代理 {mp}/{mm} · 子代理 {sp}/{sm} · {n} 个子代理",
                    text_color=C["ok"],
                )
            else:
                quick_status.configure(text="未配置", text_color=C["muted"])
        except Exception:
            quick_status.configure(text="未配置", text_color=C["muted"])

    def _one_click_setup() -> None:
        """傻瓜式一键配置：用所选模型建 agent、开工作流。"""
        try:
            main_p = q_main_prov_sel.get()
            main_m = q_main_model_sel.get()
            sub_p = q_sub_prov_sel.get()
            sub_m = q_sub_model_sel.get()
            if not main_p or not main_m or not sub_p or not sub_m:
                app.toast("请完整选择主代理与子代理的 Provider 和 Model", "warn")
                return
            # 确保 agents 目录 + 默认子代理文件
            created = _ensure_default_agents(app.paths.agent_dir, f"{sub_p}/{sub_m}")
            # 应用 model 字段到所有 agent
            updated, failed = _update_agent_models(app.paths.agent_dir, sub_p, sub_m, True)
            # 持久化 + 开启开关 + 自动工作流
            app.settings.set_defaults(provider=main_p, model=main_m)
            app.settings.set_subagent_settings(
                enabled=True, main_provider=main_p, main_model=main_m,
                sub_provider=sub_p, sub_model=sub_m,
            )
            try:
                app.ctx.ensure_subagent_workflow(True)
            except Exception:
                pass
            app.toast(
                f"一键配置完成：主代理 {main_p}/{main_m} · 子代理 {sub_p}/{sub_m}"
                + (f"（新建 {created} 个子代理）" if created else ""),
                "ok",
            )
            app.show_tab("subagent", force=True)  # 重建页面显示最新状态
        except Exception as e:
            app.toast(f"一键配置失败：{e}", "error")

    quick_row = ctk.CTkFrame(quick_card.inner, fg_color="transparent")
    quick_row.pack(fill="x")
    SoftButton(
        quick_row, "⚡ 一键配置", _one_click_setup, kind="primary",
        height=44, width=200, font=ctk.CTkFont(size=14, weight="bold"),
    ).pack(side="left")
    ctk.CTkLabel(
        quick_row,
        text="也可以手动逐项配置（见下方「高级配置」）",
        font=ctk.CTkFont(size=11), text_color=C["faint"],
    ).pack(side="left", padx=(12, 0), pady=(0, 2))
    _refresh_quick_status()

    def _provider_options():
        try:
            return [(p["name"], p["name"]) for p in app.api.list_providers()]
        except Exception:
            return []

    def _model_options(provider):
        try:
            return [(m["id"], m["id"]) for m in app.api.list_models(provider)]
        except Exception:
            return []

    prov_opts = _provider_options()
    if not prov_opts:
        prov_opts = [("", "暂无可选 Provider")]

    def _field_label(parent, text):
        ctk.CTkLabel(
            parent, text=text, font=ctk.CTkFont(size=12), text_color=C["muted"],
        ).pack(side="left", padx=(0, 8))

    # ── 高级配置（可选，默认收起）──
    adv_row = ctk.CTkFrame(body, fg_color="transparent")
    adv_row.pack(fill="x", pady=(0, 10))
    adv_state = {"open": False}

    def _toggle_adv() -> None:
        adv_state["open"] = not adv_state["open"]
        try:
            if adv_state["open"]:
                # fill="x" (not expand): expand breaks CTkScrollableFrame layout
                cols.pack(fill="x")
                adv_btn.configure(text="▾ 收起高级配置")

            else:
                cols.pack_forget()
                adv_btn.configure(text="▸ 展开高级配置（可选）")

        except Exception:
            pass

    adv_btn = SoftButton(
        adv_row, "▸ 展开高级配置（可选）", _toggle_adv, kind="ghost", compact=True,
    )
    adv_btn.pack(side="left")
    ctk.CTkLabel(
        adv_row,
        text="需要手动指定具体模型、调整网络重试或自定义 Agent 时再展开",
        font=ctk.CTkFont(size=11), text_color=C["faint"],
    ).pack(side="left", padx=(10, 0))

    # ── 主代理模型 ──
    # 两列布局：左列（主代理/默认开启/重试）+ 右列（子代理/工作流/自定义Agent）
    cols = ctk.CTkFrame(body, fg_color="transparent")
    cols.grid_columnconfigure(0, weight=1, uniform="subcol")
    cols.grid_columnconfigure(1, weight=1, uniform="subcol")
    col_left = ctk.CTkFrame(cols, fg_color="transparent")
    col_left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    col_right = ctk.CTkFrame(cols, fg_color="transparent")
    col_right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

    main_card = Card(col_left, pad=18)
    main_card.pack(fill="x", pady=(0, 18))

    ctk.CTkLabel(
        main_card.inner, text="主代理模型",
        font=ctk.CTkFont(size=15, weight="bold"), text_color=C["text"],
    ).pack(anchor="w")
    main_cur_lbl = ctk.CTkLabel(
        main_card.inner,
        text=f"当前配置：{main_provider or '—'} / {main_model or '—'}",
        font=ctk.CTkFont(size=12), text_color=C["muted"],
    )
    main_cur_lbl.pack(anchor="w", pady=(4, 12))

    main_row = ctk.CTkFrame(main_card.inner, fg_color="transparent")
    main_row.pack(fill="x")

    prov_box = ctk.CTkFrame(main_row, fg_color="transparent")
    prov_box.pack(side="left")
    _field_label(prov_box, "Provider")

    model_box = ctk.CTkFrame(main_row, fg_color="transparent")
    model_box.pack(side="left", padx=(16, 0))
    _field_label(model_box, "Model")

    # Model 下拉先建（provider on_change 回调里引用它；初始化 set() 不触发回调）
    main_model_sel = SoftSelect(
        model_box, options=_model_options(main_provider) or [("", "暂无可选 Model")],
        value=main_model, width=240,
    )
    main_model_sel.pack(side="left")

    def _on_main_provider_change(provider):
        cur = main_model if provider == main_provider else ""
        main_model_sel.set_options(_model_options(provider), value=cur)

    main_provider_sel = SoftSelect(
        prov_box, options=prov_opts, value=main_provider,
        on_change=_on_main_provider_change, width=220,
    )
    main_provider_sel.pack(side="left")

    def _save_main():
        provider = main_provider_sel.get()
        model = main_model_sel.get()
        if not provider or not model:
            app.toast("请先选择主代理的 Provider 和 Model", "warn")
            return
        try:
            app.settings.set_defaults(provider=provider, model=model)
            app.settings.set_subagent_settings(main_provider=provider, main_model=model)
            main_cur_lbl.configure(text=f"当前配置：{provider} / {model}")
            app.toast(f"主代理模型已保存：{provider} / {model}", "ok")
        except Exception as e:
            app.toast(f"保存失败：{e}", "error")

    SoftButton(main_row, "保存主代理", _save_main, kind="primary", compact=True).pack(side="left", padx=(16, 0))
    ctk.CTkLabel(
        main_card.inner,
        text="保存后写入 settings.json 的 defaultProvider / defaultModel，pi 将使用该模型运行主代理",
        font=ctk.CTkFont(size=11), text_color=C["faint"],
    ).pack(anchor="w", pady=(10, 0))

    # ── 子代理模型 ──
    sub_card = Card(col_right, pad=18)
    sub_card.pack(fill="x", pady=(0, 18))

    ctk.CTkLabel(
        sub_card.inner, text="子代理模型",
        font=ctk.CTkFont(size=15, weight="bold"), text_color=C["text"],
    ).pack(anchor="w")
    sub_cur_lbl = ctk.CTkLabel(
        sub_card.inner,
        text=f"当前配置：{sub_provider or '—'} / {sub_model or '—'}",
        font=ctk.CTkFont(size=12), text_color=C["muted"],
    )
    sub_cur_lbl.pack(anchor="w", pady=(4, 12))

    sub_row = ctk.CTkFrame(sub_card.inner, fg_color="transparent")
    sub_row.pack(fill="x")

    sub_prov_box = ctk.CTkFrame(sub_row, fg_color="transparent")
    sub_prov_box.pack(side="left")
    _field_label(sub_prov_box, "Provider")

    sub_model_box = ctk.CTkFrame(sub_row, fg_color="transparent")
    sub_model_box.pack(side="left", padx=(16, 0))
    _field_label(sub_model_box, "Model")

    sub_model_sel = SoftSelect(
        sub_model_box, options=_model_options(sub_provider) or [("", "暂无可选 Model")],
        value=sub_model, width=240,
    )
    sub_model_sel.pack(side="left")

    def _on_sub_provider_change(provider):
        cur = sub_model if provider == sub_provider else ""
        sub_model_sel.set_options(_model_options(provider), value=cur)

    sub_provider_sel = SoftSelect(
        sub_prov_box, options=prov_opts, value=sub_provider,
        on_change=_on_sub_provider_change, width=220,
    )
    sub_provider_sel.pack(side="left")

    def _apply_sub():
        """应用到子代理：按当前开关状态写/删 model 字段，并持久化选择。"""
        provider = sub_provider_sel.get()
        model = sub_model_sel.get()
        if not provider or not model:
            app.toast("请先选择子代理的 Provider 和 Model", "warn")
            return
        try:
            is_on = bool(switch.get())
            updated, failed = _update_agent_models(app.paths.agent_dir, provider, model, is_on)
            app.settings.set_subagent_settings(
                enabled=is_on, sub_provider=provider, sub_model=model,
            )
            sub_cur_lbl.configure(text=f"当前配置：{provider} / {model}")
            if is_on:
                msg = f"已应用：{updated} 个子代理使用指定模型"
                if failed:
                    msg += f"（{failed} 个失败）"
                app.toast(msg, "ok" if not failed else "warn")
            else:
                app.toast(f"已应用：{updated} 个子代理将继承主代理模型", "ok" if not failed else "warn")
        except Exception as e:
            app.toast(f"应用失败：{e}", "error")

    SoftButton(sub_row, "应用到子代理", _apply_sub, kind="primary", compact=True).pack(side="left", padx=(16, 0))
    ctk.CTkLabel(
        sub_card.inner,
        text="批量更新 ~/.pi/agent/agents/*.md 的 model 字段（格式 provider/model），保留其他字段与正文",
        font=ctk.CTkFont(size=11), text_color=C["faint"],
    ).pack(anchor="w", pady=(10, 0))

    # ── 默认开启 ──
    toggle_card = Card(col_left, pad=18)
    toggle_card.pack(fill="x")

    ctk.CTkLabel(
        toggle_card.inner, text="默认开启",
        font=ctk.CTkFont(size=15, weight="bold"), text_color=C["text"],
    ).pack(anchor="w")

    def _on_toggle():
        """开关：开=写 model 字段并持久化；关=删 model 字段并持久化。"""
        is_on = bool(switch.get())
        provider = sub_provider_sel.get()
        model = sub_model_sel.get()
        if is_on and (not provider or not model):
            switch.deselect()
            app.toast("请先选择子代理的 Provider 和 Model", "warn")
            return
        try:
            updated, failed = _update_agent_models(app.paths.agent_dir, provider, model, is_on)
            app.settings.set_subagent_settings(
                enabled=is_on, sub_provider=provider, sub_model=model,
            )
            # 开启时同步注入自动工作流指令到 APPEND_SYSTEM.md
            if is_on:
                try:
                    app.ctx.ensure_subagent_workflow(True)
                except Exception:
                    pass
            if is_on:
                msg = f"已开启：{updated} 个子代理使用指定模型"
                if failed:
                    msg += f"（{failed} 个失败）"
                app.toast(msg, "ok" if not failed else "warn")
            else:
                app.toast("已关闭：子代理将继承主代理模型", "ok")
        except Exception as e:
            app.toast(f"操作失败：{e}", "error")
            if is_on:
                switch.deselect()
            else:
                switch.select()

    switch = ctk.CTkSwitch(
        toggle_card.inner,
        text="子代理默认使用上方指定的模型",
        command=_on_toggle,
        progress_color=C["accent"],
        font=ctk.CTkFont(size=13),
        text_color=C["text"],
    )
    switch.pack(anchor="w", pady=(10, 0))
    if enabled:
        switch.select()

    ctk.CTkLabel(
        toggle_card.inner,
        text="开启：agent 文件写入 model 字段，子代理使用指定模型 · 关闭：删除 model 字段，子代理继承主代理模型",
        font=ctk.CTkFont(size=11), text_color=C["faint"],
    ).pack(anchor="w", pady=(10, 0))

    # ── 自动执行工作流 ──
    wf_card = Card(col_right, pad=18)
    wf_card.pack(fill="x", pady=(18, 0))

    ctk.CTkLabel(
        wf_card.inner, text="自动执行子代理工作流",
        font=ctk.CTkFont(size=15, weight="bold"), text_color=C["text"],
    ).pack(anchor="w")

    # 检查 APPEND_SYSTEM.md 当前是否已含工作流指令
    wf_active = False
    try:
        wf_content = app.ctx.read_file("APPEND_SYSTEM.md")
        wf_active = app.ctx.SUBAGENT_WORKFLOW_START in wf_content
    except Exception:
        pass

    def _on_workflow_toggle():
        """开关：开=注入工作流指令到 APPEND_SYSTEM.md；关=移除。"""
        is_on = bool(wf_switch.get())
        try:
            app.ctx.ensure_subagent_workflow(is_on)
            if is_on:
                app.toast("已开启：主代理将自动用子代理干活 + 审查 + 验收", "ok")
            else:
                app.toast("已关闭：不再自动派发子代理（保留其他全局指令）", "ok")
        except Exception as e:
            app.toast(f"操作失败：{e}", "error")
            if is_on:
                wf_switch.deselect()
            else:
                wf_switch.select()

    wf_switch = ctk.CTkSwitch(
        wf_card.inner,
        text="主代理默认执行：worker 实现 → reviewer 审查 → 主代理验收",
        command=_on_workflow_toggle,
        progress_color=C["accent"],
        font=ctk.CTkFont(size=13),
        text_color=C["text"],
    )
    wf_switch.pack(anchor="w", pady=(10, 0))
    if wf_active:
        wf_switch.select()

    ctk.CTkLabel(
        wf_card.inner,
        text="开启后写入 ~/.pi/agent/APPEND_SYSTEM.md，之后在 pi 中直接说人话，主代理会自动派发子代理干活并审查验收，无需每次手动说明",
        font=ctk.CTkFont(size=11), text_color=C["faint"],
    ).pack(anchor="w", pady=(10, 0))

    # ── 网络重试 ──
    retry_card = Card(col_left, pad=18)
    retry_card.pack(fill="x", pady=(18, 0))
    ctk.CTkLabel(
        retry_card.inner, text="网络重试",
        font=ctk.CTkFont(size=15, weight="bold"), text_color=C["text"],
    ).pack(anchor="w")
    ctk.CTkLabel(
        retry_card.inner,
        text="网络波动 / 瞬时错误时自动重试请求，采用指数退避（每次失败等待时间翻倍），减少偶发网络问题导致的请求失败。",
        font=ctk.CTkFont(size=12), text_color=C["muted"], anchor="w", justify="left",
        wraplength=560,
    ).pack(fill="x", pady=(4, 8))
    retry = app.ctx.get_retry()
    retry_enabled = ctk.CTkCheckBox(
        retry_card.inner, text="启用网络重试",
        font=ctk.CTkFont(size=12), text_color=C["text"],
        fg_color=C["accent"], hover_color=C["accent_h"],
    )
    retry_enabled.pack(anchor="w")
    if retry.get("enabled", True):
        retry_enabled.select()
    fields = ctk.CTkFrame(retry_card.inner, fg_color="transparent")
    fields.pack(fill="x", pady=(8, 0))
    fields.grid_columnconfigure(0, weight=1, uniform="retry")
    fields.grid_columnconfigure(1, weight=1, uniform="retry")

    def num_field(parent, r, c, label, value, ph):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=r, column=c, sticky="ew", padx=(0 if c == 0 else 8, 0 if c == 1 else 8))
        ctk.CTkLabel(box, text=label, font=ctk.CTkFont(size=11), text_color=C["muted"], anchor="w").pack(fill="x", pady=(0, 4))
        e = ctk.CTkEntry(
            box, placeholder_text=ph, fg_color=C["bg_elev"], text_color=C["text"],
            corner_radius=8, border_width=1, border_color=C["line"], height=34,
        )
        e.pack(fill="x")
        e.insert(0, str(value))
        return e

    retry_max = num_field(fields, 0, 0, "maxRetries（最大重试次数）", retry.get("maxRetries", 3), "3")
    retry_delay = num_field(fields, 0, 1, "baseDelayMs（基础退避延迟，毫秒）", retry.get("baseDelayMs", 2000), "2000")
    retry_cur_lbl = ctk.CTkLabel(
        retry_card.inner,
        text=f"当前配置：enabled={retry.get('enabled', True)} · maxRetries={retry.get('maxRetries', 3)} · baseDelayMs={retry.get('baseDelayMs', 2000)}ms",
        font=ctk.CTkFont(size=12), text_color=C["muted"],
    )
    retry_cur_lbl.pack(anchor="w", pady=(8, 0))

    def _save_retry():
        try:
            max_retries = int((retry_max.get() or "3").strip())
            base_delay_ms = int((retry_delay.get() or "2000").strip())
        except ValueError:
            app.toast("重试次数与延迟请填写整数", "warn")
            return
        try:
            app.ctx.set_retry(
                enabled=bool(retry_enabled.get()),
                max_retries=max_retries,
                base_delay_ms=base_delay_ms,
            )
            cur = app.ctx.get_retry()
            retry_cur_lbl.configure(text=f"当前配置：enabled={cur['enabled']} · maxRetries={cur['maxRetries']} · baseDelayMs={cur['baseDelayMs']}ms")
            # 回填钳制后的值，避免输入框与实际值不一致
            retry_max.delete(0, "end")
            retry_max.insert(0, str(cur["maxRetries"]))
            retry_delay.delete(0, "end")
            retry_delay.insert(0, str(cur["baseDelayMs"]))
            app.toast("网络重试设置已保存", "ok")
        except Exception as e:
            app.toast(f"保存失败：{e}", "error")
    SoftButton(retry_card.inner, "保存重试设置", _save_retry, kind="primary", compact=True).pack(anchor="w", pady=(12, 0))

    # ── 自定义 Agent ──
    agent_card = Card(col_right, pad=18)
    agent_card.pack(fill="x", pady=(18, 0))

    ctk.CTkLabel(
        agent_card.inner, text="自定义 Agent",
        font=ctk.CTkFont(size=15, weight="bold"), text_color=C["text"],
    ).pack(anchor="w")
    ctk.CTkLabel(
        agent_card.inner,
        text="在 ~/.pi/agent/agents/ 创建自定义子代理（YAML frontmatter：name / description / model / tools）",
        font=ctk.CTkFont(size=12), text_color=C["muted"],
    ).pack(anchor="w", pady=(4, 12))

    form = ctk.CTkFrame(agent_card.inner, fg_color="transparent")
    form.pack(fill="x")
    form.grid_columnconfigure(0, weight=1, uniform="agent_form")
    form.grid_columnconfigure(1, weight=1, uniform="agent_form")

    def _agent_field(parent, label, placeholder, height=36):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        ctk.CTkLabel(box, text=label, font=ctk.CTkFont(size=11), text_color=C["muted"], anchor="w").pack(fill="x", pady=(0, 4))
        e = ctk.CTkEntry(
            box, placeholder_text=placeholder, fg_color=C["bg_elev"], text_color=C["text"],
            corner_radius=8, border_width=1, border_color=C["line"], height=height,
        )
        e.pack(fill="x")
        return box, e

    name_box, app.agent_name_entry = _agent_field(form, "名称（用于创建 <名称>.md）", "例如：planner")
    name_box.grid(row=0, column=0, sticky="ew", padx=(0, 8))
    desc_box, app.agent_desc_entry = _agent_field(form, "描述", "例如：方案规划子代理")
    desc_box.grid(row=0, column=1, sticky="ew", padx=(8, 0))

    # ── 工具选择 ──
    tool_box = ctk.CTkFrame(agent_card.inner, fg_color="transparent")
    tool_box.pack(fill="x", pady=(10, 0))
    ctk.CTkLabel(tool_box, text="工具", font=ctk.CTkFont(size=11), text_color=C["muted"]).pack(anchor="w", pady=(0, 4))
    app._agent_tool_vars = {}
    TOOL_NAMES = ["read", "grep", "find", "ls", "bash", "write", "replace"]
    tool_row = ctk.CTkFrame(tool_box, fg_color="transparent")
    tool_row.pack(fill="x")
    for t in TOOL_NAMES:
        var = ctk.BooleanVar(value=True)
        app._agent_tool_vars[t] = var
        ctk.CTkCheckBox(
            tool_row, text=t, variable=var, font=ctk.CTkFont(size=12), text_color=C["text"],
            fg_color=C["accent"], hover_color=C["accent_h"],
        ).pack(side="left", padx=(0, 14))

    # ── 模型选择（复用子代理模型下拉逻辑）──
    model_row = ctk.CTkFrame(agent_card.inner, fg_color="transparent")
    model_row.pack(fill="x", pady=(10, 0))
    ag_prov_box = ctk.CTkFrame(model_row, fg_color="transparent")
    ag_prov_box.pack(side="left")
    _field_label(ag_prov_box, "Provider")
    ag_model_box = ctk.CTkFrame(model_row, fg_color="transparent")
    ag_model_box.pack(side="left", padx=(16, 0))
    _field_label(ag_model_box, "Model")

    ag_default_provider = sub_provider or main_provider
    ag_default_model = sub_model or main_model
    agent_model_sel = SoftSelect(
        ag_model_box, options=_model_options(ag_default_provider) or [("", "暂无可选 Model")],
        value=ag_default_model, width=240,
    )
    agent_model_sel.pack(side="left")

    def _on_agent_provider_change(provider):
        agent_model_sel.set_options(_model_options(provider), value="")

    agent_provider_sel = SoftSelect(
        ag_prov_box, options=prov_opts, value=ag_default_provider,
        on_change=_on_agent_provider_change, width=220,
    )
    agent_provider_sel.pack(side="left")

    def _create_agent():
        name = app.agent_name_entry.get().strip()
        if not name:
            app.toast("请输入 Agent 名称", "warn")
            return
        safe = re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "-", name).strip("-")
        if not safe:
            app.toast("Agent 名称包含非法字符", "warn")
            return
        desc = app.agent_desc_entry.get().strip()
        provider = agent_provider_sel.get()
        model = agent_model_sel.get()
        tools = [t for t, v in app._agent_tool_vars.items() if v.get()]
        if not tools:
            tools = TOOL_NAMES[:]
        fm = [f"name: {safe}"]
        if desc:
            fm.append(f"description: {desc}")
        if provider and model:
            fm.append(f"model: {provider}/{model}")
        fm.append(f"tools: {', '.join(tools)}")
        body = f"你是「{safe}」子代理。\n"
        if desc:
            body += f"{desc}\n"
        content = "---\n" + "\n".join(fm) + "\n---\n\n" + body + "\n请严格遵守用户指示完成任务，使用可用工具高效执行。\n"
        path = os.path.join(_agents_dir(app), safe + ".md")
        if os.path.isfile(path):
            if not confirm_dialog(app, "覆盖确认", f"Agent 文件已存在：\n{safe}.md\n确定覆盖？"):
                return
        try:
            os.makedirs(_agents_dir(app), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            app.toast(f"已创建 Agent：{safe}", "ok")
            app.agent_name_entry.delete(0, "end")
            app.agent_desc_entry.delete(0, "end")
            _refresh_agent_list()
        except Exception as e:
            app.toast(f"创建失败：{e}", "error")

    SoftButton(agent_card.inner, "创建 Agent", _create_agent, kind="primary", compact=True).pack(anchor="w", pady=(12, 0))

    # ── 已有 Agent 列表 ──
    agent_list_card = Card(body, pad=12)
    agent_list_card.pack(fill="x", pady=(14, 0))
    al_head = ctk.CTkFrame(agent_list_card.inner, fg_color="transparent")
    al_head.pack(fill="x")
    ctk.CTkLabel(
        al_head, text="已有 Agent", font=ctk.CTkFont(size=13, weight="bold"), text_color=C["text"],
    ).pack(side="left")
    ctk.CTkLabel(
        al_head, text=f"目录：{_agents_dir(app)}", font=ctk.CTkFont(size=11), text_color=C["faint"],
    ).pack(side="left", padx=(10, 0))
    SoftButton(al_head, "刷新", lambda: _refresh_agent_list(), kind="ghost", compact=True).pack(side="right")

    app.agents_table = DataTable(
        agent_list_card.inner,
        columns=["名称", "描述", "模型", "工具"],
        col_weights=[2, 4, 3, 3],
        min_widths=[120, 220, 200, 200],
        on_select=lambda row: setattr(app, "_selected_agent", (row.get("payload") or {}).get("path") or ""),
        row_h=36,
    )
    app.agents_table.pack(fill="x", pady=(8, 0))

    def _refresh_agent_list():
        rows = []
        adir = _agents_dir(app)
        if os.path.isdir(adir):
            for fn in sorted(os.listdir(adir)):
                if not fn.lower().endswith(".md"):
                    continue
                p = os.path.join(adir, fn)
                try:
                    with open(p, "r", encoding="utf-8", errors="replace") as f:
                        text = f.read()
                    meta = _parse_agent_md(text)
                except Exception:
                    meta = {}
                rows.append({
                    "values": [
                        meta.get("name") or os.path.splitext(fn)[0],
                        meta.get("description") or "—",
                        meta.get("model") or "—",
                        ", ".join(meta.get("tools") or []) or "—",
                    ],
                    "payload": {"path": p, "name": os.path.splitext(fn)[0]},
                })
        try:
            if app.agents_table.winfo_exists():
                app.agents_table.set_rows(rows)
        except Exception:
            pass

    def _delete_agent():
        sel = app.agents_table.get_selected()
        if not sel:
            app.toast("请先选择要删除的 Agent", "warn")
            return
        payload = sel.get("payload") or {}
        name = payload.get("name") or ""
        if not confirm_dialog(app, "确认删除", f"确定删除 Agent「{name}」？\n删除后无法恢复。"):
            return
        try:
            os.remove(payload.get("path"))
            app.toast(f"已删除 Agent：{name}", "ok")
            _refresh_agent_list()
        except Exception as e:
            app.toast(f"删除失败：{e}", "error")

    al_act = ctk.CTkFrame(agent_list_card.inner, fg_color="transparent")
    al_act.pack(fill="x", pady=(8, 0))
    SoftButton(al_act, "删除所选", _delete_agent, kind="danger", compact=True).pack(side="right")

    _refresh_agent_list()

# ──────────────────────────────────────────────
#  Settings Page
# ──────────────────────────────────────────────
def build_settings_page(app: "PiManagerApp", page: ctk.CTkFrame) -> None:
    """全局设置：思考、启动、网络、Shell 与模型循环，保存后写入 settings.json。"""
    data = app.settings.data

    def _refresh():
        try:
            app.settings.reload()
            app.show_tab("settings", force=True)
        except Exception as e:
            app.toast(f"刷新失败：{e}", "error")

    header(
        page,
        "设置",
        "全局偏好：智能行为、启动与编辑器、网络、Shell 与终端、会话与模型循环，保存后写入 settings.json",
        actions=[("刷新", _refresh, "ghost")],
    )

    # Scrollable container (防止内容超出窗口)
    body = ctk.CTkScrollableFrame(
        page, fg_color=C["bg"], corner_radius=0,
        scrollbar_fg_color=C["bg"],
        scrollbar_button_color=C["line"],
        scrollbar_button_hover_color=C["accent"],
    )
    body.pack(fill="both", expand=True)

    # ── 通用控件助手 ──
    def _field(parent, label, value="", placeholder="", height=34):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(
            box, text=label, font=ctk.CTkFont(size=11), text_color=C["muted"], anchor="w",
        ).pack(fill="x", pady=(0, 4))
        e = ctk.CTkEntry(
            box, placeholder_text=placeholder, fg_color=C["bg_elev"], text_color=C["text"],
            corner_radius=8, border_width=1, border_color=C["line"], height=height,
        )
        e.pack(fill="x")
        if value not in (None, ""):
            e.insert(0, str(value))
        return e

    def _select(parent, label, options, value):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(
            box, text=label, font=ctk.CTkFont(size=11), text_color=C["muted"], anchor="w",
        ).pack(fill="x", pady=(0, 4))
        s = SoftSelect(box, options=options, value=value)
        s.pack(fill="x")
        return s

    def _checkbox(parent, text, is_on):
        cb = ctk.CTkCheckBox(
            parent, text=text, font=ctk.CTkFont(size=12), text_color=C["text"],
            fg_color=C["accent"], hover_color=C["accent_h"],
        )
        cb.pack(anchor="w", pady=(10, 0))
        if is_on:
            cb.select()
        return cb

    def _card_desc(card, text):
        ctk.CTkLabel(
            card.inner, text=text, font=ctk.CTkFont(size=12), text_color=C["muted"],
            anchor="w", justify="left", wraplength=640,
        ).pack(fill="x", pady=(4, 0))

    def _card_title(card, title):
        ctk.CTkLabel(
            card.inner, text=title, font=ctk.CTkFont(size=15, weight="bold"),
            text_color=C["text"],
        ).pack(anchor="w")

    def _card_save(card, text, cmd):
        SoftButton(card.inner, text, cmd, kind="primary", compact=True).pack(anchor="w", pady=(14, 0))

    THINK_OPTS = [
        ("off", "off（关闭）"), ("minimal", "minimal（极简）"), ("low", "low（低）"),
        ("medium", "medium（中）"), ("high", "high（高）"), ("xhigh", "xhigh（极高）"), ("max", "max（最大）"),
    ]
    TRUST_OPTS = [("ask", "ask（询问）"), ("always", "always（始终信任）"), ("never", "never（从不）")]

    # ── 卡片 1：智能行为 ──
    # 两列布局：左列（智能/会话）+ 右列（启动/Shell）
    cols = ctk.CTkFrame(body, fg_color="transparent")
    cols.pack(fill="x")
    cols.grid_columnconfigure(0, weight=1, uniform="setcol")
    cols.grid_columnconfigure(1, weight=1, uniform="setcol")
    col_left = ctk.CTkFrame(cols, fg_color="transparent")
    col_left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    col_right = ctk.CTkFrame(cols, fg_color="transparent")
    col_right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

    card1 = Card(col_left, pad=18)
    card1.pack(fill="x", pady=(0, 18))
    _card_title(card1, "智能行为")
    _card_desc(card1, "默认思考级别、思考块显示、缓存未命中提示，以及各级别的思考 token 预算。")
    tl_sel = _select(card1.inner, "默认思考级别 defaultThinkingLevel", THINK_OPTS, data.get("defaultThinkingLevel") or "medium")
    hide_think_cb = _checkbox(card1.inner, "隐藏思考块（hideThinkingBlock）", bool(data.get("hideThinkingBlock", False)))
    cache_cb = _checkbox(card1.inner, "缓存未命中提示（showCacheMissNotices）", bool(data.get("showCacheMissNotices", False)))
    budgets = data.get("thinkingBudgets") or {}
    budgets_txt = json.dumps(budgets, ensure_ascii=False) if isinstance(budgets, dict) and budgets else ""
    budgets_entry = _field(
        card1.inner, "思考预算 thinkingBudgets（JSON 对象）", budgets_txt,
        placeholder='{"minimal":1024,"low":4096,"medium":10240,"high":32768}',
    )

    def _save_smart():
        try:
            raw = budgets_entry.get().strip()
            budgets_val = {}
            if raw:
                parsed = json.loads(raw)
                if not isinstance(parsed, dict):
                    raise ValueError("思考预算需为 JSON 对象")
                budgets_val = parsed
            app.settings.data["defaultThinkingLevel"] = tl_sel.get()
            app.settings.data["hideThinkingBlock"] = bool(hide_think_cb.get())
            app.settings.data["showCacheMissNotices"] = bool(cache_cb.get())
            app.settings.data["thinkingBudgets"] = budgets_val
            app.settings.save()
            app.toast("智能行为设置已保存", "ok")
        except Exception as e:
            app.toast(f"保存失败：{e}", "error")
    _card_save(card1, "保存智能行为", _save_smart)

    # ── 卡片 2：启动与编辑器 ──
    card2 = Card(col_right, pad=18)
    card2.pack(fill="x", pady=(0, 18))
    _card_title(card2, "启动与编辑器")
    _card_desc(card2, "外部编辑器命令、静默启动、项目信任策略与安装遥测开关。")
    ext_entry = _field(card2.inner, "外部编辑器 externalEditor", data.get("externalEditor", ""), placeholder="code --wait")
    quiet_cb = _checkbox(card2.inner, "静默启动（quietStartup）", bool(data.get("quietStartup", False)))
    trust_sel = _select(card2.inner, "项目信任策略 defaultProjectTrust", TRUST_OPTS, data.get("defaultProjectTrust") or "ask")
    telemetry_cb = _checkbox(card2.inner, "启动遥测（enableInstallTelemetry）", bool(data.get("enableInstallTelemetry", True)))

    def _save_startup():
        try:
            app.settings.data["externalEditor"] = ext_entry.get().strip()
            app.settings.data["quietStartup"] = bool(quiet_cb.get())
            app.settings.data["defaultProjectTrust"] = trust_sel.get()
            app.settings.data["enableInstallTelemetry"] = bool(telemetry_cb.get())
            app.settings.save()
            app.toast("启动与编辑器设置已保存", "ok")
        except Exception as e:
            app.toast(f"保存失败：{e}", "error")
    _card_save(card2, "保存启动与编辑器", _save_startup)

    # ── 卡片 4：Shell 与终端 ──
    card4 = Card(col_right, pad=18)
    card4.pack(fill="x", pady=(18, 0))
    _card_title(card4, "Shell 与终端")
    _card_desc(card4, "自定义 shell、命令前缀、npm 命令，以及终端内图片显示与宽度。")
    shell_path_entry = _field(card4.inner, "自定义 shell shellPath", data.get("shellPath", ""), placeholder="例如 C:\\cygwin64\\bin\\bash.exe")
    prefix_entry = _field(card4.inner, "命令前缀 shellCommandPrefix", data.get("shellCommandPrefix", ""), placeholder="shopt -s expand_aliases")
    npm = data.get("npmCommand") or []
    npm_txt = json.dumps(npm, ensure_ascii=False) if isinstance(npm, list) and npm else ""
    npm_entry = _field(
        card4.inner, "npm 命令 npmCommand（JSON 数组）", npm_txt,
        placeholder='["mise","exec","node@20","--","npm"]',
    )
    term = data.get("terminal") or {}
    if not isinstance(term, dict):
        term = {}
    show_img_cb = _checkbox(card4.inner, "终端显示图片（terminal.showImages）", bool(term.get("showImages", True)))
    img_width_entry = _field(card4.inner, "图片宽度 terminal.imageWidthCells（格）", term.get("imageWidthCells", ""), placeholder="60")

    def _save_shell():
        try:
            raw_cmd = npm_entry.get().strip()
            cmd_val = []
            if raw_cmd:
                parsed = json.loads(raw_cmd)
                if not isinstance(parsed, list):
                    raise ValueError("npm 命令需为 JSON 数组")
                cmd_val = [str(x) for x in parsed]
            raw_w = img_width_entry.get().strip()
            width_cells = int(raw_w) if raw_w else 0
            if width_cells < 0:
                raise ValueError("图片宽度不能为负数")
            term_new = dict(term)
            term_new["showImages"] = bool(show_img_cb.get())
            term_new["imageWidthCells"] = width_cells
            app.settings.data["shellPath"] = shell_path_entry.get().strip()
            app.settings.data["shellCommandPrefix"] = prefix_entry.get().strip()
            app.settings.data["npmCommand"] = cmd_val
            app.settings.data["terminal"] = term_new
            app.settings.save()
            app.toast("Shell 与终端设置已保存", "ok")
        except ValueError as e:
            app.toast(f"保存失败：{e}", "warn")
        except Exception as e:
            app.toast(f"保存失败：{e}", "error")
    _card_save(card4, "保存 Shell 与终端", _save_shell)

    # ── 卡片 5：会话与模型循环 ──
    card5 = Card(col_left, pad=18)
    card5.pack(fill="x", pady=(18, 0))
    _card_title(card5, "会话与模型循环")
    _card_desc(card5, "会话存储目录，以及 Ctrl+P 模型循环的可用模型模式。")
    session_dir_entry = _field(card5.inner, "会话目录 sessionDir", data.get("sessionDir", ""), placeholder=".pi/sessions")
    models = data.get("enabledModels") or []
    models_txt = ",".join(str(x) for x in models) if isinstance(models, list) else ""
    models_entry = _field(card5.inner, "Ctrl+P 模型循环 enabledModels（逗号分隔）", models_txt, placeholder="claude-*,gpt-4o")

    def _save_models():
        try:
            patterns = [p.strip() for p in models_entry.get().split(",") if p.strip()]
            app.settings.data["sessionDir"] = session_dir_entry.get().strip()
            app.settings.data["enabledModels"] = patterns
            app.settings.save()
            app.toast("会话与模型循环设置已保存", "ok")
        except Exception as e:
            app.toast(f"保存失败：{e}", "error")
    _card_save(card5, "保存会话与模型循环", _save_models)
