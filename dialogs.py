#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modal dialogs for pi Manager — CustomTkinter version"""

from __future__ import annotations

import json
import threading
import tkinter as tk
from typing import Any, Callable, Dict, List, Optional

import customtkinter as ctk

from api_manager import API_TYPES, APIConfig
from extension_manager import SettingsManager
from ui_theme import (
    C,
    Card,
    DataTable,
    SoftButton,
    SoftEntry,
    SoftSelect,
    alert_dialog,
    confirm_dialog,
    font,
    multi_select_models_dialog,
)


class SoftModal(ctk.CTkToplevel):
    """Modern centered modal dialog"""

    def __init__(
        self,
        master,
        title: str,
        width: int = 980,
        height: int = 680,
        on_close: Optional[Callable[[], None]] = None,
    ):
        super().__init__(master)
        self.master_app = master
        self.on_close_cb = on_close
        self.result = None
        self._closed = False
        
        self.transient(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.resizable(False, False)
        
        # Center on screen
        sw = master.winfo_screenwidth()
        sh = master.winfo_screenheight()
        x = max((sw - width) // 2, 0)
        y = max((sh - height) // 2, 0)
        self.geometry(f"{width}x{height}+{x}+{y}")
        
        # Main card
        self.card = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=16)
        self.card.pack(fill="both", expand=True, padx=2, pady=2)
        
        # Title bar
        self.titlebar = ctk.CTkFrame(
            self.card, fg_color=C["card"], corner_radius=12, height=48,
            border_width=1, border_color=C["line"]
        )
        self.titlebar.pack(fill="x")
        self.titlebar.pack_propagate(False)

        # Title
        ctk.CTkLabel(
            self.titlebar,
            text=title,
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=C["text"],
        ).pack(side="left", padx=20)

        # Close button
        close_btn = ctk.CTkButton(
            self.titlebar,
            text="×",
            width=40,
            height=40,
            corner_radius=8,
            fg_color="transparent",
            hover_color=C["danger_bg"],
            text_color=C["danger"],
            font=ctk.CTkFont(size=18, weight="bold"),
            command=self._close,
        )
        close_btn.pack(side="right", padx=6, pady=4)

        # Separator
        ctk.CTkFrame(self.card, fg_color=C["line"], height=1).pack(fill="x")

        # Body
        self.body = ctk.CTkFrame(self.card, fg_color=C["bg"])
        self.body.pack(fill="both", expand=True, padx=20, pady=18)
        # Make draggable
        self._ox = 0
        self._oy = 0
        
        def start(e):
            self._ox = e.x_root - self.winfo_x()
            self._oy = e.y_root - self.winfo_y()
        
        def move(e):
            self.geometry(f"+{e.x_root - self._ox}+{e.y_root - self._oy}")
        
        self.titlebar.bind("<Button-1>", start)
        self.titlebar.bind("<B1-Motion>", move)
        
        # Bind Escape
        self.bind("<Escape>", lambda e: self._close())
        self.protocol("WM_DELETE_WINDOW", self._close)
        
        # Focus + 保持置顶
        # 根因：transient + overrideredirect 的窗口一旦失去焦点，会被 Windows
        # 沉到父窗口后面；用户「切出去复制再切回来」时输入框其实并未获得焦点，
        # 表现为输入框无法输入任何内容。这里始终保持置顶，并在重新获得焦点时
        # 自动 lift()。（与 multi_select_models_dialog 的修复保持一致）
        self.lift()
        self.focus_force()

        def _lift_on_focus(_e=None):
            try:
                if self.winfo_exists():
                    self.lift()
                    self.attributes("-topmost", True)
            except Exception:
                pass

        self.bind("<FocusIn>", _lift_on_focus, add=True)
        self.after(80, _lift_on_focus)

    def _close(self):
        if self._closed:
            return
        self._closed = True
        cb = self.on_close_cb
        self.on_close_cb = None
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass
        if cb:
            try:
                cb()
            except Exception:
                pass

    def toast_host(self):
        return self.master_app


class ProviderManageDialog(SoftModal):
    """Combined provider settings + model management dialog"""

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
        title = "新建提供商" if mode == "new" else f"管理提供商 · {provider_name or ''}"
        super().__init__(master, title=title, width=1080, height=740, on_close=on_close)
        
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
        
        # Layout: left form, right models
        self.body.grid_columnconfigure(0, weight=4)
        self.body.grid_columnconfigure(1, weight=5)
        self.body.grid_rowconfigure(0, weight=1)
        
        left = Card(self.body, pad=20)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        
        right = Card(self.body, pad=20)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        
        self._build_form(left.inner)
        self._build_models(right.inner)
        
        if self.provider_name and mode != "new":
            self._load_provider(self.provider_name)
        else:
            self._reload_models("")

    def _build_form(self, parent: ctk.CTkFrame):
        import tkinter as tk
        
        # ── Section header ──
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 18))
        ctk.CTkLabel(
            hdr,
            text="提供商配置",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=C["text"],
        ).pack(side="left")
        
        # ── Name ──
        ctk.CTkLabel(
            parent,
            text="名称",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=C["text2"],
        ).pack(anchor="w", pady=(0, 4))
        self.name_entry = ctk.CTkEntry(
            parent,
            placeholder_text="例如 openai",
            fg_color=C["bg_elev"],
            text_color=C["text"],
            corner_radius=8,
            border_width=1,
            border_color=C["line"],
            height=40,
            font=ctk.CTkFont(size=13),
        )
        self.name_entry.pack(fill="x", pady=(0, 16))
        
        # ── API Key ──
        ctk.CTkLabel(
            parent,
            text="API Key",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=C["text2"],
        ).pack(anchor="w", pady=(0, 4))
        key_row = ctk.CTkFrame(parent, fg_color="transparent")
        key_row.pack(fill="x", pady=(0, 16))
        key_row.grid_columnconfigure(0, weight=1)
        self.key_entry = ctk.CTkEntry(
            key_row,
            placeholder_text="sk-...",
            show="•",
            fg_color=C["bg_elev"],
            text_color=C["text"],
            corner_radius=8,
            border_width=1,
            border_color=C["line"],
            height=40,
            font=ctk.CTkFont(size=13),
        )
        self.key_entry.grid(row=0, column=0, sticky="ew")
        self.key_toggle_btn = ctk.CTkButton(
            key_row,
            text="显示",
            width=44,
            height=40,
            fg_color="transparent",
            hover_color=C["bg_subtle"],
            text_color=C["muted"],
            font=ctk.CTkFont(size=16),
            corner_radius=8,
            command=self._toggle_key_visibility,
        )
        self.key_toggle_btn.grid(row=0, column=1, padx=(8, 0))
        
        # ── Base URL ──
        ctk.CTkLabel(
            parent,
            text="Base URL",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=C["text2"],
        ).pack(anchor="w", pady=(0, 4))
        self.url_entry = ctk.CTkEntry(
            parent,
            placeholder_text="https://api.openai.com/v1",
            fg_color=C["bg_elev"],
            text_color=C["text"],
            corner_radius=8,
            border_width=1,
            border_color=C["line"],
            height=40,
            font=ctk.CTkFont(size=13),
        )
        self.url_entry.pack(fill="x", pady=(0, 16))
        
        # ── API Type ──
        ctk.CTkLabel(
            parent,
            text="API 类型",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=C["text2"],
        ).pack(anchor="w", pady=(0, 4))
        self.api_select = ctk.CTkOptionMenu(
            parent,
            values=[label for _, label in API_TYPES],
            fg_color=C["bg_elev"],
            button_color=C["bg_subtle"],
            button_hover_color=C["accent"],
            text_color=C["text"],
            corner_radius=8,
            height=40,
            font=ctk.CTkFont(size=13),
            dropdown_fg_color=C["bg_elev"],
            dropdown_text_color=C["text"],
            dropdown_hover_color=C["bg_subtle"],
        )
        self.api_select.pack(fill="x", pady=(0, 22))
        
        # ── Separator ──
        ctk.CTkFrame(parent, fg_color=C["line"], height=1).pack(fill="x", pady=(0, 18))
        
        # ── Action buttons ──
        btn_row1 = ctk.CTkFrame(parent, fg_color="transparent")
        btn_row1.pack(fill="x")
        SoftButton(btn_row1, "保存", self._save, kind="primary", height=44).pack(side="left", fill="x", expand=True)
        SoftButton(btn_row1, "获取远端模型", self._fetch_models, kind="ghost", height=44).pack(side="left", fill="x", expand=True, padx=(10, 0))
        
        if self.provider_name and self.mode != "new":
            btn_row2 = ctk.CTkFrame(parent, fg_color="transparent")
            btn_row2.pack(fill="x", pady=(10, 0))
            SoftButton(btn_row2, "删除提供商", self._delete, kind="danger", height=40).pack(fill="x")

    def _build_models(self, parent: ctk.CTkFrame):
        # ── Header with count badge ──
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 14))
        ctk.CTkLabel(
            hdr,
            text="模型列表",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=C["text"],
        ).pack(side="left")
        self.model_count_lbl = ctk.CTkLabel(
            hdr,
            text="",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=C["accent"],
            fg_color=C["accent_soft"],
            corner_radius=10,
            padx=10,
            pady=3,
        )
        self.model_count_lbl.pack(side="right")
        
        ctk.CTkLabel(
            parent,
            text="保存提供商后可添加、删除、测活模型",
            font=ctk.CTkFont(size=11),
            text_color=C["faint"],
        ).pack(anchor="w", pady=(0, 14))
        
        # ── Add / Remove / Ping row ──
        add_row = ctk.CTkFrame(parent, fg_color="transparent")
        add_row.pack(fill="x", pady=(0, 10))
        self.model_entry = ctk.CTkEntry(
            add_row,
            placeholder_text="模型 ID (例如 gpt-4o)",
            fg_color=C["bg_elev"],
            text_color=C["text"],
            corner_radius=8,
            border_width=1,
            border_color=C["line"],
            height=36,
            font=ctk.CTkFont(size=12),
        )
        self.model_entry.pack(side="left", fill="x", expand=True)
        self.model_entry.bind("<Return>", lambda e: self._add_model())
        SoftButton(add_row, "添加", self._add_model, kind="primary", compact=True).pack(side="left", padx=(6, 0))
        SoftButton(add_row, "删除", self._remove_model, kind="danger", compact=True).pack(side="left", padx=(4, 0))
        self.ping_btn = SoftButton(add_row, "测活", self._ping_model, kind="ghost", compact=True)
        self.ping_btn.pack(side="left", padx=(4, 0))
        
        # ── Table ──
        self.model_table = DataTable(
            parent,
            columns=["模型 ID", "名称", "上下文窗口", "推理", "输入"],
            col_weights=[4, 3, 2, 1, 1],
            min_widths=[150, 110, 80, 50, 80],
            row_h=44,
            on_select=self._on_model_select,
        )
        self.model_table.pack(fill="both", expand=True)

        # ── 模型字段编辑（选中模型后可用）──
        edit_card = ctk.CTkFrame(parent, fg_color="transparent")
        edit_card.pack(fill="x", pady=(10, 0))
        ctk.CTkFrame(edit_card, fg_color=C["line"], height=1).pack(fill="x", pady=(0, 10))
        self.edit_title_lbl = ctk.CTkLabel(
            edit_card,
            text="模型字段编辑",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=C["text2"],
        )
        self.edit_title_lbl.pack(anchor="w", pady=(0, 8))

        input_row = ctk.CTkFrame(edit_card, fg_color="transparent")
        input_row.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(
            input_row, text="输入类型 input", font=ctk.CTkFont(size=11),
            text_color=C["muted"],
        ).pack(side="left", padx=(0, 10))
        self.input_sel = SoftSelect(
            input_row,
            options=[
                ("text", "[\"text\"] 仅文本"),
                ("text-image", "[\"text\",\"image\"] 文本+图片"),
            ],
            value="text",
            width=220,
        )
        self.input_sel.pack(side="left")

        # 思考强度选择（直观 UI）
        think_row = ctk.CTkFrame(edit_card, fg_color="transparent")
        think_row.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(
            think_row, text="思考强度", font=ctk.CTkFont(size=11), text_color=C["muted"],
        ).pack(side="left", padx=(0, 10))
        THINK_LEVELS = [
            ("", "默认（不设置）"), ("off", "off（关闭）"), ("minimal", "minimal（极简）"),
            ("low", "low（低）"), ("medium", "medium（中）"), ("high", "high（高）"),
            ("xhigh", "xhigh（极高）"), ("max", "max（最大）"),
        ]
        self.think_sel = SoftSelect(
            think_row, options=THINK_LEVELS, value="", width=220,
        )
        self.think_sel.pack(side="left")
        ctk.CTkLabel(
            think_row, text="= 该模型的默认思考强度", font=ctk.CTkFont(size=11), text_color=C["faint"],
        ).pack(side="left", padx=(10, 0))

        ctk.CTkLabel(
            edit_card, text="thinkingLevelMap（JSON 高级，可留空）",
            font=ctk.CTkFont(size=11), text_color=C["muted"], anchor="w",
        ).pack(fill="x", pady=(0, 4))
        self.tlm_entry = ctk.CTkEntry(
            edit_card,
            placeholder_text='{"high":{"budgetTokens":32768}}',
            fg_color=C["bg_elev"], text_color=C["text"],
            corner_radius=8, border_width=1, border_color=C["line"], height=34,
        )
        self.tlm_entry.pack(fill="x")

        save_row = ctk.CTkFrame(edit_card, fg_color="transparent")
        save_row.pack(fill="x", pady=(8, 0))
        self.edit_model_id_lbl = ctk.CTkLabel(
            save_row, text="未选中模型", font=ctk.CTkFont(size=11),
            text_color=C["faint"], anchor="w",
        )
        self.edit_model_id_lbl.pack(side="left", fill="x", expand=True)
        SoftButton(save_row, "保存字段", self._save_model_fields, kind="primary", compact=True).pack(side="right")

        self._reload_models("")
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
        self._key_visible = False
        self.key_entry.configure(show="•")
        self.key_toggle_btn.configure(text="显示")
        self._reload_models(name)
    def _reload_models(self, provider: str):
        models = self.api.list_models(provider) if provider else []
        rows = []
        for m in models:
            inp = m.get("input") or []
            inp_label = "文本+图片" if isinstance(inp, list) and "image" in inp else "文本"
            rows.append({
                "values": [
                    m["id"],
                    m.get("name", m["id"]),
                    str(m.get("contextWindow", 200000)),
                    "是" if m.get("reasoning") else "否",
                    inp_label,
                ],
                "payload": m,
            })
        try:
            if self.model_table and self.model_table.winfo_exists():
                self.model_table.set_rows(rows)
        except Exception:
            pass
        # Update count badge
        try:
            if self.model_count_lbl and self.model_count_lbl.winfo_exists():
                self.model_count_lbl.configure(text=f"共 {len(models)} 个")
        except Exception:
            pass
        # 重载后若仍选中某模型，刷新编辑面板
        mid = self.selected_model
        if mid and provider:
            for m in models:
                if m["id"] == mid:
                    self._fill_model_editor(m)
                    break
    def _on_model_select(self, row: dict):
        m = row.get("payload") or {}
        mid = m.get("id") or ""
        self.selected_model = mid
        try:
            if self.edit_model_id_lbl and self.edit_model_id_lbl.winfo_exists():
                self._fill_model_editor(m)
        except Exception:
            pass

    def _fill_model_editor(self, m: dict):
        """把选中模型的字段回填到编辑面板。"""
        mid = m.get("id") or ""
        self.selected_model = mid
        inp = m.get("input") or []
        try:
            self.input_sel.set("text-image" if isinstance(inp, list) and "image" in inp else "text")
        except Exception:
            pass
        tlm = m.get("thinkingLevelMap") or {}
        tlm_txt = json.dumps(tlm, ensure_ascii=False) if isinstance(tlm, dict) and tlm else ""
        # 从 thinkingLevelMap 推断默认思考强度（找第一个非 null 的级别）
        default_think = ""
        if isinstance(tlm, dict) and tlm:
            for lvl in ("off", "minimal", "low", "medium", "high", "xhigh", "max"):
                if lvl in tlm and tlm[lvl] is not None:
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

    def _save_model_fields(self):
        mid = self.selected_model
        if not mid:
            alert_dialog(self, "提示", "请先在模型列表中选择一个模型", "info")
            return
        if not self.provider_name:
            alert_dialog(self, "提示", "请先保存提供商", "info")
            return
        try:
            inp_val = ["text", "image"] if self.input_sel.get() == "text-image" else ["text"]
            # 思考强度：下拉选择生成 thinkingLevelMap，JSON 手输作为高级覆盖
            raw_tlm = self.tlm_entry.get().strip()
            think_sel_val = self.think_sel.get()
            tlm_val = None
            if raw_tlm:
                parsed = json.loads(raw_tlm)
                if not isinstance(parsed, dict):
                    raise ValueError("thinkingLevelMap 需为 JSON 对象")
                tlm_val = parsed
            elif think_sel_val:
                # 生成 thinkingLevelMap：选择的级别映射到自身，其他级别不设
                tlm_val = {lvl: (think_sel_val if lvl == think_sel_val else None) for lvl in ("off", "minimal", "low", "medium", "high", "xhigh", "max")}
            self.api.set_model_field(self.provider_name, mid, "input", inp_val)
            self.api.set_model_field(self.provider_name, mid, "thinkingLevelMap", tlm_val)
            self._reload_models(self.provider_name)
            self.toast_host().toast("模型字段已保存", "ok")
        except Exception as e:
            alert_dialog(self, "保存失败", str(e), "error")

    def _toggle_key_visibility(self):
        self._key_visible = not self._key_visible
        if self._key_visible:
            self.key_entry.configure(show="")
            self.key_toggle_btn.configure(text="隐藏")
        else:
            self.key_entry.configure(show="•")
            self.key_toggle_btn.configure(text="显示")


    def _save(self):
        name = self.name_entry.get().strip()
        if not name:
            alert_dialog(self, "错误", "提供商名称不能为空", "error")
            return
        
        api_label = self.api_select.get()
        api_val = "openai-completions"
        for val, label in API_TYPES:
            if label == api_label:
                api_val = val
                break
        
        try:
            previous_name = (self.provider_name or "").strip()
            # Renaming onto an existing different provider would overwrite it.
            if previous_name and previous_name != name and name in self.api.providers:
                alert_dialog(
                    self,
                    "名称冲突",
                    f"提供商 “{name}” 已存在，请换一个名称，或先删除同名提供商。",
                    "error",
                )
                return

            carried_models = None
            if previous_name and previous_name != name:
                # Always carry models list when renaming (even if empty)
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
                    # Keep model id if still valid under the new name; otherwise first model
                    models = self.api.list_models(name)
                    ids = [m.get("id") for m in models if m.get("id")]
                    cur = (defaults.get("defaultModel") or "").strip()
                    mid = cur if cur in ids else (ids[0] if ids else "")
                    self.settings.set_defaults(provider=name, model=mid)
            
            self.provider_name = name
            self.original_provider_name = name
            self._reload_models(name)
            if self.on_saved:
                self.on_saved(name)
            alert_dialog(self, "成功", f"提供商 {name} 已保存", "ok")
        except Exception as e:
            alert_dialog(self, "保存失败", str(e), "error")

    def _delete(self):
        if not self.provider_name:
            return
        if not confirm_dialog(self, "确认删除", f"确定删除提供商 {self.provider_name}？"):
            return
        # Clear/switch defaults if this provider is currently the default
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
                    self.settings.set_defaults(provider=others[0], model=(ids[0] if ids else ""))
                else:
                    self.settings.set_defaults(provider="", model="")
        except Exception:
            pass
        self.api.remove_provider(self.provider_name)
        if self.on_saved:
            self.on_saved("")
        self._close()

    def _add_model(self):
        mid = self.model_entry.get().strip()
        if not mid:
            alert_dialog(self, "错误", "模型 ID 不能为空", "error")
            return
        if not self.provider_name:
            alert_dialog(self, "错误", "请先保存提供商", "error")
            return
        try:
            self.api.add_model(self.provider_name, mid)
            self.model_entry.delete(0, "end")
            self._reload_models(self.provider_name)
        except Exception as e:
            alert_dialog(self, "添加失败", str(e), "error")

    def _remove_model(self):
        sel = self.model_table.get_selected()
        if not sel:
            alert_dialog(self, "提示", "请先选择一个模型", "info")
            return
        mid = sel["values"][0]
        if not confirm_dialog(self, "确认删除", f"确定删除模型 {mid}？"):
            return
        try:
            self.api.remove_model(self.provider_name, mid)
            self._reload_models(self.provider_name)
        except Exception as e:
            alert_dialog(self, "删除失败", str(e), "error")

    def _fetch_models(self):
        if self._fetching:
            return
        
        name = self.name_entry.get().strip()
        key = self.key_entry.get().strip()
        url = self.url_entry.get().strip()
        
        if not name or not key:
            alert_dialog(self, "提示", "请先填写提供商名称和 API Key", "info")
            return
        # Avoid creating a second provider if the user edited the name but has not saved yet
        if self.provider_name and name != self.provider_name:
            alert_dialog(
                self,
                "提示",
                "提供商名称已修改，请先点击「保存」，再获取远端模型。",
                "info",
            )
            return
        
        self._fetching = True
        self.toast_host().toast("正在获取模型列表...", "info")
        
        def fetch():
            try:
                # Save first
                api_label = self.api_select.get()
                api_val = "openai-completions"
                for val, label in API_TYPES:
                    if label == api_label:
                        api_val = val
                        break
                
                self.api.upsert_provider(name, key, url, api_val)
                models = self.api.fetch_remote_models(url, key)
                self.after(0, lambda models=models, name=name: self._present_fetched_models(name, models))
            except Exception as e:
                msg = str(e)
                self.after(0, lambda msg=msg: self._on_fetch_error(msg))
        
        threading.Thread(target=fetch, daemon=True).start()

    def _present_fetched_models(self, provider: str, models: List[Dict[str, str]]):
        try:
            self._fetching = False
        except Exception:
            pass
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        if not models:
            alert_dialog(self, "提示", "未找到可用模型", "info")
            return

        # 远端已下架/失效的本地模型自动清理
        try:
            remote_ids = [m.get("id") for m in models if m.get("id")]
            removed = self.api.remove_models_not_in(provider, remote_ids)
            if removed:
                self._reload_models(provider)
                preview = "、".join(removed[:3]) + (" …" if len(removed) > 3 else "")
                self.toast_host().toast(
                    f"已自动移除 {len(removed)} 个失效模型：{preview}", "warn"
                )
        except Exception:
            pass
        
        def on_selected(selected):
            try:
                if not self.winfo_exists():
                    return
            except Exception:
                return
            if selected:
                added = self.api.add_models_bulk(provider, selected)
                self._on_fetch_done(provider, added)
            else:
                self._on_fetch_done(provider, 0)
        
        multi_select_models_dialog(self, models, "选择要添加的模型", callback=on_selected)
    def _on_fetch_error(self, message: str):
        try:
            self._fetching = False
        except Exception:
            pass
        try:
            if self.winfo_exists():
                alert_dialog(self, "获取失败", message, "error")
        except Exception:
            pass
    
    def _on_fetch_done(self, provider: str, count: int):
        try:
            self._fetching = False
        except Exception:
            pass
        try:
            if self.winfo_exists():
                self._reload_models(provider)
                if count > 0:
                    self.toast_host().toast(f"已添加 {count} 个模型", "ok")
        except Exception:
            pass

    def _ping_model(self):
        if getattr(self, "_pinging", False):
            return
        sel = self.model_table.get_selected()
        if not sel:
            alert_dialog(self, "提示", "请先在模型列表中选择一个要测活的模型", "info")
            return
        mid = sel["values"][0]
        name = self.name_entry.get().strip()
        key = self.key_entry.get().strip()
        url = self.url_entry.get().strip()
        if not name or not key or not url:
            alert_dialog(self, "提示", "请先填写提供商名称、API Key 和 Base URL", "info")
            return
        if self.provider_name and name != self.provider_name:
            alert_dialog(
                self,
                "提示",
                "提供商名称已修改，请先点击「保存」，再测活。",
                "info",
            )
            return

        api_label = self.api_select.get()
        api_val = "openai-completions"
        for val, label in API_TYPES:
            if label == api_label:
                api_val = val
                break

        self._pinging = True
        try:
            if self.ping_btn and self.ping_btn.winfo_exists():
                self.ping_btn.configure(state="disabled", text="测活中…")
        except Exception:
            pass
        self.toast_host().toast(f"正在测活 {mid} …", "info")

        def run():
            try:
                result = self.api.ping_model(url, key, api_val, mid)
            except Exception as e:
                result = {
                    "ok": False,
                    "status": 0,
                    "latency_ms": 0,
                    "detail": str(e),
                    "model": mid,
                }
            self.after(0, lambda r=result: self._on_ping_done(r))

        threading.Thread(target=run, daemon=True).start()

    def _on_ping_done(self, r: dict):
        self._pinging = False
        try:
            if self.ping_btn and self.ping_btn.winfo_exists():
                self.ping_btn.configure(state="normal", text="测活")
        except Exception:
            pass
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return

        mid = r.get("model", "")
        latency = r.get("latency_ms", 0)
        detail = (r.get("detail") or "").strip()

        if r.get("ok"):
            msg = f"✅ 测活成功\n模型：{mid}\n状态：HTTP {r.get('status')}\n延迟：{latency} ms"
            if detail:
                msg += f"\n回复：{detail[:200]}"
            alert_dialog(self, "测活成功", msg, "ok")
        else:
            sc = r.get("status")
            status_text = f"HTTP {sc}" if sc else "网络错误"
            msg = (
                f"❌ 测活失败\n模型：{mid}\n状态：{status_text}\n延迟：{latency} ms\n\n详情：\n{detail[:500]}"
            )
            alert_dialog(self, "测活失败", msg, "error")


