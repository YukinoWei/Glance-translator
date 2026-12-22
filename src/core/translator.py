"""Multi-protocol streaming LLM translation engine with Keep-Alive pool, model discovery,
thinking effort control, HTTP 400 auto-fallback, and thread-safe LRU cache."""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict
from typing import Callable, Dict, List, Optional, Set, Tuple

import httpx

from .config import (
    PROTOCOL_SHORT,
    THINKING_SHORT,
    ServiceProfile,
    get_protocol_spec,
    is_llm_protocol,
    normalize_endpoint_url,
    normalize_models_list_url,
)
from .pot_providers import (
    build_zhipu_auth_header,
    get_pot_endpoint_hint,
    translate_pot_service,
)


_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def build_system_prompt(
    text: str, target_language: str = "auto", custom_prompt: str = ""
) -> str:
    if custom_prompt.strip():
        return custom_prompt.strip()
    if target_language == "auto":
        cjk = len(_CJK_RE.findall(text))
        non_space = max(1, len(re.sub(r"\s+", "", text)))
        if (cjk / non_space) > 0.35:
            return "Translate Chinese into natural, idiomatic English. Output ONLY the translation."
        return "将输入内容准确翻译为自然流畅的简体中文，只输出译文本身，不加解释或引号。"

    names = {
        "zh-CN": "简体中文",
        "en": "English",
        "ja": "日本語",
        "ko": "한국어",
        "fr": "Français",
        "de": "Deutsch",
    }
    target = names.get(target_language, target_language)
    return f"Translate into {target}. Output ONLY the translation."


class ThinkTagFilter:
    """Streaming filter that strips <think>...</think> blocks from reasoning models."""

    def __init__(self) -> None:
        self._buf = ""
        self._in_think = False

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        self._buf += chunk
        out: list[str] = []
        while self._buf:
            if self._in_think:
                idx = self._buf.find("</think>")
                if idx == -1:
                    if len(self._buf) > 8:
                        self._buf = self._buf[-8:]
                    break
                self._buf = self._buf[idx + len("</think>") :].lstrip("\r\n")
                self._in_think = False
            else:
                idx = self._buf.find("<think>")
                if idx != -1:
                    if idx > 0:
                        out.append(self._buf[:idx])
                    self._buf = self._buf[idx + len("<think>") :]
                    self._in_think = True
                else:
                    partial = 0
                    tag = "<think>"
                    for i in range(1, len(tag)):
                        if self._buf.endswith(tag[:i]):
                            partial = i
                    if partial:
                        safe = self._buf[:-partial]
                        if safe:
                            out.append(safe)
                        self._buf = self._buf[-partial:]
                    else:
                        out.append(self._buf)
                        self._buf = ""
                    break
        return "".join(out)

    def flush(self) -> str:
        if self._in_think:
            self._buf = ""
            return ""
        rem = self._buf
        self._buf = ""
        return rem


class TranslationCache:
    """Thread-safe LRU cache keyed by (text, target_lang, protocol, base_url, model, effort, prompt)."""

    def __init__(self, max_size: int = 512) -> None:
        self._max_size = max_size
        self._lock = threading.Lock()
        self._data: OrderedDict[Tuple[str, ...], str] = OrderedDict()

    def get(self, key: Tuple[str, ...]) -> Optional[str]:
        with self._lock:
            val = self._data.get(key)
            if val is not None:
                self._data.move_to_end(key)
            return val

    def put(self, key: Tuple[str, ...], value: str) -> None:
        if not value:
            return
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self._max_size:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


