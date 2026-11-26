#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Manage pi agent models.json providers / API keys / models / remote model fetch."""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import ssl
import threading
import urllib.error
import urllib.request
import webbrowser
from copy import deepcopy
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from pi_paths import PiPaths, discover_pi_paths

# Common OpenAI-compatible API types used by pi
API_TYPES = [
    ("openai-completions", "OpenAI Completions（常用）"),
    ("openai-responses", "OpenAI Responses"),
]

DEFAULT_CONTEXT_WINDOW = 200000

# Known model context windows (keywords -> tokens), matched in order.
# The first matching rule wins, so list more specific ids first.
CONTEXT_WINDOW_RULES = [
    # GPT / OpenAI
    ("gpt-4o", 128000),
    ("gpt-4.1", 128000),
    ("gpt-4", 128000),
    ("gpt-3.5", 16385),
    ("gpt-oss", 131072),
    ("gpt-5", 400000),
    ("o3", 200000),
    ("o4", 200000),
    ("o1", 200000),
    # Anthropic Claude
    ("claude-4", 200000),
    ("claude-3", 200000),
    ("claude", 200000),
    # Google Gemini
    ("gemini-3", 1000000),
    ("gemini-2.5", 1000000),
    ("gemini-2", 1000000),
    ("gemini-1.5", 1000000),
    ("gemini", 1000000),
    # DeepSeek
    ("deepseek", 128000),
    # Alibaba Qwen
    ("qwen", 131072),
    # Zhipu GLM
    ("glm", 128000),
    # xAI Grok
    ("grok-4", 256000),
    ("grok-3", 256000),
    ("grok-2", 131072),
    ("grok", 131072),
    # Moonshot Kimi
    ("kimi", 131072),
    ("moonshot", 131072),
    # Meta Llama
    ("llama-4", 1000000),
    ("llama-3", 131072),
    ("llama3", 131072),
    ("llama", 131072),
    # Others
    ("mistral", 131072),
    ("command-r", 131072),
    ("hunyuan", 131072),
    ("doubao", 131072),
    ("ernie", 131072),
    ("spark", 131072),
    ("yi-", 131072),
    ("phi-3", 131072),
    ("phi-4", 131072),
    ("internlm", 131072),
    ("granite", 131072),
]


def infer_context_window(model_id: str) -> int:
    """Guess the context window for a known model id; falls back to default."""
    mid = (model_id or "").strip().lower()
    if not mid:
        return DEFAULT_CONTEXT_WINDOW
    for keyword, ctx in CONTEXT_WINDOW_RULES:
        if keyword in mid:
            return ctx
    return DEFAULT_CONTEXT_WINDOW


def _parse_remote_context_window(m: Any) -> Optional[int]:
    """Extract a context-window value from a remote model object (best effort)."""
    if not isinstance(m, dict):
        return None
    for key in (
        "contextWindow", "context_window", "contextLength", "context_length",
        "maxContextTokens", "max_context_tokens", "contextTokens", "context_tokens",
        "ctx", "context", "maxInputTokens", "max_input_tokens", "maxContext",
    ):
        val = m.get(key)
        if val is None:
            continue
        try:
            ival = int(val)
            if ival > 0:
                return ival
        except (TypeError, ValueError):
            pass
    return None


