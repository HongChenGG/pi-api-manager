#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Manage pi chat session files under ~/.pi/agent/sessions/."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from pi_paths import PiPaths, discover_pi_paths


def _human_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def _parse_ts(ts: Any) -> Optional[datetime]:
    """Parse a pi timestamp: ISO-8601 (``Z`` / offset / naive) or epoch s/ms.

    pi writes ``2026-07-29T11:53:20.575Z``; older/other builds may write epoch
    seconds or milliseconds. Numbers are normalised to local time, ISO strings
    keep their own zone (a naive string is treated as local time).
    """
    if ts is None or ts == "":
        return None
    if isinstance(ts, (int, float)) or (
        isinstance(ts, str) and ts.strip().replace(".", "", 1).isdigit()
    ):
        try:
            num = float(ts)
        except (TypeError, ValueError):
            return None
        if num <= 0:
            return None
        if num > 1e11:  # milliseconds (1e11 s would be year 5138)
            num /= 1000.0
        try:
            return datetime.fromtimestamp(num)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(ts).strip()
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    except ValueError:
        # tolerate "2026-07-29 11:53:20" and similar non-ISO variants
        for value, fmt in (
            (text[:19], "%Y-%m-%d %H:%M:%S"),
            (text[:19], "%Y-%m-%dT%H:%M:%S"),
            (text[:10], "%Y-%m-%d"),
        ):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone().replace(tzinfo=None)
    return dt


def _fmt_ts(ts: str) -> str:
    if not ts:
        return "—"
    dt = _parse_ts(ts)
    if dt is None:
        return str(ts)[:16].replace("T", " ")
    return dt.strftime("%Y-%m-%d %H:%M")


def _cwd_from_folder(folder_name: str) -> str:
    """Decode pi session folder name back to a path-ish string.

    Pi encodes paths by replacing separators with ``-`` and wrapping with
    ``--``. Hyphens inside original path segments are ambiguous; recover them
    by greedily matching existing directories when possible.
    """
    name = folder_name.strip("-")
    if not name:
        return folder_name
    parts = [p for p in name.split("-") if p]
    if not parts:
        return folder_name

    def _exists(path: str) -> bool:
        try:
            return bool(path) and os.path.exists(path)
        except OSError:
            return False

    def _greedy(root: str, segs: list, sep: str) -> str:
        path = root
        i = 0
        n = len(segs)
        while i < n:
            matched = False
            for j in range(n, i, -1):
                segment = "-".join(segs[i:j])
                if not segment:
                    continue
                if path.endswith(sep):
                    trial = path + segment
                else:
                    trial = path + sep + segment if path else segment
                if _exists(trial):
                    path = trial
                    i = j
                    matched = True
                    break
            if not matched:
                leftover = sep.join(segs[i:])
                if path.endswith(sep):
                    path = path + leftover
                else:
                    path = path + sep + leftover if path else leftover
                break
        return path

    # Windows: C-Users-...  (always use backslash, even when decoding on mac/Linux)
    if len(parts[0]) == 1 and parts[0].isalpha():
        drive_root = parts[0].upper() + ":\\"
        if len(parts) == 1:
            return drive_root
        return _greedy(drive_root, parts[1:], "\\")

    # Unix absolute
    return _greedy(os.sep, parts, "/")


def _extract_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    chunks.append(str(block.get("text") or ""))
                elif block.get("type") == "toolCall":
                    name = block.get("name") or "tool"
                    chunks.append(f"[tool:{name}]")
                elif block.get("type") == "thinking":
                    continue
            else:
                chunks.append(str(block))
        return " ".join(c for c in chunks if c).strip()
    if isinstance(content, dict):
        return str(content.get("text") or content)
    return str(content)