def format_http_error(status_code: int, body_text: str) -> str:
    detail = ""
    try:
        parsed = json.loads(body_text)
        err = parsed.get("error")
        if isinstance(err, dict):
            detail = str(err.get("message") or "")
        elif isinstance(err, str):
            detail = err
        elif isinstance(parsed.get("message"), str):
            detail = parsed["message"]
    except Exception:
        detail = body_text.strip()[:160]

    hints = {
        400: "请求参数错误 (400)",
        401: "API Key 无效或未授权 (401)",
        403: "无权限访问该模型或接口 (403)",
        404: "接口地址、协议或模型名称不存在 (404)",
        429: "请求频率超限或额度不足 (429)",
        500: "模型服务端内部错误 (500)",
        502: "上游网关错误 (502)",
        503: "模型服务暂时不可用 (503)",
    }
    base = hints.get(status_code, f"API 请求失败 (HTTP {status_code})")
    return f"{base}：{detail[:160]}" if detail else base


def _resolve_proxy(endpoint: str, proxy_mode: str) -> Optional[str]:
    if proxy_mode == "direct":
        return None
    parsed = urllib.parse.urlparse(endpoint)
    host = (parsed.hostname or "").lower()
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        return None

    proxies = urllib.request.getproxies()
    no_proxy = proxies.get("no", "")
    if no_proxy:
        for entry in no_proxy.split(","):
            token = entry.strip().strip("[]").lower()
            if not token:
                continue
            if token == "*" or host == token or host.endswith("." + token.lstrip(".")):
                return None

    proxy_url = proxies.get(parsed.scheme.lower()) or proxies.get("all") or proxies.get("http")
    if not proxy_url:
        return None
    proxy_url = proxy_url.strip()
    if not proxy_url:
        return None
    if "://" not in proxy_url:
        proxy_url = f"http://{proxy_url}"
    if not proxy_url.lower().startswith(("http://", "https://", "socks5://", "socks5h://")):
        return None
    return proxy_url


def build_protocol_request(
    service: ServiceProfile,
    text: str,
    target_language: str,
    custom_prompt: str,
    include_thinking: bool = True,
) -> Tuple[dict[str, str], dict]:
    system_prompt = build_system_prompt(text, target_language, custom_prompt)
    protocol = service.api_protocol
    effort = service.thinking_effort if service.thinking_effort in ("off", "low", "medium", "high") else "low"

    if protocol == "openai_responses":
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        if service.api_key:
            headers["Authorization"] = f"Bearer {service.api_key}"
        payload: dict = {
            "model": service.model,
            "instructions": system_prompt,
            "input": text,
            "stream": True,
        }
        if include_thinking:
            payload["reasoning"] = {"effort": "none" if effort == "off" else effort}
        return headers, payload

    if protocol == "anthropic":
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "anthropic-version": "2023-06-01",
        }
        if service.api_key:
            headers["x-api-key"] = service.api_key
        payload = {
            "model": service.model,
            "system": system_prompt,
            "messages": [{"role": "user", "content": text}],
            "max_tokens": 1024,
            "stream": True,
        }
        if include_thinking and effort != "off":
            budget = {"low": 1024, "medium": 4096, "high": 8192}[effort]
            payload["thinking"] = {"type": "enabled", "budget_tokens": budget}
            payload["max_tokens"] = budget + 1024
        else:
            payload["temperature"] = 0.1
        return headers, payload

    if protocol == "gemini":
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        if service.api_key:
            headers["x-goog-api-key"] = service.api_key
        gen_cfg: dict = {"temperature": 0.1}
        if include_thinking:
            budget = {"off": 0, "low": 512, "medium": 2048, "high": 8192}[effort]
            gen_cfg["thinkingConfig"] = {"thinkingBudget": budget}
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": gen_cfg,
        }
        return headers, payload

    if protocol == "chatglm":
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        auth_val = build_zhipu_auth_header(service.api_key)
        if auth_val:
            headers["Authorization"] = auth_val
        payload = {
            "model": service.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            "temperature": 0.1,
            "stream": True,
        }
        if include_thinking:
            if effort == "off":
                payload["thinking"] = {"type": "disabled"}
            else:
                payload["thinking"] = {"type": "enabled"}
        return headers, payload

    if protocol == "ollama":
        headers = {"Content-Type": "application/json", "Accept": "application/x-ndjson"}
        payload = {
            "model": service.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            "stream": True,
        }
        return headers, payload

    # Default: openai_chat
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if service.api_key:
        headers["Authorization"] = f"Bearer {service.api_key}"
    payload = {
        "model": service.model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ],
        "temperature": 0.1,
        "stream": True,
    }
    if include_thinking:
        if effort == "off":
            payload["thinking"] = {"type": "disabled"}
        else:
            payload["reasoning_effort"] = effort
    return headers, payload