class APIConfig:
    def __init__(self, paths: Optional[PiPaths] = None) -> None:
        self.paths = paths or discover_pi_paths()
        self.config_file = self.paths.models_file
        self.data: Dict[str, Any] = {"providers": {}}
        self._lock = threading.Lock()
        self.reload()

    def reload(self) -> None:
        self.data = {"providers": {}}
        if os.path.isfile(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    providers = raw.get("providers", {})
                    if not isinstance(providers, dict):
                        providers = {}
                    self.data = raw
                    self.data["providers"] = providers
            except Exception:
                self.data = {"providers": {}}
        else:
            os.makedirs(os.path.dirname(self.config_file) or ".", exist_ok=True)

    def save(self) -> None:
        with self._lock:
            os.makedirs(os.path.dirname(self.config_file) or ".", exist_ok=True)
            if os.path.isfile(self.config_file):
                try:
                    shutil.copy2(self.config_file, self.config_file + ".bak")
                except Exception:
                    pass
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
                f.write("\n")

    @property
    def providers(self) -> Dict[str, Any]:
        return self.data.setdefault("providers", {})

    def list_providers(self) -> List[Dict[str, Any]]:
        result: List[Dict[str, Any]] = []
        for name, info in self.providers.items():
            if not isinstance(info, dict):
                info = {}
            models = self._normalize_models(info.get("models"))
            key = str(info.get("apiKey") or "")
            result.append(
                {
                    "name": name,
                    "api": info.get("api", "openai-completions"),
                    "apiKey": key,
                    "baseUrl": info.get("baseUrl", ""),
                    "modelCount": len(models),
                    "models": models,
                    "hasKey": bool(key.strip()),
                }
            )
        return result

    def get_provider(self, name: str) -> Dict[str, Any]:
        return deepcopy(self.providers.get(name, {}))

    @staticmethod
    def _safe_int(value: Any, default: int) -> int:
        try:
            if value is None or value is False:
                return default
            return int(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _is_official_openai_base(base_url: str) -> bool:
        u = (base_url or "").strip().lower()
        return "api.openai.com" in u

    @classmethod
    def default_compat_for_provider(cls, base_url: str, api: str = "openai-completions") -> Optional[Dict[str, Any]]:
        """Safe compat for third-party OpenAI-compatible gateways.

        pi treats unknown hosts like official OpenAI and may send fields such as
        ``prompt_cache_retention`` / ``store`` / ``developer`` role. Many Chinese
        gateways reject unknown fields with HTTP 400 (often shown by the SDK as
        "400 status code (no body)").
        """
        api = (api or "openai-completions").strip()
        if api != "openai-completions":
            return None
        if cls._is_official_openai_base(base_url):
            return None
        return {
            "supportsStore": False,
            "supportsDeveloperRole": False,
            "supportsLongCacheRetention": False,
        }

    def _normalize_model(
        self,
        m: Any,
        default_compat: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        if isinstance(m, str) and m.strip():
            mid = m.strip()
            out: Dict[str, Any] = {
                "id": mid,
                "name": mid,
                "contextWindow": infer_context_window(mid),
                "reasoning": True,
            }
            if default_compat:
                out["compat"] = deepcopy(default_compat)
            return out
        if not (isinstance(m, dict) and m.get("id")):
            return None
        mid = str(m.get("id"))
        out = {
            "id": mid,
            "name": str(m.get("name") or m.get("id")),
            "contextWindow": self._safe_int(
                m.get("contextWindow"), infer_context_window(mid),
            ),
            "reasoning": bool(m.get("reasoning", True)),
        }
        if m.get("maxTokens") is not None:
            out["maxTokens"] = self._safe_int(m.get("maxTokens"), 16384)
        # Preserve optional pi model fields
        for key in ("headers", "thinkingLevelMap"):
            if isinstance(m.get(key), dict) and m.get(key):
                out[key] = deepcopy(m[key])
        if isinstance(m.get("input"), list) and m.get("input"):
            out["input"] = deepcopy(m["input"])
        compat = m.get("compat")
        if isinstance(compat, dict) and compat:
            out["compat"] = deepcopy(compat)
        elif default_compat:
            out["compat"] = deepcopy(default_compat)
        return out

    def _normalize_models(
        self,
        models: Any,
        default_compat: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        if not isinstance(models, list):
            return out
        for m in models:
            nm = self._normalize_model(m, default_compat=default_compat)
            if nm:
                out.append(nm)
        return out

    def list_models(self, provider: str) -> List[Dict[str, Any]]:
        info = self.providers.get(provider, {})
        if not isinstance(info, dict):
            return []
        default_compat = self.default_compat_for_provider(
            str(info.get("baseUrl") or ""),
            str(info.get("api") or "openai-completions"),
        )
        return self._normalize_models(info.get("models"), default_compat=default_compat)

    def upsert_provider(
        self,
        name: str,
        api_key: str,
        base_url: str = "",
        api: str = "openai-completions",
        models: Optional[List[Dict[str, Any]]] = None,
        keep_existing_models: bool = True,
    ) -> None:
        name = (name or "").strip()
        if not name:
            raise ValueError("提供商名称不能为空")
        existing = self.providers.get(name, {})
        if not isinstance(existing, dict):
            existing = {}

        entry: Dict[str, Any] = deepcopy(existing)
        api = (api or entry.get("api") or "openai-completions").strip()
        if api not in ("openai-completions", "openai-responses"):
            # still allow known pi types if user somehow has them
            pass
        entry["api"] = api
        if api_key is not None and str(api_key).strip():
            entry["apiKey"] = str(api_key).strip()
        elif "apiKey" not in entry:
            entry["apiKey"] = ""
        if base_url is not None:
            entry["baseUrl"] = str(base_url).strip()
        if models is not None:
            entry["models"] = models
        elif not keep_existing_models or "models" not in entry:
            entry["models"] = entry.get("models") or []
        if "headers" not in entry:
            entry["headers"] = {"User-Agent": "pi-Manager/1.0"}
        # Ensure third-party OpenAI-compatible providers get safe model.compat
        default_compat = self.default_compat_for_provider(
            str(entry.get("baseUrl") or ""),
            str(entry.get("api") or "openai-completions"),
        )
        entry["models"] = self._normalize_models(entry.get("models"), default_compat=default_compat)
        self.providers[name] = entry
        self.save()

    def remove_provider(self, name: str) -> bool:
        if name in self.providers:
            del self.providers[name]
            self.save()
            return True
        return False

    def add_model(
        self,
        provider: str,
        model_id: str,
        model_name: str = "",
        context_window: Optional[int] = None,
        reasoning: bool = True,
    ) -> None:
        provider = (provider or "").strip()
        model_id = (model_id or "").strip()
        if not provider:
            raise ValueError("请先选择提供商")
        if not model_id:
            raise ValueError("模型 ID 不能为空")
        if provider not in self.providers:
            raise ValueError(f"未找到提供商: {provider}")
        info = self.providers[provider]
        default_compat = self.default_compat_for_provider(
            str(info.get("baseUrl") or ""),
            str(info.get("api") or "openai-completions"),
        )
        models = self._normalize_models(info.get("models"), default_compat=default_compat)
        for m in models:
            if m["id"] == model_id:
                raise ValueError(f"模型已存在: {model_id}")
        models.append(
            self._normalize_model(
                {
                    "id": model_id,
                    "name": (model_name or model_id).strip(),
                    "contextWindow": self._safe_int(
                        context_window, infer_context_window(model_id),
                    ),
                    "reasoning": bool(reasoning),
                },
                default_compat=default_compat,
            )
        )
        self.providers[provider]["models"] = models
        self.save()

    def add_models_bulk(
        self,
        provider: str,
        model_ids: List[Any],
    ) -> int:
        """Add multiple models; skip duplicates. Returns added count.
        Accepts model ids (str) or model dicts ({id, name?, contextWindow?})."""
        if provider not in self.providers:
            raise ValueError(f"未找到提供商: {provider}")
        info = self.providers[provider]
        default_compat = self.default_compat_for_provider(
            str(info.get("baseUrl") or ""),
            str(info.get("api") or "openai-completions"),
        )
        models = self._normalize_models(info.get("models"), default_compat=default_compat)
        existing = {m["id"] for m in models}
        added = 0
        for item in model_ids:
            if isinstance(item, dict):
                mid = str(item.get("id") or "").strip()
                ctx = item.get("contextWindow")
                name = str(item.get("name") or mid).strip()
            else:
                mid = (item or "").strip()
                ctx = None
                name = mid
            if not mid or mid in existing:
                continue
            models.append(
                self._normalize_model(
                    {
                        "id": mid,
                        "name": name,
                        "contextWindow": ctx
                            if ctx is not None else infer_context_window(mid),
                        "reasoning": True,
                    },
                    default_compat=default_compat,
                )
            )
            existing.add(mid)
            added += 1
        if added:
            self.providers[provider]["models"] = models
            self.save()
        return added

    def remove_model(self, provider: str, model_id: str) -> bool:
        if provider not in self.providers:
            return False
        models = self._normalize_models(self.providers[provider].get("models"))
        new_models = [m for m in models if m["id"] != model_id]
        if len(new_models) == len(models):
            return False
        self.providers[provider]["models"] = new_models
        self.save()
        return True

    def remove_models_not_in(self, provider: str, keep_ids: List[Any]) -> List[str]:
        """移除 provider 下不在 keep_ids 中的模型（远端已下架/失效）。

        Returns the list of removed model ids.
        """
        provider = (provider or "").strip()
        if provider not in self.providers:
            return []
        keep = {str(i).strip() for i in (keep_ids or []) if str(i).strip()}
        models = self._normalize_models(self.providers[provider].get("models"))
        removed = [m["id"] for m in models if m["id"] not in keep]
        if not removed:
            return []
        self.providers[provider]["models"] = [m for m in models if m["id"] in keep]
        self.save()
        return removed

    def get_model_field(self, provider: str, model_id: str, field: str) -> Any:
        """读取模型指定字段；字段不存在时返回 None。"""
        provider = (provider or "").strip()
        model_id = (model_id or "").strip()
        if provider not in self.providers:
            raise ValueError(f"未找到提供商: {provider}")
        models = self._normalize_models(self.providers[provider].get("models"))
        for m in models:
            if m["id"] == model_id:
                return deepcopy(m.get(field))
        raise ValueError(f"未找到模型: {model_id}")

    def set_model_field(self, provider: str, model_id: str, field: str, value: Any) -> None:
        """更新模型指定字段并保存；值未变化时不写盘。"""
        provider = (provider or "").strip()
        model_id = (model_id or "").strip()
        if not provider or not model_id:
            raise ValueError("提供商与模型 ID 不能为空")
        if provider not in self.providers:
            raise ValueError(f"未找到提供商: {provider}")
        models = self._normalize_models(self.providers[provider].get("models"))
        for m in models:
            if m["id"] == model_id:
                if value is None:
                    if field in m:
                        del m[field]
                        self.providers[provider]["models"] = models
                        self.save()
                    return
                if m.get(field) == value:
                    return
                m[field] = deepcopy(value)
                self.providers[provider]["models"] = models
                self.save()
                return
        raise ValueError(f"未找到模型: {model_id}")
    def open_provider_site(self, provider: str) -> str:
        info = self.providers.get(provider, {})
        if not isinstance(info, dict):
            raise ValueError("未找到提供商")
        url = str(info.get("baseUrl") or "").strip()
        if not url:
            raise ValueError("该提供商没有 Base URL")
        if not url.startswith("http://") and not url.startswith("https://"):
            url = "https://" + url
        try:
            parsed = urlparse(url)
            root = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else url
        except Exception:
            root = url
        webbrowser.open(root)
        return root

    def open_url(self, url: str) -> str:
        url = (url or "").strip()
        if not url:
            raise ValueError("URL 为空")
        if not url.startswith("http://") and not url.startswith("https://"):
            url = "https://" + url
        webbrowser.open(url)
        return url

    @staticmethod
    def _models_endpoint(base_url: str) -> str:
        base = (base_url or "").strip().rstrip("/")
        if not base:
            raise ValueError("Base URL 为空")
        if not base.startswith("http://") and not base.startswith("https://"):
            base = "https://" + base
        # if already ends with /models
        if base.endswith("/models"):
            return base
        # common: .../v1 -> .../v1/models
        return base + "/models"

    def ensure_compat_all(self) -> int:
        """Backfill safe compat onto third-party openai-completions models. Returns changed providers."""
        changed = 0
        for name, info in list(self.providers.items()):
            if not isinstance(info, dict):
                continue
            default_compat = self.default_compat_for_provider(
                str(info.get("baseUrl") or ""),
                str(info.get("api") or "openai-completions"),
            )
            if not default_compat:
                continue
            models = info.get("models")
            if not isinstance(models, list):
                continue
            new_models = self._normalize_models(models, default_compat=default_compat)
            if new_models != models:
                info["models"] = new_models
                changed += 1
        if changed:
            self.save()
        return changed

    def fetch_remote_models(
        self,
        base_url: str,
        api_key: str = "",
        timeout: float = 20.0,
    ) -> List[Dict[str, str]]:
        """
        Fetch model list from OpenAI-compatible GET /models.
        Returns list of {id, name, contextWindow?}."""
        url = self._models_endpoint(base_url)
        headers = {
            "User-Agent": "pi-Manager/1.0",
            "Accept": "application/json",
        }
        if api_key and api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"

        req = urllib.request.Request(url, headers=headers, method="GET")
        ctx = ssl.create_default_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            raise ValueError(f"HTTP {e.code}: {body or e.reason}") from e
        except urllib.error.URLError as e:
            raise ValueError(f"网络错误: {e.reason}") from e
        except Exception as e:
            raise ValueError(str(e)) from e

        try:
            data = json.loads(raw)
        except Exception as e:
            raise ValueError("返回不是有效 JSON") from e

        items: List[Any] = []
        if isinstance(data, dict):
            if isinstance(data.get("data"), list):
                items = data["data"]
            elif isinstance(data.get("models"), list):
                items = data["models"]
            elif isinstance(data.get("result"), list):
                items = data["result"]
        elif isinstance(data, list):
            items = data

        result: List[Dict[str, str]] = []
        seen = set()
        for it in items:
            if isinstance(it, str):
                mid = it.strip()
                name = mid
                ctx = None
            elif isinstance(it, dict):
                mid = str(it.get("id") or it.get("model") or it.get("name") or "").strip()
                name = str(it.get("name") or mid).strip()
                ctx = _parse_remote_context_window(it)
            else:
                continue
            if not mid or mid in seen:
                continue
            seen.add(mid)
            entry: Dict[str, Any] = {"id": mid, "name": name}
            if ctx is not None:
                entry["contextWindow"] = ctx
            result.append(entry)

        result.sort(key=lambda x: x["id"].lower())
        if not result:
            raise ValueError("未解析到任何模型，请确认 Base URL 与 API Key 是否正确")
        return result

    def ping_model(
        self,
        base_url: str,
        api_key: str,
        api_type: str,
        model_id: str,
        timeout: float = 30.0,
    ) -> Dict[str, Any]:
        """Send a minimal request to verify provider/model reachability.

        Returns {ok, status, latency_ms, detail, model}.
        """
        import time

        base = (base_url or "").strip().rstrip("/")
        if not base:
            raise ValueError("Base URL 为空")
        if not base.startswith(("http://", "https://")):
            base = "https://" + base
        key = (api_key or "").strip()

        headers = {
            "User-Agent": "pi-Manager/1.0",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if key:
            headers["Authorization"] = f"Bearer {key}"

        if api_type == "openai-responses":
            endpoint = "/responses"
            url = base if base.endswith(endpoint) else base + endpoint
            body: Dict[str, Any] = {
                "model": model_id,
                "input": "ping",
                "max_output_tokens": 64,
            }
        else:
            endpoint = "/chat/completions"
            url = base if base.endswith(endpoint) else base + endpoint
            body = {
                "model": model_id,
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 64,
                "stream": False,
            }

        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        ctx = ssl.create_default_context()
        start = time.time()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                status = resp.getcode()
                raw = resp.read().decode("utf-8", errors="replace")
                latency = int((time.time() - start) * 1000)
                detail = self._extract_ping_detail(raw, api_type)
                return {
                    "ok": True,
                    "status": status,
                    "latency_ms": latency,
                    "detail": detail,
                    "model": model_id,
                }
        except urllib.error.HTTPError as e:
            latency = int((time.time() - start) * 1000)
            body_err = ""
            try:
                body_err = e.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            return {
                "ok": False,
                "status": e.code,
                "latency_ms": latency,
                "detail": body_err or str(e.reason),
                "model": model_id,
            }
        except urllib.error.URLError as e:
            latency = int((time.time() - start) * 1000)
            return {
                "ok": False,
                "status": 0,
                "latency_ms": latency,
                "detail": f"网络错误: {e.reason}",
                "model": model_id,
            }
        except Exception as e:
            latency = int((time.time() - start) * 1000)
            return {
                "ok": False,
                "status": 0,
                "latency_ms": latency,
                "detail": str(e),
                "model": model_id,
            }

    @staticmethod
    def _extract_ping_detail(raw: str, api_type: str) -> str:
        """Pull a short content snippet from a ping response."""
        try:
            data = json.loads(raw)
        except Exception:
            return (raw or "").strip()[:200]
        try:
            # Try completions-style choices first (many proxies return this even for /responses)
            choices = data.get("choices")
            if isinstance(choices, list) and choices:
                msg = choices[0].get("message") or {}
                txt = msg.get("content")
                if txt:
                    return str(txt).strip()[:200]
                # reasoning models may put everything in reasoning_content
                txt = msg.get("reasoning_content") or msg.get("reasoning")
                if txt:
                    return "(思考) " + str(txt).strip()[:200]
            # Try responses-style output
            out = data.get("output")
            if isinstance(out, list):
                for item in out:
                    if not isinstance(item, dict):
                        continue
                    content = item.get("content")
                    if isinstance(content, list):
                        for c in content:
                            if isinstance(c, dict):
                                txt = c.get("text") or c.get("output_text")
                                if txt:
                                    return str(txt).strip()[:200]
            txt = data.get("output_text")
            if txt:
                return str(txt).strip()[:200]
        except Exception:
            pass
        return ""


def get_device_info(paths: Optional[PiPaths] = None) -> List[Dict[str, str]]:
    paths = paths or discover_pi_paths()
    try:
        hostname = socket.gethostname()
    except Exception:
        hostname = "—"
    # Fast local IP via UDP connect (no DNS timeout hang)
    ip = "—"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
    except Exception:
        try:
            s.close()
        except Exception:
            pass

    uname = platform.uname()
    items = [
        {"label": "主机名", "value": hostname},
        {"label": "本机 IP", "value": ip},
        {"label": "系统", "value": f"{uname.system} {uname.release}"},
        {"label": "版本", "value": uname.version},
        {"label": "架构", "value": uname.machine or platform.machine()},
        {"label": "处理器", "value": uname.processor or platform.processor() or "—"},
        {"label": "Python", "value": platform.python_version()},
        {"label": "用户目录", "value": os.path.expanduser("~")},
        {"label": "pi 根目录", "value": paths.root},
        {"label": "agent 目录", "value": paths.agent_dir},
        {"label": "models.json", "value": paths.models_file},
        {"label": "settings.json", "value": paths.settings_file},
        {"label": "packages 目录", "value": paths.packages_dir},
    ]
    return items
