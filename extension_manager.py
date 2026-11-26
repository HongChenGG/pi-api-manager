#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Manage pi packages, context files, and compaction settings."""

from __future__ import annotations

import json
import os
import shutil
import sys
from typing import Any, Dict, List, Optional

from pi_paths import PiPaths, discover_pi_paths


class SettingsManager:
    def __init__(self, paths: Optional[PiPaths] = None) -> None:
        self.paths = paths or discover_pi_paths()
        self.settings_file = self.paths.settings_file
        self.data: Dict[str, Any] = {}
        self._load_failed = False
        self._last_good: Dict[str, Any] = {}
        self.reload()

    def reload(self) -> None:
        """Load settings.json; never replace a good snapshot with {} on failure."""
        self.data = {}
        if not os.path.isfile(self.settings_file):
            self._load_failed = False
            return
        try:
            with open(self.settings_file, "r", encoding="utf-8-sig") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError("settings.json 顶层不是对象")
            self.data = raw
            self._last_good = dict(raw)
            self._load_failed = False
        except Exception as exc:
            self._load_failed = True
            self.data = dict(self._last_good) if self._last_good else {}
            try:
                print(f"[settings] settings.json 读取失败，已禁止写入: {exc!r}", file=sys.stderr)
            except Exception:
                pass

    def save(self) -> None:
        """Atomically persist settings.json (tmp → fsync → replace)."""
        if getattr(self, "_load_failed", False):
            raise RuntimeError(
                "settings.json 读取失败，已阻止写入以免覆盖原配置；"
                "请先修复该文件（或删除它）后重试"
            )
        os.makedirs(os.path.dirname(self.settings_file) or ".", exist_ok=True)
        tmp = self.settings_file + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            if os.path.isfile(self.settings_file):
                try:
                    shutil.copy2(self.settings_file, self.settings_file + ".bak")
                except Exception:
                    pass
            os.replace(tmp, self.settings_file)
            self._last_good = dict(self.data)
        finally:
            if os.path.isfile(tmp):
                try:
                    os.remove(tmp)
                except Exception:
                    pass

    def list_packages(self) -> List[Dict[str, Any]]:
        packages = self.data.get("packages") or []
        if not isinstance(packages, list):
            return []
        result = []
        for p in packages:
            if not isinstance(p, str):
                continue
            kind = "npm" if p.startswith("npm:") else "other"
            name = p[4:] if p.startswith("npm:") else p
            installed = self._is_package_installed(name)
            result.append(
                {
                    "raw": p,
                    "name": name,
                    "kind": kind,
                    "installed": installed,
                }
            )
        return result

    def _is_package_installed(self, name: str) -> bool:
        pkg_folder = name.split("/")[-1]
        candidates = [
            os.path.join(self.paths.packages_dir, name),
            os.path.join(self.paths.packages_dir, pkg_folder),
            os.path.join(self.paths.packages_dir, "@" + name.split("@")[-1]) if "@" in name else "",
        ]
        if name.startswith("@") and "/" in name:
            scope, pkg = name.split("/", 1)
            candidates.append(os.path.join(self.paths.packages_dir, scope, pkg))
        for c in candidates:
            if c and os.path.isdir(c):
                return True
        return False

    def add_package(self, package: str) -> None:
        package = package.strip()
        if not package:
            raise ValueError("package required")
        if not package.startswith("npm:") and not package.startswith("file:"):
            package = "npm:" + package
        pkgs = self.data.setdefault("packages", [])
        if not isinstance(pkgs, list):
            pkgs = []
            self.data["packages"] = pkgs
        if package not in pkgs:
            pkgs.append(package)
            self.save()

    def remove_package(self, package: str) -> bool:
        pkgs = self.data.get("packages") or []
        if not isinstance(pkgs, list):
            return False
        targets = {package, package[4:] if package.startswith("npm:") else "npm:" + package}
        new_pkgs = [p for p in pkgs if p not in targets and p != package]
        if len(new_pkgs) == len(pkgs):
            bare = package[4:] if package.startswith("npm:") else package
            new_pkgs = [p for p in pkgs if (p[4:] if p.startswith("npm:") else p) != bare]
        if len(new_pkgs) == len(pkgs):
            return False
        self.data["packages"] = new_pkgs
        self.save()
        return True

    def install_package(self, package: str) -> bool:
        """Run npm install for a package into pi's packages directory."""
        import subprocess
        import shutil
        bare = package[4:] if package.startswith("npm:") else package
        pkg_dir = os.path.join(self.paths.packages_dir, bare)
        # Already installed?
        if os.path.isdir(pkg_dir):
            return True
        # Check npm available
        npm = shutil.which("npm")
        if not npm:
            raise RuntimeError("未找到 npm，请先安装 Node.js：https://nodejs.org")
        os.makedirs(self.paths.packages_dir, exist_ok=True)
        # npm --prefix installs to <prefix>/node_modules/<pkg>
        # packages_dir is already .../npm/node_modules, so prefix = parent
        npm_prefix = os.path.dirname(self.paths.packages_dir)  # .../npm
        try:
            subprocess.run(
                [npm, "install", bare, "--prefix", npm_prefix, "--no-save"],
                check=True, capture_output=True, text=True, cwd=npm_prefix,
                timeout=120,
                encoding="utf-8", errors="replace",
            )
            return True
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"npm install 失败:\n{e.stderr or e.stdout or str(e)}")
        except UnicodeDecodeError as e:
            raise RuntimeError(f"npm 输出解码失败：{e}")


    def get_defaults(self) -> Dict[str, Any]:
        return {
            "defaultProvider": self.data.get("defaultProvider", ""),
            "defaultModel": self.data.get("defaultModel", ""),
            "theme": self.data.get("theme", ""),
            "defaultThinkingLevel": self.data.get("defaultThinkingLevel", ""),
        }

    def set_defaults(
        self,
        provider: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        """Update default provider/model.

        Pass ``None`` to leave a field unchanged.
        Pass empty string to clear that field.
        """
        if provider is not None:
            self.data["defaultProvider"] = str(provider or "")
        if model is not None:
            self.data["defaultModel"] = str(model or "")
        self.save()

    def get_subagent_settings(self) -> Dict[str, Any]:
        """Read persisted subagent settings (enabled + selected models)."""
        raw = self.data.get("subagent_settings") or {}
        if not isinstance(raw, dict):
            raw = {}
        return raw

    def set_subagent_settings(
        self,
        enabled: Optional[bool] = None,
        main_provider: Optional[str] = None,
        main_model: Optional[str] = None,
        sub_provider: Optional[str] = None,
        sub_model: Optional[str] = None,
    ) -> None:
        """Merge fields into settings.json ``subagent_settings`` and save.

        Pass ``None`` to leave a field unchanged.
        """
        sub = self.get_subagent_settings()
        if enabled is not None:
            sub["enabled"] = bool(enabled)
        if main_provider is not None:
            sub["main_provider"] = str(main_provider or "")
        if main_model is not None:
            sub["main_model"] = str(main_model or "")
        if sub_provider is not None:
            sub["sub_provider"] = str(sub_provider or "")
        if sub_model is not None:
            sub["sub_model"] = str(sub_model or "")
        self.data["subagent_settings"] = sub
        self.save()

class ContextManager:
    """Manage pi global context files and compaction settings."""

    CONTEXT_FILES = [
        ("AGENTS.md", "全局代理指令（所有项目都会加载）"),
        ("SYSTEM.md", "替换默认 system prompt（谨慎）"),
        ("APPEND_SYSTEM.md", "追加到 system prompt（推荐）"),
    ]

    def __init__(self, paths: Optional[PiPaths] = None) -> None:
        self.paths = paths or discover_pi_paths()
        self.agent_dir = self.paths.agent_dir
        self.settings = SettingsManager(self.paths)

    def file_path(self, name: str) -> str:
        return os.path.join(self.agent_dir, name)

    def list_context_files(self) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        for name, desc in self.CONTEXT_FILES:
            path = self.file_path(name)
            exists = os.path.isfile(path)
            size = 0
            lines = 0
            preview = ""
            if exists:
                try:
                    size = os.path.getsize(path)
                    with open(path, "r", encoding="utf-8", errors="replace") as f:
                        text = f.read()
                    lines = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
                    preview = text.strip().replace("\n", " ")[:80]
                except Exception:
                    pass
            items.append(
                {
                    "name": name,
                    "description": desc,
                    "path": path,
                    "exists": exists,
                    "size": size,
                    "lines": lines,
                    "preview": preview or ("（文件不存在）" if not exists else ""),
                }
            )
        return items

    def read_file(self, name: str) -> str:
        path = self.file_path(name)
        if not os.path.isfile(path):
            return ""
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    def write_file(self, name: str, content: str) -> None:
        allowed = {n for n, _ in self.CONTEXT_FILES}
        if name not in allowed:
            raise ValueError(f"unsupported context file: {name}")
        os.makedirs(self.agent_dir, exist_ok=True)
        path = self.file_path(name)
        if os.path.isfile(path):
            try:
                shutil.copy2(path, path + ".bak")
            except Exception:
                pass
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)

    def delete_file(self, name: str) -> bool:
        path = self.file_path(name)
        if os.path.isfile(path):
            try:
                os.remove(path)
                return True
            except Exception:
                return False
        return False

    def get_compaction(self) -> Dict[str, Any]:
        self.settings.reload()
        raw = self.settings.data.get("compaction") or {}
        if not isinstance(raw, dict):
            raw = {}

        def _int(key: str, default: int) -> int:
            v = raw.get(key)
            if v is None or str(v).strip() == "":
                return default
            try:
                return int(v)
            except (TypeError, ValueError):
                return default

        return {
            "enabled": bool(raw.get("enabled", True)),
            "reserveTokens": min(1_000_000, max(1024, _int("reserveTokens", 16384))),
            "keepRecentTokens": min(1_000_000, max(1024, _int("keepRecentTokens", 20000))),
        }

    def set_compaction(
        self,
        enabled: bool = True,
        reserve_tokens: int = 16384,
        keep_recent_tokens: int = 20000,
    ) -> None:
        self.settings.reload()
        self.settings.data["compaction"] = {
            "enabled": bool(enabled),
            "reserveTokens": max(1024, int(reserve_tokens)),
            "keepRecentTokens": max(1024, int(keep_recent_tokens)),
        }
        self.settings.save()

    def get_thinking_level(self) -> str:
        self.settings.reload()
        return str(self.settings.data.get("defaultThinkingLevel") or "medium")

    def set_thinking_level(self, level: str) -> None:
        allowed = {"off", "minimal", "low", "medium", "high", "xhigh", "max"}
        level = (level or "medium").strip()
        if level not in allowed:
            raise ValueError("invalid thinking level")
        self.settings.reload()
        self.settings.data["defaultThinkingLevel"] = level
        self.settings.save()

    def get_retry(self) -> Dict[str, Any]:
        self.settings.reload()
        raw = self.settings.data.get("retry") or {}
        if not isinstance(raw, dict):
            raw = {}

        def _int(key: str, default: int) -> int:
            v = raw.get(key)
            if v is None or str(v).strip() == "":
                return default
            try:
                return int(v)
            except (TypeError, ValueError):
                return default

        return {
            "enabled": bool(raw.get("enabled", True)),
            "maxRetries": min(10, max(0, _int("maxRetries", 3))),
            "baseDelayMs": min(60000, max(0, _int("baseDelayMs", 2000))),
        }

    def set_retry(
        self,
        enabled: bool = True,
        max_retries: int = 3,
        base_delay_ms: int = 2000,
    ) -> None:
        self.settings.reload()
        self.settings.data["retry"] = {
            "enabled": bool(enabled),
            "maxRetries": min(10, max(0, int(max_retries))),
            "baseDelayMs": min(60000, max(0, int(base_delay_ms))),
        }
        self.settings.save()

    # ── Subagent workflow injection (APPEND_SYSTEM.md) ──

    SUBAGENT_WORKFLOW_START = "<!-- pi-manager-subagent-workflow:start -->"
    SUBAGENT_WORKFLOW_END = "<!-- pi-manager-subagent-workflow:end -->"

    def _workflow_block(self) -> str:
        """Return the auto-subagent workflow instruction block (with markers)."""
        return (

            self.SUBAGENT_WORKFLOW_START + "\n" +
            "## 强制子代理工作流（必须遵守）\n" +
            "以下规则是**硬性要求**，违反即视为错误：\n" +
            "1. 收到任何需要修改代码、实现功能、修复 bug 的任务，**必须先调用 subagent 工具**，用 worker 子代理执行，禁止主代理直接编辑文件\n" +
            "2. worker 完成后，**必须**调用 subagent 工具用 reviewer 子代理审查改动（查 bug、安全、质量问题）\n" +
            "3. 主代理最后亲自验收：核对改动是否满足需求、运行验证、点评质量；验收不过 → 派 worker 返工，循环直到通过\n" +
            "4. 需要查代码 → 用 scout 子代理侦察；需要方案 → 用 planner 子代理规划\n" +
            "5. 例外仅限：回答简单问题（不需要改代码）、读取/搜索信息（可直接用 read/grep/bash）\n" +
            "6. 判断标准：只要任务涉及写/改/删文件，就必须走子代理流程\n" +
            "开始工作前，先在心里确认：这个任务需要改文件吗？需要 → 必须派子代理。\n" +
            self.SUBAGENT_WORKFLOW_END + "\n"
        )

    def ensure_subagent_workflow(self, enabled: bool) -> None:
        """注入或移除 APPEND_SYSTEM.md 中的自动子代理工作流指令。"""
        name = "APPEND_SYSTEM.md"
        current = self.read_file(name)
        block = self._workflow_block()
        start = self.SUBAGENT_WORKFLOW_START
        end = self.SUBAGENT_WORKFLOW_END
        # Remove existing managed block if present
        cleaned = current
        si = cleaned.find(start)
        ei = cleaned.find(end)
        if si != -1 and ei != -1 and ei > si:
            cleaned = cleaned[:si] + cleaned[ei + len(end):]
        cleaned = cleaned.strip()
        if enabled:
            # Re-inject block, preserving any user content
            parts = [p for p in (cleaned, block.strip()) if p]
            content = "\n\n".join(parts) + "\n"
        else:
            content = cleaned + ("\n" if cleaned else "")
        if content.strip():
            self.write_file(name, content)
        else:
            self.delete_file(name)
        return True

    def open_in_explorer(self, path: Optional[str] = None) -> None:
        from platform_util import open_folder

        open_folder(path or self.agent_dir)