def _extract_stream_delta(protocol: str, event: dict) -> str:
    if protocol in ("openai_chat", "chatglm"):
        choices = event.get("choices") or []
        if not choices:
            return ""
        return str((choices[0].get("delta") or {}).get("content") or "")

    if protocol == "ollama":
        msg = event.get("message") or {}
        if isinstance(msg, dict) and msg.get("content"):
            return str(msg.get("content") or "")
        return str(event.get("response") or "")

    if protocol == "openai_responses":
        if event.get("type") == "response.output_text.delta":
            return str(event.get("delta") or "")
        return ""

    if protocol == "anthropic":
        if event.get("type") == "content_block_delta":
            delta = event.get("delta") or {}
            if delta.get("type") == "text_delta":
                return str(delta.get("text") or "")
        return ""

    if protocol == "gemini":
        cands = event.get("candidates") or []
        if not cands:
            return ""
        parts = (cands[0].get("content") or {}).get("parts") or []
        return "".join(
            str(p.get("text") or "")
            for p in parts
            if isinstance(p, dict) and p.get("thought") is not True and p.get("text")
        )

    return ""


def _extract_non_stream_text(protocol: str, data: dict) -> str:
    if protocol in ("openai_chat", "chatglm"):
        return str((data.get("choices") or [{}])[0].get("message", {}).get("content", ""))
    if protocol == "ollama":
        msg = data.get("message") or {}
        if isinstance(msg, dict) and msg.get("content"):
            return str(msg.get("content") or "")
        return str(data.get("response") or "")
    if protocol == "openai_responses":
        if isinstance(data.get("output_text"), str):
            return data["output_text"]
        out: list[str] = []
        for item in data.get("output") or []:
            if isinstance(item, dict):
                for c in item.get("content") or []:
                    if isinstance(c, dict) and c.get("type") in ("output_text", "text"):
                        out.append(str(c.get("text") or ""))
        return "".join(out)
    if protocol == "anthropic":
        return "".join(
            str(b.get("text") or "")
            for b in (data.get("content") or [])
            if isinstance(b, dict) and b.get("type") == "text"
        )
    if protocol == "gemini":
        return _extract_stream_delta("gemini", data)
    return ""


