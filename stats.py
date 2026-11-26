#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Scan pi session jsonl files and aggregate usage statistics."""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from pi_paths import PiPaths, discover_pi_paths


def _day_key(ts: Any) -> str:
    """Normalise an ISO timestamp (or epoch-ish string) to a YYYY-MM-DD key."""
    s = str(ts or "").strip()
    if len(s) >= 10 and s[4:5] == "-" and s[7:8] == "-":
        return s[:10]
    return ""


def _safe_mtime(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


class StatsManager:
    """Aggregate per-model / per-provider / per-day stats from session jsonl."""

    def __init__(self, paths: Optional[PiPaths] = None) -> None:
        self.paths = paths or discover_pi_paths()
        self.sessions_dir = os.path.join(self.paths.agent_dir, "sessions")
        self._cache: Optional[Dict[str, Any]] = None
        self._cache_sig_value = ""


    # ── helpers ──────────────────────────────────────────────────

    def _iter_session_files(self) -> List[str]:
        """Return absolute paths of all jsonl session files."""
        out: List[str] = []
        if not os.path.isdir(self.sessions_dir):
            return out
        for root, _dirs, files in os.walk(self.sessions_dir):
            for fn in files:
                if fn.endswith(".jsonl"):
                    out.append(os.path.join(root, fn))
        return out

    def _cache_sig(self) -> str:
        """Content-derived cache key: file paths + sizes + mtimes (handles subdir changes)."""
        try:
            parts = []
            for root, _dirs, files in os.walk(self.sessions_dir):
                for fn in files:
                    if fn.endswith(".jsonl"):
                        p = os.path.join(root, fn)
                        try:
                            st = os.stat(p)
                            parts.append(f"{p}|{st.st_size}|{st.st_mtime:.0f}")
                        except OSError:
                            parts.append(p)
            parts.sort()
            return "|".join(parts)
        except Exception:
            return ""

    # ── aggregation ──────────────────────────────────────────────

    def collect(self, max_files: int = 0, force: bool = False) -> Dict[str, Any]:
        """Scan all sessions and return aggregated stats.

        Results are cached by a content-derived key (file paths + sizes) for fast repeated access.
        """
        if not force and self._cache is not None:
            try:
                if self._cache_sig() == self._cache_sig_value:
                    return self._cache
            except Exception:
                pass

        files = self._iter_session_files()
        # newest first so a max_files cap keeps the most recent sessions
        files.sort(key=_safe_mtime, reverse=True)
        if max_files and max_files > 0:
            files = files[:max_files]

        daily: Dict[str, Dict[str, int]] = defaultdict(lambda: {"requests": 0, "tokens": 0, "errors": 0})
        by_prov: Dict[str, Dict[str, int]] = defaultdict(lambda: {"requests": 0, "tokens": 0, "errors": 0})
        by_model: Dict[str, Dict[str, Any]] = {}

        totals = {"requests": 0, "tokens": 0, "errors": 0, "sessions": 0}
        recent: List[Dict[str, Any]] = []

        for fpath in files:
            (
                _cwd, _name, _provider, _model,
                reqs, tokens, errs, date_str, daily_map,
            ) = self._scan_one(fpath)
            if reqs == 0 and tokens == 0:
                continue

            totals["requests"] += reqs
            totals["tokens"] += tokens
            totals["errors"] += errs
            totals["sessions"] += 1

            if daily_map:
                for day, slot in daily_map.items():
                    daily[day]["requests"] += slot[0]
                    daily[day]["tokens"] += slot[1]
                    daily[day]["errors"] += slot[2]
            elif date_str:
                d = date_str[:10]  # YYYY-MM-DD
                daily[d]["requests"] += reqs
                daily[d]["tokens"] += tokens
                daily[d]["errors"] += errs

            if _provider:
                by_prov[_provider]["requests"] += reqs
                by_prov[_provider]["tokens"] += tokens
                by_prov[_provider]["errors"] += errs

            if _model:
                key = f"{_provider or '?'}|{_model}"
                if key not in by_model:
                    by_model[key] = {"model": _model, "provider": _provider or "?", "requests": 0, "tokens": 0, "errors": 0}
                by_model[key]["requests"] += reqs
                by_model[key]["tokens"] += tokens
                by_model[key]["errors"] += errs

            recent.append({
                "file": os.path.basename(fpath),
                "cwd": _cwd,
                "name": _name,
                "model": _model,
                "provider": _provider,
                "requests": reqs,
                "tokens": tokens,
                "date": date_str,
            })

        # Sort — by_day must be chronological (chart draws left→right)
        daily_sorted = sorted(
            [{"date": k, **v} for k, v in daily.items()],
            key=lambda x: x["date"],
        )[-60:]
        prov_sorted = sorted(
            [{"provider": k, **v} for k, v in by_prov.items()],
            key=lambda x: x["requests"], reverse=True,
        )
        model_sorted = sorted(
            by_model.values(),
            key=lambda x: x["requests"], reverse=True,
        )
        recent.sort(key=lambda x: x.get("date", ""), reverse=True)

        result = {
            "totals": totals,
            "by_day": daily_sorted,
            "by_provider": prov_sorted,
            "by_model": model_sorted,
            "recent_sessions": recent[:50],
        }
        self._cache = result
        self._cache_sig_value = self._cache_sig()
        return result

    def _scan_one(self, path: str) -> Tuple[str, str, str, str, int, int, int, str]:
        """Scan a single jsonl, return (cwd, name, last_provider, last_model, requests, tokens, errors, date)."""
        cwd = ""
        session_name = ""
        last_provider = ""
        last_model = ""
        date_str = ""
        requests = 0
        tokens = 0
        errors = 0
        # date → [requests, tokens, errors] — per-message attribution so a
        # session that spans several days is not dumped on its first day.
        daily_map: Dict[str, list] = {}

        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f):
                    if i > 20000:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    t = obj.get("type")
                    if t == "session":
                        cwd = str(obj.get("cwd") or "")
                        session_name = str(obj.get("name") or "")
                        ts = obj.get("timestamp")
                        if ts:
                            date_str = str(ts)
                    elif t == "model_change":
                        last_provider = str(obj.get("provider") or last_provider)
                        last_model = str(obj.get("modelId") or obj.get("model") or last_model)
                    elif t == "message":
                        m = obj.get("message") or {}
                        role = m.get("role")
                        ts = obj.get("timestamp")
                        day = _day_key(ts)
                        if day:
                            date_str = str(ts)  # last activity wins for the list view
                        if role == "assistant":
                            requests += 1
                            if m.get("provider"):
                                last_provider = str(m.get("provider"))
                            if m.get("model"):
                                last_model = str(m.get("model"))
                            usage = m.get("usage") or {}
                            msg_tokens = 0
                            if isinstance(usage, dict):
                                try:
                                    msg_tokens = int(usage.get("totalTokens") or 0)
                                except (TypeError, ValueError):
                                    msg_tokens = 0
                            tokens += msg_tokens
                            is_error = m.get("stopReason") == "error"
                            if is_error:
                                errors += 1
                            if day:
                                slot = daily_map.setdefault(day, [0, 0, 0])
                                slot[0] += 1
                                slot[1] += msg_tokens
                                slot[2] += 1 if is_error else 0
        except Exception:
            pass

        return (
            cwd, session_name, last_provider, last_model,
            requests, tokens, errors, date_str, daily_map,
        )

    def get_quick_stats(self) -> Dict[str, Any]:
        """Lightweight stats for the dashboard (cached ~3s by dir mtime)."""
        cache = getattr(self, "_quick_cache", None)
        now_ts = datetime.now(timezone.utc).timestamp()
        try:
            dir_mtime = os.path.getmtime(self.sessions_dir) if os.path.isdir(self.sessions_dir) else 0.0
        except Exception:
            dir_mtime = 0.0
        if (
            cache
            and cache.get("dir_mtime") == dir_mtime
            and (now_ts - cache.get("at", 0)) < 3.0
        ):
            return cache["data"]

        files = self._iter_session_files()
        total_sessions = len(files)
        # Count providers and models from models.json
        models_path = self.paths.models_file
        provider_count = 0
        model_count = 0
        try:
            if os.path.isfile(models_path):
                with open(models_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                providers = data.get("providers") or {}
                provider_count = len(providers)
                for _name, info in providers.items():
                    if isinstance(info, dict):
                        models = info.get("models") or []
                        model_count += len(models) if isinstance(models, list) else 0
        except Exception:
            pass

        # Count recent sessions (last 7 days)
        recent_sessions = 0
        now = datetime.now(timezone.utc)
        try:
            for fpath in files:
                mtime = os.path.getmtime(fpath)
                age_days = (now.timestamp() - mtime) / 86400.0
                if age_days <= 7:
                    recent_sessions += 1
        except Exception:
            pass

        data = {
            "provider_count": provider_count,
            "model_count": model_count,
            "total_sessions": total_sessions,
            "recent_sessions": recent_sessions,
        }
        self._quick_cache = {"data": data, "dir_mtime": dir_mtime, "at": now_ts}
        return data