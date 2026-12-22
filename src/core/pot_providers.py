"""Pure-Python ports of all pot-desktop translation & dictionary interfaces.

Zero extra third-party dependencies: built solely on Python stdlib + httpx so Glance
keeps its ultra-slim release footprint while supporting every pot-desktop service:
- LLM: Zhipu AI (ChatGLM JWT), Ollama (/api/chat)
- Cloud MT: Alibaba, Baidu, Baidu Field, Caiyun, Tencent TMT, TranSmart, Volcengine,
            NiuTrans, Youdao
- Free MT & Dict: Google, Bing, Bing Dictionary, DeepL (Free/API/DeepLX),
                  Cambridge Dictionary, Yandex, Lingva
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html as html_lib
import json
import random
import re
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

from .config import ServiceProfile

DEFAULT_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Exact per-service language code mappings ported from pot-desktop info.ts
POT_LANG_MAP: Dict[str, Dict[str, str]] = {
    "alibaba": {
        "auto": "auto",
        "zh-CN": "zh",
        "zh-TW": "zh-tw",
        "en": "en",
        "ja": "ja",
        "ko": "ko",
        "fr": "fr",
        "de": "de",
    },
    "baidu": {
        "auto": "auto",
        "zh-CN": "zh",
        "zh-TW": "cht",
        "en": "en",
        "ja": "jp",
        "ko": "kor",
        "fr": "fra",
        "de": "de",
    },
    "baidu_field": {
        "auto": "auto",
        "zh-CN": "zh",
        "zh-TW": "cht",
        "en": "en",
        "ja": "jp",
        "ko": "kor",
        "fr": "fra",
        "de": "de",
    },
    "bing": {
        "auto": "",
        "zh-CN": "zh-Hans",
        "zh-TW": "zh-Hant",
        "en": "en",
        "ja": "ja",
        "ko": "ko",
        "fr": "fr",
        "de": "de",
    },
    "bing_dict": {
        "auto": "auto",
        "zh-CN": "zh-cn",
        "zh-TW": "zh-cn",
        "en": "en-us",
    },
    "caiyun": {
        "auto": "auto",
        "zh-CN": "zh",
        "zh-TW": "zh",
        "en": "en",
        "ja": "ja",
    },
    "cambridge_dict": {
        "auto": "auto",
        "zh-CN": "chinese-simplified",
        "zh-TW": "chinese-traditional",
        "en": "english",
    },
    "deepl": {
        "auto": "auto",
        "zh-CN": "ZH",
        "zh-TW": "ZH",
        "en": "EN",
        "ja": "JA",
        "ko": "KO",
        "fr": "FR",
        "de": "DE",
    },
    "google": {
        "auto": "auto",
        "zh-CN": "zh-CN",
        "zh-TW": "zh-TW",
        "en": "en",
        "ja": "ja",
        "ko": "ko",
        "fr": "fr",
        "de": "de",
    },
    "lingva": {
        "auto": "auto",
        "zh-CN": "zh",
        "zh-TW": "zh_HANT",
        "en": "en",
        "ja": "ja",
        "ko": "ko",
        "fr": "fr",
        "de": "de",
    },
    "niutrans": {
        "auto": "auto",
        "zh-CN": "zh",
        "zh-TW": "cht",
        "en": "en",
        "ja": "ja",
        "ko": "ko",
        "fr": "fr",
        "de": "de",
    },
    "tencent": {
        "auto": "auto",
        "zh-CN": "zh",
        "zh-TW": "zh-TW",
        "en": "en",
        "ja": "ja",
        "ko": "ko",
        "fr": "fr",
        "de": "de",
    },
    "transmart": {
        "auto": "auto",
        "zh-CN": "zh",
        "zh-TW": "zh-TW",
        "en": "en",
        "ja": "ja",
        "ko": "ko",
        "fr": "fr",
        "de": "de",
    },
    "volcengine": {
        "auto": "auto",
        "zh-CN": "zh",
        "zh-TW": "zh-Hant",
        "en": "en",
        "ja": "ja",
        "ko": "ko",
        "fr": "fr",
        "de": "de",
    },
    "yandex": {
        "auto": "",
        "zh-CN": "zh",
        "zh-TW": "zh",
        "en": "en",
        "ja": "ja",
        "ko": "ko",
        "fr": "fr",
        "de": "de",
    },
    "youdao": {
        "auto": "auto",
        "zh-CN": "zh-CHS",
        "zh-TW": "zh-CHT",
        "en": "en",
        "ja": "jp",
        "ko": "kor",
        "fr": "fra",
        "de": "de",
    },
}


# ── Language Detection & Mapping ──────────────────────────────────────────────


def is_mostly_chinese(text: str) -> bool:
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    if cjk == 0:
        return False
    latin = sum(1 for ch in text if ("A" <= ch <= "Z") or ("a" <= ch <= "z"))
    return cjk >= latin


def resolve_effective_target(text: str, target_language: str) -> str:
    if target_language and target_language != "auto":
        return target_language
    return "en" if is_mostly_chinese(text) else "zh-CN"


def resolve_lang_pair(
    text: str, target_language: str, protocol: str
) -> Tuple[str, str]:
    """Resolve (src_code, dst_code) for a given pot-desktop protocol."""
    table = POT_LANG_MAP.get(protocol, POT_LANG_MAP["google"])
    eff_target = resolve_effective_target(text, target_language)
    if eff_target not in table:
        supported = " / ".join(k for k in table if k != "auto")
        raise ValueError(f"当前接口暂不支持目标语言「{eff_target}」（支持：{supported}）")
    dst_code = table[eff_target]
    src_code = table.get("auto", "auto")
    return src_code, dst_code


# ── Zhipu AI (ChatGLM) JWT HS256 Helper ───────────────────────────────────────


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def build_zhipu_auth_header(api_key: str) -> str:
    """Build Zhipu BigModel JWT HS256 token matching pot-desktop chatglm/index.jsx.

    When api_key has `id.secret` format, generates a short-lived HS256 JWT token with
    header `{"alg": "HS256", "sign_type": "SIGN"}`. Otherwise falls back to Bearer.
    """
    raw = (api_key or "").strip()
    if not raw:
        return ""
    if "." not in raw:
        return f"Bearer {raw}"
    key_id, secret = raw.split(".", 1)
    if not key_id or not secret:
        return f"Bearer {raw}"
    ts_ms = int(time.time() * 1000)
    header = {"alg": "HS256", "sign_type": "SIGN"}
    payload = {"api_key": key_id, "exp": ts_ms + 60_000, "timestamp": ts_ms}
    h_enc = _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_enc = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_enc}.{p_enc}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_enc}.{p_enc}.{_b64url(sig)}"


# ── Shared Dictionary Formatter ───────────────────────────────────────────────


def format_dict_result(
    pronunciations: List[Tuple[str, str]],
    explanations: List[Tuple[str, List[str]]],
    associations: Optional[List[str]] = None,
    sentences: Optional[List[str]] = None,
) -> str:
    """Format pot-desktop dictionary structures into crisp Swiss plain text."""
    lines: List[str] = []
    if pronunciations:
        pr_parts = []
        seen_pr = set()
        for region, sym in pronunciations:
            clean_sym = (sym or "").strip()
            clean_reg = (region or "").strip()
            if not clean_sym:
                continue
            item = f"{clean_reg} {clean_sym}".strip()
            if item not in seen_pr:
                seen_pr.add(item)
                pr_parts.append(item)
        if pr_parts:
            lines.append("  ·  ".join(pr_parts[:4]))

    for trait, explains in explanations[:8]:
        cleaned = [e.strip() for e in explains if e and e.strip()]
        if not cleaned:
            continue
        body = "；".join(cleaned[:6])
        if trait and trait.strip():
            lines.append(f"{trait.strip()}  {body}")
        else:
            lines.append(body)

    if associations:
        clean_assoc = [a.strip() for a in associations if a and a.strip()]
        if clean_assoc:
            lines.append("变形 / 标签：" + " · ".join(clean_assoc[:8]))

    if sentences:
        clean_sent = [
            re.sub(r"<[^>]+>", "", s).strip()
            for s in sentences
            if s and s.strip()
        ]
        if clean_sent:
            lines.append("例句：" + clean_sent[0])

    return "\n".join(lines).strip()


# ── Pure-Stdlib HTML Parsers (Bing Dict & Cambridge Dict) ─────────────────────


def _strip_tags(fragment: str) -> str:
    txt = re.sub(r"<[^>]+>", "", fragment)
    txt = html_lib.unescape(txt).replace("\xa0", " ")
    return re.sub(r"\s+", " ", txt).strip()


def parse_bing_dict_html(page_html: str) -> str:
    """Parse live cn.bing.com/dict/search HTML into clean dictionary output."""
    if not page_html:
        return ""
    m_qdef = re.search(
        r'<div class="qdef">(.*?)(?:<div class="se_div">|<div class="lf_area">|$)',
        page_html,
        re.S,
    )
    block = m_qdef.group(1) if m_qdef else page_html

    prons: List[Tuple[str, str]] = []
    for cls, raw in re.findall(
        r'<div class="(hd_prUS|hd_pr)[^"]*">(.*?)</div>', block, re.S
    ):
        txt = _strip_tags(raw)
        if txt:
            prons.append(("", txt))

    explanations: List[Tuple[str, List[str]]] = []
    for li in re.findall(r"<li>(.*?)</li>", block, re.S):
        m_pos = re.search(r'<span class="pos[^"]*">(.*?)</span>', li, re.S)
        m_def = re.search(r'<span class="def[^"]*">(.*)</span>', li, re.S)
        if m_def:
            pos = _strip_tags(m_pos.group(1)) if m_pos else ""
            raw_def = _strip_tags(m_def.group(1))
            if raw_def:
                parts = [p.strip() for p in re.split(r"[；;]", raw_def) if p.strip()]
                explanations.append((pos, parts or [raw_def]))

    associations: List[str] = []
    m_if = re.search(r'<div class="hd_if">(.*?)</div>', block, re.S)
    if m_if:
        if_text = _strip_tags(m_if.group(1))
        if if_text:
            associations.append(if_text)

    return format_dict_result(prons, explanations, associations)


class _CambridgeHTMLParser(HTMLParser):
    """Lightweight stdlib HTML parser matching pot-desktop cambridge_dict selectors."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._stack: List[Tuple[str, set[str]]] = []
        self.pronunciations: List[Tuple[str, str]] = []
        self.explanations: List[Tuple[str, List[str]]] = []
        self._in_entry = False
        self._entry_depth = 0
        self._in_dpron = False
        self._cur_region = ""
        self._cur_pron = ""
        self._cur_pos = ""
        self._capture_target: Optional[str] = None
        self._buf: List[str] = []

    def _has_ancestor(self, *required: str) -> bool:
        for _, cls in self._stack:
            if all(r in cls for r in required):
                return True
        return False

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        attr_map = dict(attrs)
        cls = set((attr_map.get("class") or "").split())
        self._stack.append((tag, cls))

        if "entry-body__el" in cls:
            self._in_entry = True
            self._entry_depth = len(self._stack)
            self._cur_pos = ""
            return
        if not self._in_entry:
            return

        if "dpron-i" in cls and len(self.pronunciations) < 2:
            self._in_dpron = True
            self._cur_region = ""
            self._cur_pron = ""
        elif self._in_dpron and "region" in cls:
            self._capture_target = "region"
            self._buf = []
        elif self._in_dpron and "pron" in cls:
            self._capture_target = "pron"
            self._buf = []
        elif "posgram" in cls:
            self._capture_target = "pos"
            self._buf = []
        elif (
            {"trans", "dtrans", "dtrans-se"}.issubset(cls)
            and self._has_ancestor("def-block")
            and not self._has_ancestor("examp")
        ):
            self._capture_target = "trans"
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._capture_target is not None:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if not self._stack:
            return
        # Pop matching tag cleanly
        _, cls = self._stack.pop()
        if self._capture_target == "region" and "region" in cls:
            self._cur_region = re.sub(r"\s+", " ", "".join(self._buf)).strip().upper()
            self._capture_target = None
        elif self._capture_target == "pron" and "pron" in cls:
            self._cur_pron = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            self._capture_target = None
        elif self._capture_target == "pos" and "posgram" in cls:
            self._cur_pos = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            self._capture_target = None
        elif self._capture_target == "trans" and {"trans", "dtrans"}.issubset(cls):
            val = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if val:
                parts = [p.strip() for p in re.split(r"[;；]", val) if p.strip()]
                self.explanations.append((self._cur_pos, parts or [val]))
            self._capture_target = None

        if self._in_dpron and "dpron-i" in cls:
            if self._cur_pron:
                self.pronunciations.append((self._cur_region, self._cur_pron))
            self._in_dpron = False

        if self._in_entry and len(self._stack) < self._entry_depth:
            self._in_entry = False