class TranslationEngine:
    """Thread-safe pooled HTTP streaming client supporting concurrent multi-service translation."""

    def __init__(self) -> None:
        self.cache = TranslationCache(max_size=512)
        self._pool_lock = threading.Lock()
        self._clients: Dict[Tuple[str, str], httpx.Client] = {}
        self._unsupported_thinking: Set[Tuple[str, str, str, str]] = set()

    def _get_client(
        self, endpoint: str, timeout_sec: float, proxy_mode: str
    ) -> httpx.Client:
        parsed = urllib.parse.urlparse(endpoint)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        proxy_url = _resolve_proxy(endpoint, proxy_mode) or ""
        key = (origin, proxy_url)
        with self._pool_lock:
            client = self._clients.get(key)
            if client is not None and not client.is_closed:
                return client
            timeout = httpx.Timeout(
                connect=min(8.0, timeout_sec),
                read=timeout_sec,
                write=8.0,
                pool=5.0,
            )
            limits = httpx.Limits(
                max_keepalive_connections=8,
                max_connections=16,
                keepalive_expiry=90.0,
            )
            kwargs = {
                "timeout": timeout,
                "follow_redirects": True,
                "trust_env": False,
                "limits": limits,
            }
            if proxy_url:
                kwargs["proxy"] = proxy_url
            try:
                client = httpx.Client(**kwargs)
            except Exception:
                kwargs.pop("proxy", None)
                client = httpx.Client(**kwargs)
            self._clients[key] = client
            return client

    def close(self) -> None:
        with self._pool_lock:
            for c in self._clients.values():
                try:
                    c.close()
                except Exception:
                    pass
            self._clients.clear()

    def _validate_service(self, service: ServiceProfile) -> Tuple[str, str]:
        spec = get_protocol_spec(service.api_protocol, service.service_option)
        if not service.model.strip():
            raise ValueError(f"服务「{service.name}」未填写模型名称")
        base_url = service.api_base_url.strip() or spec.default_url
        endpoint = normalize_endpoint_url(
            service.api_protocol, base_url, service.model
        )
        if not endpoint:
            raise ValueError(f"服务「{service.name}」未填写 Base URL")
        is_local = service.api_protocol == "ollama" or any(
            h in endpoint.lower() for h in ("127.0.0.1", "localhost", "0.0.0.0")
        )
        if spec.key_required and not service.api_key.strip() and not is_local:
            raise ValueError(f"服务「{service.name}」未填写 {spec.key_label}")
        return service.api_protocol, endpoint

    def _stream_once(
        self,
        client: httpx.Client,
        protocol: str,
        endpoint: str,
        headers: dict[str, str],
        payload: dict,
        on_chunk: Callable[[str], None],
        cancel_event: Optional[threading.Event],
    ) -> Tuple[int, str, str]:
        think_filter = ThinkTagFilter()
        acc: list[str] = []

        with client.stream("POST", endpoint, headers=headers, json=payload) as resp:
            if resp.status_code >= 400:
                return resp.status_code, "", resp.read().decode("utf-8", errors="replace")

            ctype = resp.headers.get("content-type", "").lower()
            if protocol == "ollama" and ("ndjson" in ctype or "event-stream" not in ctype):
                for line in resp.iter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        return 200, "", ""
                    s = (line or "").strip()
                    if not s:
                        continue
                    try:
                        ev = json.loads(s)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(ev, dict):
                        continue
                    piece = _extract_stream_delta("ollama", ev)
                    if piece:
                        filtered = think_filter.feed(piece)
                        if filtered:
                            acc.append(filtered)
                            on_chunk("".join(acc).lstrip())
                    if ev.get("done"):
                        break
                rem = think_filter.flush()
                if rem:
                    acc.append(rem)
                    on_chunk("".join(acc).lstrip())
            elif "application/json" in ctype:
                raw = json.loads(resp.read().decode("utf-8", errors="replace"))
                if isinstance(raw, list):
                    text = "".join(
                        _extract_non_stream_text(protocol, d)
                        for d in raw
                        if isinstance(d, dict)
                    )
                else:
                    text = _extract_non_stream_text(protocol, raw)
                filtered = (think_filter.feed(text) + think_filter.flush()).strip()
                if filtered:
                    acc.append(filtered)
                    on_chunk(filtered)
            else:
                for line in resp.iter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        return 200, "", ""
                    if not line:
                        continue
                    s = line.strip()
                    if not s.startswith("data:"):
                        continue
                    ds = s[5:].strip()
                    if not ds:
                        continue
                    if ds == "[DONE]":
                        break
                    try:
                        ev = json.loads(ds)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(ev, dict):
                        continue
                    piece = _extract_stream_delta(protocol, ev)
                    if not piece:
                        continue
                    filtered = think_filter.feed(piece)
                    if filtered:
                        acc.append(filtered)
                        on_chunk("".join(acc).lstrip())

                rem = think_filter.flush()
                if rem:
                    acc.append(rem)
                    on_chunk("".join(acc).lstrip())

        return 200, "".join(acc).strip(), ""

    def translate_stream(
        self,
        text: str,
        service: ServiceProfile,
        target_language: str = "auto",
        custom_prompt: str = "",
        timeout_sec: float = 20.0,
        on_chunk: Callable[[str], None] = lambda _: None,
        cancel_event: Optional[threading.Event] = None,
        use_cache: bool = True,
    ) -> Tuple[str, bool]:
        """Translate text against one ServiceProfile. Returns (full_text, from_cache)."""
        clean_text = text.strip()
        if not clean_text:
            return "", False

        cache_key = (
            clean_text,
            target_language,
            service.api_protocol,
            service.api_base_url.strip(),
            service.model.strip(),
            service.service_option.strip(),
            service.thinking_effort,
            custom_prompt.strip() if is_llm_protocol(service.api_protocol) else "",
        )
        if use_cache:
            cached = self.cache.get(cache_key)
            if cached is not None:
                on_chunk(cached)
                return cached, True

        # Non-LLM pot-desktop translation & dictionary protocols
        if not is_llm_protocol(service.api_protocol):
            endpoint_hint = get_pot_endpoint_hint(service)
            client = self._get_client(endpoint_hint, timeout_sec, service.proxy_mode)
            try:
                result = translate_pot_service(client, service, clean_text, target_language)
            except httpx.TimeoutException as exc:
                raise RuntimeError("请求超时，可切换「直连 / 跟随系统代理」重试") from exc
            except httpx.ConnectError as exc:
                hint = (
                    "（访问海外接口请切「跟随系统代理」）"
                    if service.proxy_mode == "direct"
                    else "（国内接口请切「直连」）"
                )
                raise RuntimeError(f"无法连接翻译服务器{hint}") from exc
            except httpx.HTTPError as exc:
                raise RuntimeError(f"网络错误：{exc}") from exc

            if cancel_event is not None and cancel_event.is_set():
                return "", False
            if not result:
                raise RuntimeError("接口返回为空，请检查配置或目标语言")
            on_chunk(result)
            if use_cache:
                self.cache.put(cache_key, result)
            return result, False

        protocol, endpoint = self._validate_service(service)
        spec = get_protocol_spec(protocol, service.service_option)
        unsup_key = (protocol, endpoint, service.model.strip(), service.thinking_effort)
        use_thinking = spec.supports_thinking and (unsup_key not in self._unsupported_thinking)

        headers, payload = build_protocol_request(
            service, clean_text, target_language, custom_prompt, include_thinking=use_thinking
        )
        client = self._get_client(endpoint, timeout_sec, service.proxy_mode)

        try:
            status, result, err_body = self._stream_once(
                client, protocol, endpoint, headers, payload, on_chunk, cancel_event
            )
            if status in (400, 422) and use_thinking:
                self._unsupported_thinking.add(unsup_key)
                headers, payload = build_protocol_request(
                    service, clean_text, target_language, custom_prompt, include_thinking=False
                )
                status, result, err_body = self._stream_once(
                    client, protocol, endpoint, headers, payload, on_chunk, cancel_event
                )
            if status >= 400:
                raise RuntimeError(format_http_error(status, err_body))
        except httpx.TimeoutException as exc:
            raise RuntimeError("请求超时，可切换「直连 / 跟随系统代理」重试") from exc
        except httpx.ConnectError as exc:
            hint = (
                "（访问海外官方 API 请切「跟随系统代理」）"
                if service.proxy_mode == "direct"
                else "（国内/中转 API 请切「直连」）"
            )
            raise RuntimeError(f"无法连接服务器{hint}") from exc
        except httpx.HTTPError as exc:
            raise RuntimeError(f"网络错误：{exc}") from exc

        if cancel_event is not None and cancel_event.is_set():
            return "", False
        if not result:
            raise RuntimeError("模型返回为空，请检查 API 协议与模型名是否正确")

        if use_cache:
            self.cache.put(cache_key, result)
        return result, False

    def fetch_models(
        self, service: ServiceProfile, timeout_sec: float = 15.0
    ) -> Tuple[bool, List[str], str]:
        spec = get_protocol_spec(service.api_protocol, service.service_option)
        if not spec.supports_fetch_models:
            return False, [], "当前翻译接口无需拉取模型列表"

        base_url = service.api_base_url.strip() or spec.default_url
        url = normalize_models_list_url(service.api_protocol, base_url)
        if not url:
            return False, [], "请先填写 API Base URL"

        is_local = service.api_protocol == "ollama" or any(
            h in url.lower() for h in ("127.0.0.1", "localhost", "0.0.0.0")
        )
        if spec.key_required and not service.api_key.strip() and not is_local:
            return False, [], f"请先填写 {spec.key_label}"

        headers: dict[str, str] = {"Accept": "application/json"}
        if service.api_protocol == "anthropic":
            headers["anthropic-version"] = "2023-06-01"
            if service.api_key:
                headers["x-api-key"] = service.api_key
        elif service.api_protocol == "gemini":
            if service.api_key:
                headers["x-goog-api-key"] = service.api_key
        elif service.api_protocol == "chatglm":
            auth_val = build_zhipu_auth_header(service.api_key)
            if auth_val:
                headers["Authorization"] = auth_val
        elif service.api_protocol != "ollama":
            if service.api_key:
                headers["Authorization"] = f"Bearer {service.api_key}"

        client = self._get_client(url, timeout_sec, service.proxy_mode)
        try:
            resp = client.get(url, headers=headers)
            if resp.status_code >= 400:
                return False, [], format_http_error(resp.status_code, resp.text)
            data = resp.json()
        except httpx.TimeoutException:
            return False, [], "获取模型超时，请检查网络模式（直连 / 系统代理）"
        except httpx.ConnectError:
            return False, [], "无法连接服务器获取模型，请检查 Base URL 或代理模式"
        except Exception as exc:
            return False, [], f"获取模型失败：{exc}"

        found: list[str] = []
        if isinstance(data, dict):
            if isinstance(data.get("data"), list):
                for item in data["data"]:
                    if isinstance(item, dict) and item.get("id"):
                        found.append(str(item["id"]).strip())
                    elif isinstance(item, str) and item.strip():
                        found.append(item.strip())
            elif isinstance(data.get("models"), list):
                for item in data["models"]:
                    if isinstance(item, dict):
                        raw_id = str(item.get("name") or item.get("id") or "").strip()
                        if raw_id.startswith("models/"):
                            raw_id = raw_id[len("models/") :]
                        if raw_id:
                            found.append(raw_id)
                    elif isinstance(item, str) and item.strip():
                        found.append(item.strip())
        elif isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and item.get("id"):
                    found.append(str(item["id"]).strip())
                elif isinstance(item, str) and item.strip():
                    found.append(item.strip())

        unique_sorted = sorted({m for m in found if m})
        if not unique_sorted:
            return False, [], "接口响应成功，但未返回模型列表"
        return True, unique_sorted, f"成功获取 {len(unique_sorted)} 个模型，可在下拉菜单中直接选择"

    def test_service(
        self, service: ServiceProfile, target_language: str = "auto"
    ) -> Tuple[bool, str]:
        t0 = time.perf_counter()
        spec = get_protocol_spec(service.api_protocol, service.service_option)
        sample = "hello" if spec.category == "dict" else "Hello world"
        try:
            result, _ = self.translate_stream(
                text=sample,
                service=service,
                target_language=target_language,
                use_cache=False,
            )
            ms = int((time.perf_counter() - t0) * 1000)
            proto = PROTOCOL_SHORT.get(service.api_protocol, service.api_protocol)
            mode = "直连" if service.proxy_mode == "direct" else "系统代理"
            preview = result.replace("\n", " / ")
            if len(preview) > 120:
                preview = preview[:118] + "…"
            if spec.supports_thinking:
                effort = THINKING_SHORT.get(service.thinking_effort, service.thinking_effort)
                return True, f"连接成功 ({ms} ms · {proto} · {mode} · 思考:{effort}) · 译文：{preview}"
            return True, f"连接成功 ({ms} ms · {proto} · {mode}) · 结果：{preview}"
        except Exception as exc:
            return False, str(exc)