# ──────────────────────────────────────────────
#  会话对比 Dialog
# ──────────────────────────────────────────────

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
    import os
    try:
        old = getattr(master, "_compare_dialog_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            old.focus_force()
            return
    except Exception:
        pass

    win = ctk.CTkToplevel(master)
    win.title("会话对比")
    win.transient(master)
    win.resizable(False, False)
    win.attributes("-topmost", True)
    try:
        master._compare_dialog_win = win
    except Exception:
        pass

    card = ctk.CTkFrame(win, fg_color=C["bg_elev"], corner_radius=16)
    card.pack(padx=2, pady=2, fill="both", expand=True)
    inner = ctk.CTkFrame(card, fg_color="transparent")
    inner.pack(padx=20, pady=18, fill="both", expand=True)

    hdr = ctk.CTkFrame(inner, fg_color="transparent")
    hdr.pack(fill="x")
    ctk.CTkLabel(
        hdr, text="会话对比", font=ctk.CTkFont(size=17, weight="bold"), text_color=C["text"],
    ).pack(side="left")
    ctk.CTkLabel(
        hdr, text="模型分布 / 最后消息为后台扫描，大会话可能稍慢",
        font=ctk.CTkFont(size=11), text_color=C["faint"],
    ).pack(side="left", padx=(12, 0))

    def _clip(t, n=60):
        t = (t or "").replace("\n", " ").strip() or "—"
        return t if len(t) <= n else t[: n - 1] + "…"

    cols = ctk.CTkFrame(inner, fg_color=C["bg_subtle"], corner_radius=10)
    cols.pack(fill="x", pady=(14, 8))
    cols.grid_columnconfigure(0, weight=0, minsize=140)
    cols.grid_columnconfigure(1, weight=1, uniform="cmpc")
    cols.grid_columnconfigure(2, weight=1, uniform="cmpc")
    ctk.CTkLabel(cols, text="", font=ctk.CTkFont(size=11)).grid(row=0, column=0, sticky="w", padx=12, pady=8)
    ctk.CTkLabel(
        cols, text="会话 A", font=ctk.CTkFont(size=12, weight="bold"), text_color=C["accent"],
    ).grid(row=0, column=1, sticky="ew", padx=8, pady=8)
    ctk.CTkLabel(
        cols, text="会话 B", font=ctk.CTkFont(size=12, weight="bold"), text_color=C["accent"],
    ).grid(row=0, column=2, sticky="ew", padx=8, pady=8)

    body = ctk.CTkScrollableFrame(
        inner, fg_color="transparent", corner_radius=0,
        scrollbar_fg_color=C["bg"],
        scrollbar_button_color=C["line"],
        scrollbar_button_hover_color=C["accent"],
    )
    body.pack(fill="both", expand=True)
    body.grid_columnconfigure(0, weight=0, minsize=140)
    body.grid_columnconfigure(1, weight=1, uniform="cmpr")
    body.grid_columnconfigure(2, weight=1, uniform="cmpr")

    row_lbls = {}
    next_row = [0]

    def _row(key, label, va, vb, wrap=420):
        r = next_row[0]
        next_row[0] += 1
        ctk.CTkLabel(
            body, text=label, font=ctk.CTkFont(size=12, weight="bold"),
            text_color=C["muted"], anchor="nw",
        ).grid(row=r, column=0, sticky="nw", padx=(0, 12), pady=5)
        labels = []
        for c, v in ((1, va), (2, vb)):
            lbl = ctk.CTkLabel(
                body, text=v or "—", font=ctk.CTkFont(size=12), text_color=C["text"],
                anchor="nw", justify="left", wraplength=wrap,
            )
            lbl.grid(row=r, column=c, sticky="nw", padx=8, pady=5)
            labels.append(lbl)
        row_lbls[key] = labels

    def _msgs_text(s):
        return (
            f"{s.get('user_messages') or 0} 用户 · {s.get('assistant_messages') or 0} 助手 · "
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
    tokens1 = f"≈{s1.get('tokens') or 0} tokens · {s1.get('size_h') or '—'}"
    tokens2 = f"≈{s2.get('tokens') or 0} tokens · {s2.get('size_h') or '—'}"
    _row("tokens", "Token / 大小", tokens1, tokens2)
    _row("dur", "时长（估算）", _session_duration(s1), _session_duration(s2))
    _row("model", "模型", _model_text(s1), _model_text(s2))
    _row("dist", "模型分布", "扫描中…", "扫描中…")
    _row("first", "首个消息", _clip(s1.get("preview"), 160), _clip(s2.get("preview"), 160), wrap=500)
    _row("last", "最后消息", "扫描中…", "扫描中…", wrap=500)

    bar = ctk.CTkFrame(inner, fg_color="transparent")
    bar.pack(fill="x", pady=(14, 0))
    ctk.CTkLabel(
        bar, text="时间 = 最后修改 − 会话开始（估算）",
        font=ctk.CTkFont(size=10), text_color=C["faint"], anchor="w",
    ).pack(side="left")
    SoftButton(bar, "关闭", lambda: close(), kind="primary").pack(side="right")

    _closed = [False]

    def close():
        if _closed[0]:
            return
        _closed[0] = True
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

    def _apply_stats(idx, stats):
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        dist_lbl = row_lbls.get("dist")
        last_lbl = row_lbls.get("last")
        if dist_lbl and idx < len(dist_lbl):
            try:
                dist_lbl[idx].configure(text=_dist_text(stats.get("dist") or {}))
            except Exception:
                pass
        if last_lbl and idx < len(last_lbl):
            try:
                last_lbl[idx].configure(text=stats.get("last_msg") or "—")
            except Exception:
                pass

    def _scan():
        for idx, s in enumerate((s1, s2)):
            stats = _session_compare_stats(s)
            try:
                win.after(0, lambda i=idx, st=stats: _apply_stats(i, st))
            except Exception:
                pass

    threading.Thread(target=_scan, daemon=True).start()

    win.protocol("WM_DELETE_WINDOW", close)
    win.bind("<Escape>", lambda _e: close())
    win.update_idletasks()
    w, h = 960, 640
    x = master.winfo_rootx() + (master.winfo_width() - w) // 2
    y = master.winfo_rooty() + (master.winfo_height() - h) // 2
    win.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
    try:
        win.grab_set()
    except Exception:
        pass
    win.lift()
    win.focus_force()