def parse_cambridge_dict_html(page_html: str) -> str:
    parser = _CambridgeHTMLParser()
    parser.feed(page_html)
    parser.close()
    if not parser.explanations and not parser.pronunciations:
        return ""
    return format_dict_result(parser.pronunciations, parser.explanations)


# ── Signing Helpers (Pure Stdlib) ─────────────────────────────────────────────


def _rfc3986_quote(value: str) -> str:
    return urllib.parse.quote(str(value), safe="-_.~")


def sign_aliyun_pop(
    params: Dict[str, str], access_key_secret: str
) -> Tuple[str, str]:
    """Exact Aliyun POP HMAC-SHA1 canonicalized query + base64 signature."""
    canonical = "&".join(
        f"{_rfc3986_quote(k)}={_rfc3986_quote(v)}"
        for k, v in sorted(params.items())
    )
    string_to_sign = f"GET&{_rfc3986_quote('/')}&{_rfc3986_quote(canonical)}"
    digest = hmac.new(
        f"{access_key_secret}&".encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    sig = base64.b64encode(digest).decode("ascii")
    return canonical, sig


def sign_tencent_tc3(
    secret_id: str,
    secret_key: str,
    host: str,
    payload: str,
    timestamp: int,
    service: str = "tmt",
) -> str:
    """Exact Tencent Cloud TC3-HMAC-SHA256 Authorization header."""
    date = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d")
    hashed_payload = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    canonical_headers = f"content-type:application/json\nhost:{host}\n"
    signed_headers = "content-type;host"
    canonical_request = (
        f"POST\n/\n\n{canonical_headers}\n{signed_headers}\n{hashed_payload}"
    )
    algorithm = "TC3-HMAC-SHA256"
    credential_scope = f"{date}/{service}/tc3_request"
    hashed_canonical = hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
    string_to_sign = f"{algorithm}\n{timestamp}\n{credential_scope}\n{hashed_canonical}"

    k_date = hmac.new(
        f"TC3{secret_key}".encode("utf-8"), date.encode("utf-8"), hashlib.sha256
    ).digest()
    k_service = hmac.new(k_date, service.encode("utf-8"), hashlib.sha256).digest()
    k_signing = hmac.new(k_service, b"tc3_request", hashlib.sha256).digest()
    signature = hmac.new(
        k_signing, string_to_sign.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return (
        f"{algorithm} Credential={secret_id}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )


def sign_volcengine_v4(
    access_key: str,
    secret_key: str,
    host: str,
    query: str,
    body_str: str,
    x_date: str,
    region: str = "cn-north-1",
    service: str = "translate",
) -> Tuple[str, str]:
    """Exact Volcengine HMAC-SHA256 signature matching pot-desktop volcengine/index.jsx."""
    body_hash = hashlib.sha256(body_str.encode("utf-8")).hexdigest()
    short_date = x_date[:8]
    credential_scope = f"{short_date}/{region}/{service}/request"
    signed_headers_map = {
        "content-type": "application/json",
        "host": host,
        "x-content-sha256": body_hash,
        "x-date": x_date,
    }
    signed_keys = sorted(signed_headers_map.keys())
    signed_str = "".join(f"{k}:{signed_headers_map[k]}\n" for k in signed_keys)
    signed_headers_str = ";".join(signed_keys)

    canonical_request = (
        f"POST\n/\n{query}\n{signed_str}\n{signed_headers_str}\n{body_hash}"
    )
    hashed_canon = hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
    signing_str = f"HMAC-SHA256\n{x_date}\n{credential_scope}\n{hashed_canon}"

    k_date = hmac.new(
        secret_key.encode("utf-8"), short_date.encode("utf-8"), hashlib.sha256
    ).digest()
    k_region = hmac.new(k_date, region.encode("utf-8"), hashlib.sha256).digest()
    k_service = hmac.new(k_region, service.encode("utf-8"), hashlib.sha256).digest()
    signing_key = hmac.new(k_service, b"request", hashlib.sha256).digest()
    sig = hmac.new(signing_key, signing_str.encode("utf-8"), hashlib.sha256).hexdigest()

    auth = (
        f"HMAC-SHA256 Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers_str}, Signature={sig}"
    )
    return auth, body_hash


def youdao_truncate(q: str) -> str:
    return q if len(q) <= 20 else f"{q[:10]}{len(q)}{q[-10:]}"


def _deepl_timestamp(text: str) -> int:
    icount = text.count("i")
    ts = int(time.time() * 1000)
    if icount != 0:
        icount += 1
        return ts - (ts % icount) + icount
    return ts


# ── Bing Web Session Cache ────────────────────────────────────────────────────


class _BingSessionCache:
    """Thread-safe short-TTL cache for Bing Translator IG/token/key."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: Dict[str, Tuple[float, str, str, str, str]] = {}

    def get(self, host: str) -> Optional[Tuple[str, str, str, str]]:
        with self._lock:
            entry = self._sessions.get(host)
            if entry and time.monotonic() < entry[0]:
                return entry[1], entry[2], entry[3], entry[4]
            return None

    def put(
        self,
        host: str,
        ig: str,
        iid: str,
        key: str,
        token: str,
        ttl_sec: float = 480.0,
    ) -> None:
        with self._lock:
            self._sessions[host] = (
                time.monotonic() + ttl_sec,
                ig,
                iid,
                key,
                token,
            )

    def invalidate(self, host: str) -> None:
        with self._lock:
            self._sessions.pop(host, None)


_BING_CACHE = _BingSessionCache()


# ── Provider Dispatchers ──────────────────────────────────────────────────────


def _check_json_or_raise(resp: httpx.Response, label: str) -> Any:
    if resp.status_code >= 400:
        snippet = (resp.text or "").strip()[:240]
        raise RuntimeError(f"{label} HTTP {resp.status_code}：{snippet or '请求失败'}")
    try:
        return resp.json()
    except Exception as exc:
        raise RuntimeError(f"{label} 返回了非 JSON 数据：{resp.text[:160]}") from exc


def _translate_alibaba(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    ak_id = service.api_id.strip()
    ak_secret = service.api_key.strip()
    if not ak_id or not ak_secret:
        raise ValueError(f"服务「{service.name}」请配置阿里云 AccessKey ID 与 AccessKey Secret")
    src, dst = resolve_lang_pair(text, target_language, "alibaba")
    endpoint = (
        service.api_base_url.strip()
        or "http://mt.cn-hangzhou.aliyuncs.com/api/translate/web/general"
    )
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    nonce = str(random.randint(100000, 199999) * 1000)
    params = {
        "AccessKeyId": ak_id,
        "Action": "TranslateGeneral",
        "Format": "JSON",
        "FormatType": "text",
        "Scene": "general",
        "SignatureMethod": "HMAC-SHA1",
        "SignatureNonce": nonce,
        "SignatureVersion": "1.0",
        "SourceLanguage": src,
        "SourceText": text,
        "TargetLanguage": dst,
        "Timestamp": timestamp,
        "Version": "2018-10-12",
    }
    canonical, sig = sign_aliyun_pop(params, ak_secret)
    url = f"{endpoint}?{canonical}&Signature={_rfc3986_quote(sig)}"
    data = _check_json_or_raise(client.get(url), "阿里翻译")
    if str(data.get("Code")) == "200" and isinstance(data.get("Data"), dict):
        return str(data["Data"].get("Translated") or "").strip()
    raise RuntimeError(f"阿里翻译返回错误：{data.get('Message') or json.dumps(data, ensure_ascii=False)}")


_BAIDU_ERROR_HINTS = {
    "52001": "请求超时，请重试",
    "52002": "系统错误，请重试",
    "52003": "未授权用户，请检查 App ID 是否正确",
    "54001": "签名错误，请检查 App ID 与密钥是否匹配",
    "54003": "访问频率受限，请稍后再试",
    "54004": "账户余额不足，请检查百度翻译额度",
    "58000": "客户端 IP 非法，请检查百度后台 IP 白名单",
}


def _translate_baidu(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
    use_field: bool = False,
) -> str:
    appid = service.api_id.strip()
    secret = service.api_key.strip()
    if not appid or not secret:
        raise ValueError(f"服务「{service.name}」请配置百度翻译 App ID 与密钥")
    proto = "baidu_field" if use_field else "baidu"
    src, dst = resolve_lang_pair(text, target_language, proto)
    salt = uuid.uuid4().hex[:16]
    default_url = (
        "https://fanyi-api.baidu.com/api/trans/vip/fieldtranslate"
        if use_field
        else "https://fanyi-api.baidu.com/api/trans/vip/translate"
    )
    endpoint = service.api_base_url.strip() or default_url

    params: Dict[str, str] = {
        "q": text,
        "from": src,
        "to": dst,
        "appid": appid,
        "salt": salt,
    }
    if use_field:
        field_val = (service.service_option or "it").strip() or "it"
        raw_sign = f"{appid}{text}{salt}{field_val}{secret}"
        params["domain"] = field_val
    else:
        raw_sign = f"{appid}{text}{salt}{secret}"
    params["sign"] = hashlib.md5(raw_sign.encode("utf-8")).hexdigest()

    data = _check_json_or_raise(client.get(endpoint, params=params), "百度翻译")
    trans_result = data.get("trans_result")
    if isinstance(trans_result, list) and trans_result:
        return "\n".join(str(item.get("dst") or "") for item in trans_result).strip()
    err_code = str(data.get("error_code") or "")
    hint = _BAIDU_ERROR_HINTS.get(err_code, data.get("error_msg") or str(data))
    raise RuntimeError(f"百度翻译错误 ({err_code})：{hint}")


def _translate_caiyun(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    token = service.api_key.strip()
    if not token:
        raise ValueError(f"服务「{service.name}」请配置彩云小译 Token")
    src, dst = resolve_lang_pair(text, target_language, "caiyun")
    endpoint = (
        service.api_base_url.strip()
        or "https://api.interpreter.caiyunai.com/v1/translator"
    )
    body = {
        "source": [text],
        "trans_type": f"{src}2{dst}",
        "request_id": "glance",
        "detect": True,
    }
    headers = {
        "content-type": "application/json",
        "x-authorization": f"token {token}",
    }
    data = _check_json_or_raise(
        client.post(endpoint, headers=headers, json=body), "彩云小译"
    )
    target = data.get("target")
    if isinstance(target, list) and target and target[0]:
        return str(target[0]).strip()
    raise RuntimeError(f"彩云小译返回错误：{json.dumps(data, ensure_ascii=False)}")


def _translate_tencent(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    secret_id = service.api_id.strip()
    secret_key = service.api_key.strip()
    if not secret_id or not secret_key:
        raise ValueError(f"服务「{service.name}」请配置腾讯云 SecretId 与 SecretKey")
    src, dst = resolve_lang_pair(text, target_language, "tencent")
    endpoint = service.api_base_url.strip() or "https://tmt.tencentcloudapi.com"
    parsed = urllib.parse.urlparse(endpoint)
    host = parsed.netloc or "tmt.tencentcloudapi.com"
    timestamp = int(time.time())
    payload = json.dumps(
        {"SourceText": text, "Source": src, "Target": dst, "ProjectId": 0},
        separators=(",", ":"),
        ensure_ascii=False,
    )
    auth = sign_tencent_tc3(secret_id, secret_key, host, payload, timestamp)
    headers = {
        "Authorization": auth,
        "content-type": "application/json",
        "Host": host,
        "X-TC-Action": "TextTranslate",
        "X-TC-Timestamp": str(timestamp),
        "X-TC-Version": "2018-03-21",
        "X-TC-Region": "ap-beijing",
    }
    data = _check_json_or_raise(
        client.post(endpoint, headers=headers, content=payload.encode("utf-8")),
        "腾讯翻译君",
    )
    resp_obj = data.get("Response")
    if isinstance(resp_obj, dict) and resp_obj.get("TargetText"):
        return str(resp_obj["TargetText"]).strip()
    err = (resp_obj or {}).get("Error") if isinstance(resp_obj, dict) else data
    raise RuntimeError(f"腾讯翻译君错误：{json.dumps(err, ensure_ascii=False)}")


def _translate_transmart(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    src, dst = resolve_lang_pair(text, target_language, "transmart")
    endpoint = service.api_base_url.strip() or "https://transmart.qq.com/api/imt"
    req_header: Dict[str, str] = {"fn": "auto_translation"}
    user = service.api_id.strip()
    token = service.api_key.strip()
    if user and token:
        req_header["user"] = user
        req_header["token"] = token
    body = {
        "header": req_header,
        "type": "plain",
        "source": {"lang": src, "text_list": [text]},
        "target": {"lang": dst},
    }
    headers = {
        "Content-Type": "application/json",
        "User-Agent": DEFAULT_BROWSER_UA,
    }
    data = _check_json_or_raise(
        client.post(endpoint, headers=headers, json=body), "腾讯交互翻译"
    )
    auto_trans = data.get("auto_translation")
    if isinstance(auto_trans, list) and auto_trans:
        return "\n".join(str(line) for line in auto_trans).strip()
    raise RuntimeError(f"腾讯交互翻译返回错误：{json.dumps(data, ensure_ascii=False)}")


def _translate_volcengine(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    ak = service.api_id.strip()
    sk = service.api_key.strip()
    if not ak or not sk:
        raise ValueError(f"服务「{service.name}」请配置火山引擎 AccessKey ID 与 Secret Access Key")
    _, dst = resolve_lang_pair(text, target_language, "volcengine")
    query = "Action=TranslateText&Version=2020-06-01"
    base = (service.api_base_url.strip() or "https://open.volcengineapi.com").rstrip("/")
    url = base if "Action=" in base else f"{base}/?{query}"
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc or "open.volcengineapi.com"

    body_str = json.dumps(
        {"TargetLanguage": dst, "TextList": [text]},
        separators=(",", ":"),
        ensure_ascii=False,
    )
    x_date = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    auth, body_hash = sign_volcengine_v4(ak, sk, host, query, body_str, x_date)
    headers = {
        "Authorization": auth,
        "Content-Type": "application/json",
        "Host": host,
        "X-Content-Sha256": body_hash,
        "X-Date": x_date,
    }
    data = _check_json_or_raise(
        client.post(url, headers=headers, content=body_str.encode("utf-8")),
        "火山翻译",
    )
    tlist = data.get("TranslationList")
    if isinstance(tlist, list) and tlist:
        return "\n".join(
            str(item.get("Translation") or "")
            for item in tlist
            if isinstance(item, dict) and item.get("Translation")
        ).strip()
    raise RuntimeError(f"火山翻译返回错误：{json.dumps(data, ensure_ascii=False)}")


def _translate_niutrans(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    api_key = service.api_key.strip()
    if not api_key:
        raise ValueError(f"服务「{service.name}」请配置小牛翻译 API Key")
    src, dst = resolve_lang_pair(text, target_language, "niutrans")
    endpoint = (
        service.api_base_url.strip()
        or "https://api.niutrans.com/NiuTransServer/translation"
    )
    body = {"from": src, "to": dst, "apikey": api_key, "src_text": text}
    data = _check_json_or_raise(
        client.post(endpoint, headers={"Content-Type": "application/json"}, json=body),
        "小牛翻译",
    )
    if data.get("tgt_text"):
        return str(data["tgt_text"]).strip()
    err = data.get("error_msg") or json.dumps(data, ensure_ascii=False)
    raise RuntimeError(f"小牛翻译错误：{err}")


def _translate_google(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    src, dst = resolve_lang_pair(text, target_language, "google")
    base = (service.api_base_url.strip() or "https://translate.google.com").rstrip("/")
    if not base.lower().startswith(("http://", "https://")):
        base = f"https://{base}"
    url = base if "/translate_a/single" in base else f"{base}/translate_a/single"
    params = [
        ("dt", "at"),
        ("dt", "bd"),
        ("dt", "ex"),
        ("dt", "ld"),
        ("dt", "md"),
        ("dt", "qca"),
        ("dt", "rw"),
        ("dt", "rm"),
        ("dt", "ss"),
        ("dt", "t"),
        ("client", "gtx"),
        ("sl", src),
        ("tl", dst),
        ("hl", dst),
        ("ie", "UTF-8"),
        ("oe", "UTF-8"),
        ("otf", "1"),
        ("ssel", "0"),
        ("tsel", "0"),
        ("kc", "7"),
        ("q", text),
    ]
    data = _check_json_or_raise(
        client.get(url, params=params, headers={"User-Agent": DEFAULT_BROWSER_UA}),
        "Google 翻译",
    )
    if not isinstance(data, list) or not data:
        raise RuntimeError("Google 翻译返回格式异常")

    # Dictionary mode (single word with POS breakdown), matching pot-desktop google/index.jsx
    if len(data) > 1 and isinstance(data[1], list) and data[1]:
        prons: List[Tuple[str, str]] = []
        try:
            sym = data[0][1][3]
            if sym:
                prons.append(("", f"[{sym}]"))
        except Exception:
            pass
        explanations: List[Tuple[str, List[str]]] = []
        for entry in data[1]:
            if isinstance(entry, list) and len(entry) >= 3 and isinstance(entry[2], list):
                trait = str(entry[0] or "")
                explains = [
                    str(x[0]) for x in entry[2] if isinstance(x, list) and x and x[0]
                ]
                explanations.append((trait, explains))
        sentences: List[str] = []
        if len(data) > 13 and isinstance(data[13], list) and data[13]:
            for item in data[13][0][:2]:
                if isinstance(item, list) and item and item[0]:
                    sentences.append(str(item[0]))
        formatted = format_dict_result(prons, explanations, sentences=sentences)
        if formatted:
            return formatted

    # Standard translation mode
    if isinstance(data[0], list):
        out = "".join(
            str(seg[0]) for seg in data[0] if isinstance(seg, list) and seg and seg[0]
        ).strip()
        if out:
            return out
    raise RuntimeError("Google 翻译返回为空")


def _translate_bing(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    src, dst = resolve_lang_pair(text, target_language, "bing")

    # If a custom endpoint is explicitly supplied (e.g. self-hosted / mock server), use Edge protocol
    custom_base = service.api_base_url.strip().rstrip("/")
    if custom_base:
        tok_resp = client.get(
            f"{custom_base}/translate/auth", headers={"User-Agent": DEFAULT_BROWSER_UA}
        )
        if tok_resp.status_code < 400 and tok_resp.text.strip():
            res = client.post(
                f"{custom_base}/translate",
                params={
                    "from": src,
                    "to": dst,
                    "api-version": "3.0",
                    "includeSentenceLength": "true",
                },
                headers={
                    "authorization": f"Bearer {tok_resp.text.strip()}",
                    "content-type": "application/json",
                    "User-Agent": DEFAULT_BROWSER_UA,
                },
                json=[{"Text": text}],
            )
            data = _check_json_or_raise(res, "Bing 翻译")
            if isinstance(data, list) and data and data[0].get("translations"):
                return str(data[0]["translations"][0]["text"]).strip()

    host = (
        "https://www.bing.com"
        if service.proxy_mode == "system"
        else "https://cn.bing.com"
    )
    from_lang = src or "auto-detect"

    def _fetch_session() -> Tuple[str, str, str, str, str]:
        r0 = client.get(f"{host}/translator", headers={"User-Agent": DEFAULT_BROWSER_UA})
        if r0.status_code >= 400:
            raise RuntimeError(f"Bing 会话初始化失败 (HTTP {r0.status_code})")
        m_ig = re.search(r'IG:"([^"]+)"', r0.text)
        m_iid = re.search(r'data-iid="(translator\.[^"]+)"', r0.text)
        m_tok = re.search(
            r'params_AbusePreventionHelper\s*=\s*\[(\d+),"([^"]+)"', r0.text
        )
        if not (m_ig and m_tok):
            raise RuntimeError("Bing 网页翻译令牌解析失败，请切换「直连 / 系统代理」后重试")
        final_host = f"{r0.url.scheme}://{r0.url.host}"
        ig = m_ig.group(1)
        iid = m_iid.group(1) if m_iid else "translator.5028"
        key, token = m_tok.group(1), m_tok.group(2)
        _BING_CACHE.put(host, f"{final_host}|{ig}", iid, key, token)
        return final_host, ig, iid, key, token

    for attempt in range(2):
        cached = _BING_CACHE.get(host) if attempt == 0 else None
        if cached is not None:
            host_ig, iid, key, token = cached
            final_host, ig = host_ig.split("|", 1) if "|" in host_ig else (host, host_ig)
        else:
            final_host, ig, iid, key, token = _fetch_session()
        url = f"{final_host}/ttranslatev3?isVertical=1&IG={ig}&IID={iid}.1"
        res = client.post(
            url,
            headers={
                "User-Agent": DEFAULT_BROWSER_UA,
                "Referer": f"{final_host}/translator",
                "Origin": final_host,
            },
            data={
                "fromLang": from_lang,
                "to": dst,
                "text": text,
                "tryFetchingGenderDebiasedTranslations": "true",
                "token": token,
                "key": key,
            },
        )
        if res.status_code in (401, 403) and attempt == 0:
            _BING_CACHE.invalidate(host)
            continue
        data = _check_json_or_raise(res, "Bing 翻译")
        if isinstance(data, list) and data and data[0].get("translations"):
            return str(data[0]["translations"][0]["text"]).strip()
        if isinstance(data, dict) and data.get("statusCode") in (205, 401, 403) and attempt == 0:
            _BING_CACHE.invalidate(host)
            continue
        raise RuntimeError(f"Bing 翻译返回异常：{json.dumps(data, ensure_ascii=False)[:200]}")

    raise RuntimeError("Bing 翻译会话已失效，请重试")


def _parse_bing_dict_v6_json(data: dict) -> str:
    """Parse pot-desktop's Bing Dict v6 JSON payload."""
    values = data.get("value") or []
    if not values or not isinstance(values[0], dict):
        return ""
    meaning_groups = values[0].get("meaningGroups") or []
    if not meaning_groups:
        return ""
    prons: List[Tuple[str, str]] = []
    explains: List[Tuple[str, List[str]]] = []
    assocs: List[str] = []
    for grp in meaning_groups:
        pos_list = grp.get("partsOfSpeech") or [{}]
        pos_desc = pos_list[0].get("description") or pos_list[0].get("name") or ""
        pos_name = pos_list[0].get("name") or ""
        try:
            frags = grp["meanings"][0]["richDefinitions"][0]["fragments"]
        except Exception:
            continue
        if pos_desc == "发音" and frags:
            prons.append((pos_name, str(frags[0].get("text") or "")))
        elif pos_desc == "快速释义" and frags:
            explains.append((pos_name, [str(f.get("text") or "") for f in frags]))
        elif pos_desc == "变形" and frags:
            assocs.extend(str(f.get("text") or "") for f in frags)
    return format_dict_result(prons, explains, assocs)


def _translate_bing_dict(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    word = text.strip()
    custom_base = service.api_base_url.strip().rstrip("/")
    if custom_base:
        url = (
            custom_base
            if "dictionarywords/search" in custom_base or "dict/search" in custom_base
            else f"{custom_base}/dict/search"
        )
        res = client.get(url, params={"q": word}, headers={"User-Agent": DEFAULT_BROWSER_UA})
        if res.status_code >= 400:
            raise RuntimeError(f"Bing 词典 HTTP {res.status_code}")
        if "json" in res.headers.get("content-type", "").lower():
            parsed = _parse_bing_dict_v6_json(res.json())
            if parsed:
                return parsed
        parsed_html = parse_bing_dict_html(res.text)
        if parsed_html:
            return parsed_html
        raise RuntimeError(f"Bing 词典未收录：{word}")

    res = client.get(
        "https://cn.bing.com/dict/search",
        params={"q": word},
        headers={"User-Agent": DEFAULT_BROWSER_UA},
    )
    if res.status_code >= 400:
        raise RuntimeError(f"Bing 词典请求失败 (HTTP {res.status_code})")
    parsed = parse_bing_dict_html(res.text)
    if parsed:
        return parsed
    raise RuntimeError(f"Bing 词典未收录该词条：{word}（词典接口适合查询单个词或短语）")


def _translate_deepl(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    src, dst = resolve_lang_pair(text, target_language, "deepl")
    mode = (service.service_option or "free").strip().lower()

    if mode == "api":
        auth_key = service.api_key.strip()
        if not auth_key:
            raise ValueError(f"服务「{service.name}」请配置 DeepL Auth Key")
        custom = service.api_base_url.strip()
        if custom:
            url = custom
        elif auth_key.endswith(":fx"):
            url = "https://api-free.deepl.com/v2/translate"
        elif auth_key.endswith(":dp"):
            url = "https://api.deepl-pro.com/v2/translate"
        else:
            url = "https://api.deepl.com/v2/translate"
        body: Dict[str, Any] = {"text": [text], "target_lang": dst}
        if src != "auto":
            body["source_lang"] = src
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"DeepL-Auth-Key {auth_key}",
        }
        data = _check_json_or_raise(
            client.post(url, headers=headers, json=body), "DeepL API"
        )
        translations = data.get("translations")
        if isinstance(translations, list) and translations and translations[0].get("text"):
            return str(translations[0]["text"]).strip()
        raise RuntimeError(f"DeepL API 返回错误：{json.dumps(data, ensure_ascii=False)}")

    if mode == "deeplx":
        url = service.api_base_url.strip()
        if not url:
            raise ValueError(f"服务「{service.name}」请填写 DeepLX 接口地址")
        body = {"source_lang": src, "target_lang": dst, "text": text}
        data = _check_json_or_raise(
            client.post(url, headers={"Content-Type": "application/json"}, json=body),
            "DeepLX",
        )
        if data.get("data"):
            return str(data["data"]).strip()
        raise RuntimeError(f"DeepLX 返回错误：{json.dumps(data, ensure_ascii=False)}")

    # Free mode (exact pot-desktop JSON-RPC)
    url = service.api_base_url.strip() or "https://www2.deepl.com/jsonrpc"
    rand = random.randint(100000, 199998) * 1000
    body = {
        "jsonrpc": "2.0",
        "method": "LMT_handle_texts",
        "params": {
            "splitting": "newlines",
            "lang": {
                "source_lang_user_selected": src[:2] if src != "auto" else "auto",
                "target_lang": dst[:2],
            },
            "texts": [{"text": text, "requestAlternatives": 3}],
            "timestamp": _deepl_timestamp(text),
        },
        "id": rand,
    }
    body_str = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    if (rand + 5) % 29 == 0 or (rand + 3) % 13 == 0:
        body_str = body_str.replace('"method":"', '"method" : "', 1)
    else:
        body_str = body_str.replace('"method":"', '"method": "', 1)

    res = client.post(
        url,
        headers={"Content-Type": "application/json", "User-Agent": DEFAULT_BROWSER_UA},
        content=body_str.encode("utf-8"),
    )
    data = _check_json_or_raise(res, "DeepL 免费接口")
    texts = (data.get("result") or {}).get("texts")
    if isinstance(texts, list) and texts and texts[0].get("text"):
        out = str(texts[0]["text"]).strip()
        if "older version of deepl" in out.lower():
            raise RuntimeError(
                "DeepL 免费匿名接口当前触发官方版本风控，请将接口模式切换为「官方 API（免费版 50万字/月）」或「自定义 DeepLX 地址」"
            )
        return out
    err = (data.get("error") or {}).get("message") or json.dumps(data, ensure_ascii=False)
    raise RuntimeError(f"DeepL 错误：{err}")


def _translate_youdao(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    appkey = service.api_id.strip()
    secret = service.api_key.strip()
    if not appkey or not secret:
        raise ValueError(f"服务「{service.name}」请配置有道应用 ID 与应用密钥")
    src, dst = resolve_lang_pair(text, target_language, "youdao")
    endpoint = service.api_base_url.strip() or "https://openapi.youdao.com/api"
    curtime = str(int(time.time()))
    salt = uuid.uuid4().hex[:16]
    sign_raw = f"{appkey}{youdao_truncate(text)}{salt}{curtime}{secret}"
    sign = hashlib.sha256(sign_raw.encode("utf-8")).hexdigest()
    params = {
        "q": text,
        "from": src,
        "to": dst,
        "appKey": appkey,
        "salt": salt,
        "sign": sign,
        "signType": "v3",
        "curtime": curtime,
    }
    data = _check_json_or_raise(client.get(endpoint, params=params), "有道翻译")
    if data.get("isWord") and isinstance(data.get("basic"), dict):
        basic = data["basic"]
        prons: List[Tuple[str, str]] = []
        if basic.get("uk-phonetic"):
            prons.append(("英", f"[{basic['uk-phonetic']}]"))
        if basic.get("us-phonetic"):
            prons.append(("美", f"[{basic['us-phonetic']}]"))
        if basic.get("phonetic") and not prons:
            prons.append(("", f"[{basic['phonetic']}]"))
        explains: List[Tuple[str, List[str]]] = []
        for entry in basic.get("explains") or []:
            s = str(entry).strip()
            parts = s.split(" ", 1)
            if len(parts) == 2 and parts[0].endswith("."):
                trait, rest = parts[0], parts[1].strip()
            else:
                trait, rest = "", s
            explains.append((trait, [p.strip() for p in rest.split("；") if p.strip()]))
        assocs: List[str] = []
        for wf in basic.get("wfs") or []:
            w = wf.get("wf") if isinstance(wf, dict) else None
            if isinstance(w, dict) and w.get("name") and w.get("value"):
                assocs.append(f"{w['name']} {w['value']}")
        if isinstance(basic.get("exam_type"), list) and basic["exam_type"]:
            assocs.append(" ".join(str(x) for x in basic["exam_type"]))
        formatted = format_dict_result(prons, explains, assocs)
        if formatted:
            return formatted

    trans = data.get("translation")
    if isinstance(trans, list) and trans:
        return "\n".join(str(t) for t in trans).strip()
    err_code = data.get("errorCode")
    raise RuntimeError(f"有道翻译错误 (code={err_code})：{json.dumps(data, ensure_ascii=False)}")


def _translate_cambridge_dict(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    word = text.strip()
    if is_mostly_chinese(word) or len(word.split()) > 2:
        raise ValueError("剑桥词典仅支持单个英文单词查询（句段请切换 Google / Bing / 大模型）")
    eff_target = resolve_effective_target(word, target_language)
    to_map = POT_LANG_MAP["cambridge_dict"]
    dst = to_map.get(eff_target, "chinese-simplified")
    if dst == "english":
        dst = "chinese-simplified"
    base = (
        service.api_base_url.strip().rstrip("/")
        or "https://dictionary.cambridge.org"
    )
    url = (
        base
        if "/search/direct" in base
        else f"{base}/search/direct/"
    )
    res = client.get(
        url,
        params={"datasetsearch": f"english-{dst}", "q": word},
        headers={"User-Agent": DEFAULT_BROWSER_UA},
    )
    if res.status_code >= 400:
        raise RuntimeError(f"剑桥词典 HTTP {res.status_code}")
    parsed = parse_cambridge_dict_html(res.text)
    if parsed:
        return parsed
    raise RuntimeError(f"剑桥词典未收录该词条：{word}")


def _translate_yandex(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    src, dst = resolve_lang_pair(text, target_language, "yandex")
    endpoint = (
        service.api_base_url.strip()
        or "https://translate.yandex.net/api/v1/tr.json/translate"
    )
    res = client.post(
        endpoint,
        params={"id": f"{uuid.uuid4().hex}-0-0", "srv": "android"},
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": DEFAULT_BROWSER_UA,
        },
        data={"source_lang": src, "target_lang": dst, "text": text},
    )
    data = _check_json_or_raise(res, "Yandex 翻译")
    texts = data.get("text")
    if isinstance(texts, list) and texts and texts[0]:
        return str(texts[0]).strip()
    raise RuntimeError(f"Yandex 返回错误：{json.dumps(data, ensure_ascii=False)}")


def _translate_lingva(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str,
) -> str:
    src, dst = resolve_lang_pair(text, target_language, "lingva")
    base = (service.api_base_url.strip() or "https://lingva.pot-app.com").rstrip("/")
    if not base.lower().startswith(("http://", "https://")):
        base = f"https://{base}"
    encoded = urllib.parse.quote(text.replace("/", "@@"), safe="")
    url = f"{base}/api/v1/{src}/{dst}/{encoded}"
    data = _check_json_or_raise(
        client.get(url, headers={"User-Agent": DEFAULT_BROWSER_UA}), "Lingva 翻译"
    )
    if data.get("translation"):
        return str(data["translation"]).replace("@@", "/").strip()
    raise RuntimeError(f"Lingva 返回错误：{json.dumps(data, ensure_ascii=False)}")


# ── Unified Non-LLM Provider Entrypoint ───────────────────────────────────────


_POT_DISPATCH: Dict[
    str, Callable[[httpx.Client, ServiceProfile, str, str], str]
] = {
    "alibaba": _translate_alibaba,
    "baidu": lambda c, s, t, l: _translate_baidu(c, s, t, l, use_field=False),
    "baidu_field": lambda c, s, t, l: _translate_baidu(c, s, t, l, use_field=True),
    "caiyun": _translate_caiyun,
    "tencent": _translate_tencent,
    "transmart": _translate_transmart,
    "volcengine": _translate_volcengine,
    "niutrans": _translate_niutrans,
    "google": _translate_google,
    "bing": _translate_bing,
    "bing_dict": _translate_bing_dict,
    "deepl": _translate_deepl,
    "youdao": _translate_youdao,
    "cambridge_dict": _translate_cambridge_dict,
    "yandex": _translate_yandex,
    "lingva": _translate_lingva,
}


def get_pot_endpoint_hint(service: ServiceProfile) -> str:
    """Return representative URL for proxy resolution of a non-LLM protocol."""
    if service.api_base_url.strip():
        return service.api_base_url.strip()
    defaults = {
        "alibaba": "http://mt.cn-hangzhou.aliyuncs.com",
        "baidu": "https://fanyi-api.baidu.com",
        "baidu_field": "https://fanyi-api.baidu.com",
        "caiyun": "https://api.interpreter.caiyunai.com",
        "tencent": "https://tmt.tencentcloudapi.com",
        "transmart": "https://transmart.qq.com",
        "volcengine": "https://open.volcengineapi.com",
        "niutrans": "https://api.niutrans.com",
        "google": "https://translate.google.com",
        "bing": "https://cn.bing.com",
        "bing_dict": "https://cn.bing.com",
        "deepl": "https://www2.deepl.com",
        "youdao": "https://openapi.youdao.com",
        "cambridge_dict": "https://dictionary.cambridge.org",
        "yandex": "https://translate.yandex.net",
        "lingva": "https://lingva.pot-app.com",
    }
    return defaults.get(service.api_protocol, "https://example.com")


def translate_pot_service(
    client: httpx.Client,
    service: ServiceProfile,
    text: str,
    target_language: str = "auto",
) -> str:
    """Execute one synchronous translation/dictionary lookup for a pot-desktop service."""
    handler = _POT_DISPATCH.get(service.api_protocol)
    if handler is None:
        raise ValueError(f"未知的翻译协议：{service.api_protocol}")
    return handler(client, service, text, target_language)