class ChatSessionManager:
    """List / inspect / delete pi chat sessions (JSONL)."""

    def __init__(self, paths: Optional[PiPaths] = None) -> None:
        self.paths = paths or discover_pi_paths()
        self.sessions_dir = os.path.join(self.paths.agent_dir, "sessions")
        self._cache: Optional[List[Dict[str, Any]]] = None
        self._cache_mtime = 0.0
        # path -> (mtime, size, header info); keeps repeat scans cheap
        self._file_cache: Dict[str, Tuple[float, int, Dict[str, Any]]] = {}

    def list_sessions(self, limit: int = 300, force: bool = False) -> List[Dict[str, Any]]:
        root = self.sessions_dir
        items: List[Dict[str, Any]] = []
        if not os.path.isdir(root):
            self._cache = items
            self._cache_mtime = 0.0
            return items

        # os.walk is cheap; parsing each jsonl header is not, so header results
        # are cached per file by (mtime, size). A directory mtime alone is not a
        # valid cache key: appending to an existing session never touches the
        # folder, which used to serve stale rows until restart.
        previous = self._file_cache
        fresh: Dict[str, Tuple[float, int, Dict[str, Any]]] = {}
        for dirpath, _dirnames, filenames in os.walk(root):
            for fn in filenames:
                if not fn.endswith(".jsonl"):
                    continue
                path = os.path.join(dirpath, fn)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                cached = previous.get(path)
                if (
                    not force
                    and cached is not None
                    and cached[0] == st.st_mtime
                    and cached[1] == st.st_size
                ):
                    meta = dict(cached[2])
                else:
                    meta = self._scan_header(path)
                fresh[path] = (st.st_mtime, st.st_size, meta)
                folder = os.path.basename(dirpath)
                cwd = meta.get("cwd") or _cwd_from_folder(folder)
                items.append(
                    {
                        "id": meta.get("id") or fn.split("_")[-1].replace(".jsonl", ""),
                        "file": fn,
                        "path": path,
                        "cwd": cwd,
                        "cwd_short": self._short_cwd(cwd),
                        "name": meta.get("name") or "",
                        "preview": meta.get("preview") or "（无用户消息）",
                        "messages": meta.get("messages", 0),
                        "user_messages": meta.get("user_messages", 0),
                        "assistant_messages": meta.get("assistant_messages", 0),
                        "provider": meta.get("provider") or "—",
                        "model": meta.get("model") or "—",
                        "tokens": meta.get("tokens", 0),
                        "size": st.st_size,
                        "size_h": _human_size(st.st_size),
                        "mtime": st.st_mtime,
                        "timestamp": meta.get("timestamp") or "",
                        "timestamp_h": _fmt_ts(meta.get("timestamp") or ""),
                        "modified_h": datetime.fromtimestamp(st.st_mtime).strftime(
                            "%Y-%m-%d %H:%M"
                        ),
                    }
                )

        self._file_cache = fresh
        items.sort(key=lambda x: x.get("mtime") or 0, reverse=True)
        self._cache = items
        try:
            self._cache_mtime = os.path.getmtime(root)
        except OSError:
            self._cache_mtime = 0.0
        return items[:limit] if limit and limit > 0 else items

    def _short_cwd(self, cwd: str) -> str:
        home = os.path.expanduser("~")
        try:
            if cwd.lower().startswith(home.lower()):
                return "~" + cwd[len(home) :]
        except Exception:
            pass
        if len(cwd) > 42:
            return "…" + cwd[-40:]
        return cwd

    def _scan_header(self, path: str) -> Dict[str, Any]:
        """Read first lines + light scan for stats without loading whole huge files fully if possible."""
        info: Dict[str, Any] = {
            "id": "",
            "cwd": "",
            "timestamp": "",
            "name": "",
            "preview": "",
            "messages": 0,
            "user_messages": 0,
            "assistant_messages": 0,
            "provider": "",
            "model": "",
            "tokens": 0,
        }
        first_user = ""
        last_provider = ""
        last_model = ""
        total_tokens = 0
        msg_count = 0
        user_count = 0
        asst_count = 0

        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                # cap scan for very large sessions
                for i, line in enumerate(f):
                    if i > 8000:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    t = obj.get("type")
                    if t == "session":
                        info["id"] = str(obj.get("id") or "")
                        info["cwd"] = str(obj.get("cwd") or "")
                        info["timestamp"] = str(obj.get("timestamp") or "")
                        if obj.get("name"):
                            info["name"] = str(obj.get("name"))
                    elif t == "session_info" or t == "session_name":
                        if obj.get("name"):
                            info["name"] = str(obj.get("name"))
                    elif t == "model_change":
                        last_provider = str(obj.get("provider") or last_provider)
                        last_model = str(obj.get("modelId") or obj.get("model") or last_model)
                    elif t == "message":
                        msg_count += 1
                        m = obj.get("message")
                        if not isinstance(m, dict):
                            m = {}
                        role = m.get("role")
                        if role == "user":
                            user_count += 1
                            if not first_user:
                                first_user = _extract_text(m.get("content"))[:120]
                        elif role == "assistant":
                            asst_count += 1
                            if m.get("provider"):
                                last_provider = str(m.get("provider"))
                            if m.get("model"):
                                last_model = str(m.get("model"))
                            usage = m.get("usage") or {}
                            if isinstance(usage, dict):
                                try:
                                    total_tokens += int(usage.get("totalTokens") or 0)
                                except (TypeError, ValueError):
                                    pass
        except Exception:
            pass

        info["preview"] = first_user.replace("\n", " ").strip()
        info["messages"] = msg_count
        info["user_messages"] = user_count
        info["assistant_messages"] = asst_count
        info["provider"] = last_provider
        info["model"] = last_model
        info["tokens"] = total_tokens
        return info

    def load_messages(self, path: str, limit: int = 200) -> List[Dict[str, Any]]:
        """Load message entries for preview (user/assistant only, truncated)."""
        out: List[Dict[str, Any]] = []
        if not path or not os.path.isfile(path):
            return out
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f):
                    if i > 12000:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    if obj.get("type") != "message":
                        continue
                    m = obj.get("message")
                    if not isinstance(m, dict):
                        m = {}
                    role = m.get("role") or ""
                    if role not in ("user", "assistant", "toolResult"):
                        continue
                    text = _extract_text(m.get("content"))
                    if role == "toolResult":
                        tool = m.get("toolName") or "tool"
                        text = f"[{tool}] {text}"
                    if len(text) > 800:
                        text = text[:800] + "…"
                    out.append(
                        {
                            "role": role,
                            "text": text,
                            "timestamp": obj.get("timestamp") or "",
                            "model": m.get("model") or "",
                            "provider": m.get("provider") or "",
                        }
                    )
        except Exception:
            pass
        # keep last N
        if len(out) > limit:
            out = out[-limit:]
        return out

    def _trash_dir(self) -> str:
        """~/.pi/agent/trash/<stamp>/ — deleted sessions leave the sessions tree."""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = os.path.join(self.paths.agent_dir, "trash", stamp)
        os.makedirs(path, exist_ok=True)
        return path

    def delete_session(self, path: str) -> bool:
        """Move a session to the trash folder, then drop its now-empty parent.

        The old code copied the file to ``<path>.bak`` next to the original: the
        private chat log stayed in ``sessions/`` (privacy leak) and the parent
        folder could never be removed. Moving it keeps a recoverable copy
        outside the sessions tree.
        """
        if not path or not os.path.isfile(path):
            return False
        try:
            dest_dir = self._trash_dir()
            dest = os.path.join(dest_dir, os.path.basename(path))
            if os.path.exists(dest):
                stem, ext = os.path.splitext(os.path.basename(path))
                dest = os.path.join(dest_dir, f"{stem}-{uuid.uuid4().hex[:6]}{ext}")
            try:
                shutil.move(path, dest)
            except (OSError, shutil.Error):
                return False  # keep the original file untouched
            self._file_cache.pop(path, None)
            parent = os.path.dirname(path)
            try:
                if parent and os.path.isdir(parent) and not os.listdir(parent):
                    os.rmdir(parent)
            except OSError:
                pass
            self._cache = None  # invalidate cache after deletion
            return True
        except OSError:
            return False

    def delete_sessions(self, paths: List[str]) -> int:
        n = 0
        for p in list(paths or []):
            if self.delete_session(p):
                n += 1
        return n

    def export_session(self, path: str, out_dir: Optional[str] = None) -> str:
        """Export a single session file to a portable .jsonl.

        Returns the output path, or raises on failure."""
        from platform_util import desktop_dir

        if not path or not os.path.isfile(path):
            raise FileNotFoundError("会话文件不存在")
        out_dir = out_dir or os.path.join(desktop_dir(), "pi-sessions-export")
        os.makedirs(out_dir, exist_ok=True)
        base = os.path.splitext(os.path.basename(path))[0]
        # keep the original timestamp prefix so import can restore order
        out_path = os.path.join(out_dir, base + ".jsonl")
        tmp = out_path + ".tmp"
        try:
            shutil.copy2(path, tmp)
            os.replace(tmp, out_path)  # atomic: never leaves a half-written export
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        return out_path

    def _session_folder_name(self, cwd: str) -> str:
        """Encode a cwd the way pi names session folders: --C--Users-name--."""
        text = str(cwd or "").strip()
        if not text:
            return ""
        encoded = text.replace(":", "-").replace("\\", "-").replace("/", "-")
        encoded = encoded.strip("-")
        return f"--{encoded}--" if encoded else ""

    def _cwd_from_session_file(self, path: str) -> str:
        """Read the cwd from the first JSONL session record (empty if absent)."""
        try:
            with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
                for _i, line in enumerate(f):
                    if _i > 20:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    if obj.get("type") == "session" and obj.get("cwd"):
                        return str(obj.get("cwd"))
        except OSError:
            pass
        return ""

    def import_session(self, src: str) -> str:
        """Import a session file (.jsonl / .json) back into the pi sessions dir.

        Returns the destination path, or raises on failure."""
        if not src or not os.path.isfile(src):
            raise FileNotFoundError("导入文件不存在")
        name = os.path.basename(src)
        if not name.endswith(".jsonl"):
            name = name + ".jsonl"
        # pi keeps sessions in sessions/<encoded cwd>/ — restore that layout so
        # the imported session shows up under its workspace instead of the root.
        folder = self._session_folder_name(self._cwd_from_session_file(src))
        dest_dir = os.path.join(self.sessions_dir, folder) if folder else self.sessions_dir
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, name)
        if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(dest)):
            raise ValueError("该文件已在会话目录中")
        # avoid clobber: append a short suffix if a file with the same name exists
        if os.path.exists(dest):
            stem, ext = os.path.splitext(name)
            dest = os.path.join(dest_dir, f"{stem}-{uuid.uuid4().hex[:6]}{ext}")
        tmp = dest + ".tmp"
        try:
            shutil.copy2(src, tmp)
            os.replace(tmp, dest)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        self._cache = None  # invalidate cache after import
        self._file_cache.pop(dest, None)
        return dest

    def open_sessions_dir(self) -> None:
        # imported lazily: platform_util must stay free of session_manager imports
        from platform_util import open_folder

        os.makedirs(self.sessions_dir, exist_ok=True)
        open_folder(self.sessions_dir)

    def open_path(self, path: str) -> None:
        from platform_util import open_path

        open_path(path)

    def resolve_pi_binary(self) -> str:
        """Locate pi CLI on PATH (or common npm / nvm locations)."""
        names = ("pi.cmd", "pi.exe", "pi") if os.name == "nt" else ("pi",)
        for name in names:
            found = shutil.which(name)
            if found:
                return found
        home = os.path.expanduser("~")
        nvm_root = os.path.join(home, ".nvm", "versions", "node")
        if os.path.isdir(nvm_root):
            try:
                def _ver_key(v: str):
                    # v24.8.0 -> (24, 8, 0)
                    s = v[1:] if v.startswith("v") else v
                    parts = []
                    for x in s.split("."):
                        try:
                            parts.append(int(x))
                        except Exception:
                            parts.append(0)
                    return tuple(parts)

                for ver in sorted(os.listdir(nvm_root), key=_ver_key, reverse=True):
                    for leaf in ("pi.cmd", "pi", "pi.exe"):
                        cand = os.path.join(nvm_root, ver, "bin", leaf)
                        if os.path.isfile(cand):
                            return cand
            except Exception:
                pass
        local_app = os.environ.get("LOCALAPPDATA", "") or os.path.join(home, "AppData", "Local")
        # npm prefix / custom global dirs (user's machine uses D:\\nodejs\\node_global)
        npm_dirs: List[str] = []
        for key in ("npm_config_prefix", "NPM_CONFIG_PREFIX", "PREFIX"):
            val = os.environ.get(key) or ""
            if val:
                npm_dirs.append(os.path.expanduser(val))
        npm_dirs.extend(
            [
                os.path.join(home, "AppData", "Roaming", "npm"),
                os.path.join(local_app, "npm"),
                os.path.join(local_app, "pnpm"),
                os.path.join(local_app, "Yarn", "bin"),
                os.path.join(home, "scoop", "shims"),
                r"D:\nodejs\node_global",
                r"C:\nodejs\node_global",
                os.path.join("D:\\", "nodejs", "node_global"),
            ]
        )
        # Also scan PATH entries that look like npm global bins
        for entry in (os.environ.get("PATH") or "").split(os.pathsep):
            e = entry.strip().strip('"')
            if not e:
                continue
            low = e.lower().replace("/", "\\")
            if "node_global" in low or low.endswith("\\npm") or "\\yarn\\bin" in low:
                npm_dirs.append(e)
        candidates: List[str] = [
            "/usr/local/bin/pi",
            "/opt/homebrew/bin/pi",
            os.path.join(home, ".local", "bin", "pi"),
        ]
        for d in npm_dirs:
            if not d:
                continue
            for leaf in ("pi.cmd", "pi.exe", "pi"):
                candidates.append(os.path.join(d, leaf))
        for c in candidates:
            try:
                if c and os.path.isfile(c):
                    return c
            except OSError:
                continue
        return "pi.cmd" if os.name == "nt" else "pi"

    def _pi_launch_command(self, extra_args: str = "") -> str:
        """Build a shell command that runs pi with PATH fixed for GUI terminals.

        Always emits cmd.exe-compatible syntax on Windows so every terminal host
        (cmd / Windows Terminal / PowerShell-via-cmd) can run pi.cmd reliably.

        Important: the returned string is a *raw* cmd.exe command line. Do not pass
        it through another list2cmdline quoting layer (see _launch_windows).
        """
        pi_bin = self.resolve_pi_binary()
        # Prefer absolute path so GUI-launched terminals don't depend on PATH
        if pi_bin and os.path.isfile(pi_bin):
            pi_bin = os.path.abspath(pi_bin)

        from platform_util import is_windows, shell_quote

        # On Windows, bare "pi" often fails in a fresh console; prefer pi.cmd.
        if is_windows() and pi_bin in ("pi", "pi.exe") and not os.path.isfile(pi_bin):
            pi_bin = "pi.cmd"

        if is_windows():
            # call is required for .cmd/.bat; keep path quoted once only.
            pi_q = shell_quote(pi_bin)
            if pi_bin.lower().endswith((".cmd", ".bat")) or os.path.basename(pi_bin).lower() in (
                "pi.cmd",
                "pi.bat",
            ):
                run = f"call {pi_q}"
            else:
                run = pi_q
            if extra_args:
                run = f"{run} {extra_args}"
            # Prepend pi's directory and node.exe directory so a fresh console works.
            path_dirs: List[str] = []
            pi_dir = os.path.dirname(pi_bin) if pi_bin and os.path.isfile(pi_bin) else ""
            if pi_dir and os.path.isdir(pi_dir):
                path_dirs.append(pi_dir)
            node = shutil.which("node") or shutil.which("node.exe")
            if not node:
                for cand in (
                    os.path.join(pi_dir, "node.exe") if pi_dir else "",
                    r"D:\nodejs\node.exe",
                    r"C:\Program Files\nodejs\node.exe",
                    os.path.join(os.path.dirname(pi_dir), "node.exe") if pi_dir else "",
                ):
                    if cand and os.path.isfile(cand):
                        node = cand
                        break
            if node and os.path.isfile(node):
                node_dir = os.path.dirname(os.path.abspath(node))
                if node_dir and node_dir not in path_dirs:
                    path_dirs.append(node_dir)
            if path_dirs:
                prefix = ";".join(path_dirs)
                return f'set "PATH={prefix};%PATH%" && {run}'
            return run

        pi_q = shell_quote(pi_bin)
        run = f"{pi_q} {extra_args}".rstrip() if extra_args else pi_q
        pi_dir = os.path.dirname(pi_bin) if pi_bin and os.path.isfile(pi_bin) else ""
        if pi_dir and os.path.isdir(pi_dir):
            return f'export PATH={shell_quote(pi_dir)}:"$PATH" && {run}'
        return run

    def resume_in_pi(
        self,
        path: str,
        cwd: Optional[str] = None,
        terminal: Optional[str] = None,
    ) -> str:
        """Open a terminal and run: pi --session <path> in the session workspace."""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError("会话文件不存在")
        work = (cwd or "").strip()
        if not work or not os.path.isdir(work):
            work = os.path.expanduser("~")

        from platform_util import launch_in_terminal, shell_quote

        session_path = os.path.abspath(path)
        cmd = self._pi_launch_command(f"--session {shell_quote(session_path)}")
        used = launch_in_terminal(cmd, cwd=work, terminal=terminal)
        return f"{cmd}  # terminal={used}"

    def start_in_pi(
        self,
        cwd: Optional[str] = None,
        terminal: Optional[str] = None,
    ) -> str:
        """Open a terminal and run plain `pi` in the chosen workspace directory."""
        work = (cwd or "").strip()
        if not work or not os.path.isdir(work):
            raise FileNotFoundError("工作目录不存在")
        work = os.path.abspath(work)

        from platform_util import launch_in_terminal

        pi_bin = self.resolve_pi_binary()
        # Soft-check: warn via exception only when an absolute path is missing.
        if os.path.isabs(pi_bin) and not os.path.isfile(pi_bin):
            raise FileNotFoundError(f"找不到 pi：{pi_bin}")

        cmd = self._pi_launch_command()
        used = launch_in_terminal(cmd, cwd=work, terminal=terminal)
        return f"{cmd}  # terminal={used} cwd={work}"
