"""V2 Configuration schema inspired by pot-desktop: multi-service profiles (immutable names),
full pot-desktop translation & dictionary protocols + LLM protocols, thinking effort,
multi-hotkeys, and seamless migration from v0.x config."""

from __future__ import annotations

import json
import os
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


APP_NAME = "Glance"
APP_DISPLAY_NAME = "Glance"
APP_VERSION = "1.0.0"


def is_frozen() -> bool:
    """Return True when running from a PyInstaller / frozen executable."""
    return bool(getattr(sys, "frozen", False))


def get_app_dir() -> Path:
    """Directory containing the executable (frozen) or project root (source)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def get_resource_dir() -> Path:
    """Directory containing bundled read-only assets (_MEIPASS when frozen)."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def get_resource_path(*parts: str) -> Path:
    """Locate a bundled asset across frozen _MEIPASS, app dir, and source root."""
    for base in (
        get_resource_dir(),
        get_app_dir(),
        Path(__file__).resolve().parent.parent.parent,
    ):
        candidate = base.joinpath(*parts)
        if candidate.exists():
            return candidate
    return get_resource_dir().joinpath(*parts)


def is_portable_mode() -> bool:
    """Portable when running from source, or when portable.flag / config.json sits beside Glance.exe."""
    if not is_frozen():
        return True
    app_dir = get_app_dir()
    return (app_dir / "portable.flag").exists() or (app_dir / "config.json").exists()


def get_default_config_path() -> Path:
    """Store config.json beside Glance.exe in portable/source mode, or under %APPDATA%\\Glance when installed."""
    if is_portable_mode():
        return get_app_dir() / "config.json"
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else (Path.home() / "AppData" / "Roaming")
    return base / APP_NAME / "config.json"


PROJECT_ROOT = get_app_dir()
RESOURCE_ROOT = get_resource_dir()
DEFAULT_CONFIG_PATH = get_default_config_path()


DEEPL_MODES: Tuple[Tuple[str, str], ...] = (
    ("free", "免费内置接口（免 Key）"),
    ("api", "官方 API（DeepL Auth Key）"),
    ("deeplx", "自定义 DeepLX 地址"),
)

BAIDU_FIELDS: Tuple[Tuple[str, str], ...] = (
    ("it", "信息技术 (it)"),
    ("finance", "金融财经 (finance)"),
    ("machinery", "机械制造 (machinery)"),
    ("senimed", "生物医药 (senimed)"),
    ("novel", "网络文学 (novel)"),
    ("academic", "学术论文 (academic)"),
    ("aerospace", "航空航天 (aerospace)"),
    ("wiki", "维基百科 (wiki)"),
    ("news", "新闻资讯 (news)"),
    ("law", "法律法规 (law)"),
    ("contract", "合同文本 (contract)"),
)

LLM_PROTOCOLS = frozenset(
    {"openai_chat", "openai_responses", "anthropic", "gemini", "chatglm", "ollama"}
)

SERVICE_GROUPS: List[Tuple[str, str]] = [
    ("api", "API 服务"),
    ("interface", "接口翻译"),
]

SERVICE_GROUP_DESCRIPTIONS: Dict[str, str] = {
    "api": "接入 AI 大模型 API 进行流式翻译（OpenAI / 智谱 AI / Gemini / Claude / Ollama 等）",
    "interface": "传统云翻译与免密词典接口（Google / Bing / 词典 / DeepL / 百度 / 阿里 / 腾讯 / 火山 / 彩云 / 小牛 / 有道 / Yandex 等）",
}


@dataclass(frozen=True)
class ProtocolSpec:
    """Declarative metadata for a translation or dictionary interface."""

    code: str
    label: str
    short: str
    category: str  # "llm" | "cloud" | "free" | "dict"
    default_url: str = ""
    default_model: str = ""
    default_proxy: str = "direct"
    default_option: str = ""
    show_url: bool = False
    url_required: bool = False
    url_label: str = "Base URL"
    url_placeholder: str = ""
    show_id: bool = False
    id_required: bool = False
    id_label: str = "App ID"
    id_placeholder: str = ""
    show_key: bool = False
    key_required: bool = False
    key_label: str = "API Key"
    key_placeholder: str = ""
    show_model: bool = False
    model_required: bool = False
    model_placeholder: str = ""
    supports_fetch_models: bool = False
    supports_thinking: bool = False
    option_label: str = ""
    options: Tuple[Tuple[str, str], ...] = ()
    info_hint: str = ""


_PROTOCOL_SPECS_LIST: Tuple[ProtocolSpec, ...] = (
    # ── LLM 大模型接口 ──────────────────────────────────────────────────
    ProtocolSpec(
        code="openai_chat",
        label="OpenAI 兼容 (Chat Completions)",
        short="OpenAI",
        category="llm",
        default_url="https://api.openai.com/v1",
        default_model="gpt-4o-mini",
        show_url=True,
        url_required=True,
        url_placeholder="例如 https://api.deepseek.com/v1",
        show_key=True,
        key_required=True,
        key_placeholder="输入 API Key（本地地址可留空）",
        show_model=True,
        model_required=True,
        model_placeholder="例如 deepseek-chat / gpt-4o-mini / qwen-turbo",
        supports_fetch_models=True,
        supports_thinking=True,
    ),
    ProtocolSpec(
        code="openai_responses",
        label="OpenAI Responses API (/v1/responses)",
        short="Responses",
        category="llm",
        default_url="https://api.openai.com/v1",
        default_model="gpt-4.1-mini",
        show_url=True,
        url_required=True,
        url_placeholder="例如 https://api.openai.com/v1",
        show_key=True,
        key_required=True,
        key_placeholder="输入 OpenAI API Key",
        show_model=True,
        model_required=True,
        model_placeholder="例如 gpt-5-mini / gpt-4.1-mini",
        supports_fetch_models=True,
        supports_thinking=True,
    ),
    ProtocolSpec(
        code="anthropic",
        label="Anthropic Claude (/v1/messages)",
        short="Claude",
        category="llm",
        default_url="https://api.anthropic.com",
        default_model="claude-3-5-haiku-latest",
        show_url=True,
        url_required=True,
        url_placeholder="例如 https://api.anthropic.com",
        show_key=True,
        key_required=True,
        key_placeholder="输入 Anthropic API Key",
        show_model=True,
        model_required=True,
        model_placeholder="例如 claude-3-5-haiku-latest / claude-sonnet-4-20250514",
        supports_fetch_models=True,
        supports_thinking=True,
    ),
    ProtocolSpec(
        code="chatglm",
        label="智谱 AI (BigModel / ChatGLM)",
        short="智谱AI",
        category="llm",
        default_url="https://open.bigmodel.cn/api/paas/v4",
        default_model="glm-4-flash",
        default_proxy="direct",
        show_url=True,
        url_required=False,
        url_placeholder="默认 https://open.bigmodel.cn/api/paas/v4",
        show_key=True,
        key_required=True,
        key_label="API Key",
        key_placeholder="输入智谱 API Key（自动兼容 id.secret 签名与 Bearer）",
        show_model=True,
        model_required=True,
        model_placeholder="例如 glm-4-flash / glm-4-air / glm-4-plus",
        supports_fetch_models=True,
        supports_thinking=True,
    ),
    ProtocolSpec(
        code="gemini",
        label="Google Gemini Pro (原生流式 API)",
        short="Gemini",
        category="llm",
        default_url="https://generativelanguage.googleapis.com",
        default_model="gemini-2.5-flash",
        default_proxy="system",
        show_url=True,
        url_required=True,
        url_placeholder="例如 https://generativelanguage.googleapis.com",
        show_key=True,
        key_required=True,
        key_placeholder="输入 Gemini API Key",
        show_model=True,
        model_required=True,
        model_placeholder="例如 gemini-2.5-flash / gemini-2.0-flash",
        supports_fetch_models=True,
        supports_thinking=True,
    ),
    ProtocolSpec(
        code="ollama",
        label="Ollama (本地离线模型)",
        short="Ollama",
        category="llm",
        default_url="http://127.0.0.1:11434",
        default_model="qwen2.5:7b",
        default_proxy="direct",
        show_url=True,
        url_required=True,
        url_label="Ollama 地址",
        url_placeholder="例如 http://127.0.0.1:11434",
        show_key=False,
        key_required=False,
        show_model=True,
        model_required=True,
        model_placeholder="例如 qwen2.5:7b / llama3.2（可点「获取模型」读取本地列表）",
        supports_fetch_models=True,
        supports_thinking=False,
        info_hint="本地离线运行，无需 API Key；点击「获取模型」可自动读取本机已拉取的 Ollama 模型",
    ),
    # ── 免密翻译 & 词典接口 ──────────────────────────────────────────────
    ProtocolSpec(
        code="google",
        label="Google 翻译 (免密)",
        short="Google",
        category="free",
        default_url="https://translate.google.com",
        default_proxy="system",
        show_url=True,
        url_required=False,
        url_label="镜像地址（可选）",
        url_placeholder="留空默认 https://translate.google.com（可填自建反代地址）",
        info_hint="免密钥开箱即用，同时支持句段翻译与单词释义（海外直连受限时请选「跟随系统代理」）",
    ),
    ProtocolSpec(
        code="bing",
        label="Bing 翻译 (免密)",
        short="Bing",
        category="free",
        default_proxy="direct",
        info_hint="微软 Bing 免费翻译接口，免密钥开箱即用，国内通常支持直连",
    ),
    ProtocolSpec(
        code="bing_dict",
        label="Bing 词典 (免密)",
        short="Bing词典",
        category="dict",
        default_proxy="direct",
        info_hint="微软必应中英词典，免密钥开箱即用，返回音标、词性释义与词形变化（适合查词）",
    ),
    ProtocolSpec(
        code="cambridge_dict",
        label="剑桥词典 (免密)",
        short="剑桥词典",
        category="dict",
        default_proxy="system",
        info_hint="Cambridge Dictionary 英汉词典，免密钥，适合单个英文单词查词与音标释义",
    ),
    ProtocolSpec(
        code="deepl",
        label="DeepL (免费 / 官方 API / DeepLX)",
        short="DeepL",
        category="free",
        default_proxy="system",
        default_option="free",
        option_label="DeepL 接口模式",
        options=DEEPL_MODES,
        info_hint="支持免密内置、官方 Auth Key（:fx 免费版 / Pro）及自定义 DeepLX 端点",
    ),
    ProtocolSpec(
        code="yandex",
        label="Yandex 翻译 (免密)",
        short="Yandex",
        category="free",
        default_proxy="system",
        info_hint="Yandex 免费翻译接口，免密钥开箱即用",
    ),
    ProtocolSpec(
        code="lingva",
        label="Lingva 翻译 (免密镜像)",
        short="Lingva",
        category="free",
        default_url="https://lingva.pot-app.com",
        default_proxy="system",
        show_url=True,
        url_required=False,
        url_label="Lingva 节点地址（可选）",
        url_placeholder="默认 https://lingva.pot-app.com（可填其他 Lingva 镜像）",
        info_hint="开源 Google Translate 免密前端接口，支持自定义镜像地址",
    ),
    # ── 国内云翻译接口 ───────────────────────────────────────────────────
    ProtocolSpec(
        code="alibaba",
        label="阿里翻译 (阿里云机器翻译)",
        short="阿里翻译",
        category="cloud",
        default_proxy="direct",
        show_id=True,
        id_required=True,
        id_label="AccessKey ID",
        id_placeholder="输入阿里云 AccessKey ID",
        show_key=True,
        key_required=True,
        key_label="AccessKey Secret",
        key_placeholder="输入阿里云 AccessKey Secret",
    ),
    ProtocolSpec(
        code="baidu",
        label="百度翻译 (通用翻译 API)",
        short="百度翻译",
        category="cloud",
        default_proxy="direct",
        show_id=True,
        id_required=True,
        id_label="App ID",
        id_placeholder="输入百度翻译开放平台 APP ID",
        show_key=True,
        key_required=True,
        key_label="密钥 (Secret)",
        key_placeholder="输入百度翻译开放平台密钥",
    ),
    ProtocolSpec(
        code="baidu_field",
        label="百度领域翻译 (专业垂直领域)",
        short="百度领域",
        category="cloud",
        default_proxy="direct",
        default_option="it",
        show_id=True,
        id_required=True,
        id_label="App ID",
        id_placeholder="输入百度翻译开放平台 APP ID",
        show_key=True,
        key_required=True,
        key_label="密钥 (Secret)",
        key_placeholder="输入百度翻译开放平台密钥",
        option_label="专业领域",
        options=BAIDU_FIELDS,
    ),
    ProtocolSpec(
        code="caiyun",
        label="彩云小译 (Token)",
        short="彩云小译",
        category="cloud",
        default_proxy="direct",
        show_key=True,
        key_required=True,
        key_label="Token",
        key_placeholder="输入彩云小译 API Token",
        info_hint="彩云小译官方接口，支持中 / 英 / 日高质量互译",
    ),
    ProtocolSpec(
        code="tencent",
        label="腾讯翻译君 (腾讯云 TMT)",
        short="腾讯翻译",
        category="cloud",
        default_proxy="direct",
        show_id=True,
        id_required=True,
        id_label="SecretId",
        id_placeholder="输入腾讯云 SecretId",
        show_key=True,
        key_required=True,
        key_label="SecretKey",
        key_placeholder="输入腾讯云 SecretKey",
    ),
    ProtocolSpec(
        code="transmart",
        label="腾讯交互翻译 (TranSmart)",
        short="腾讯交互",
        category="free",
        default_proxy="direct",
        show_id=True,
        id_required=False,
        id_label="用户名（可选，留空免费）",
        id_placeholder="留空直接免费使用，或填 TranSmart 用户名",
        show_key=True,
        key_required=False,
        key_label="Token（可选，留空免费）",
        key_placeholder="留空直接免费使用，或填 TranSmart Token",
        info_hint="腾讯交互翻译 TranSmart：留空账号与 Token 可直接免费调用，也可填写个人凭证",
    ),
    ProtocolSpec(
        code="volcengine",
        label="火山翻译 (字节火山引擎)",
        short="火山翻译",
        category="cloud",
        default_proxy="direct",
        show_id=True,
        id_required=True,
        id_label="AccessKey ID",
        id_placeholder="输入火山引擎 AccessKey ID",
        show_key=True,
        key_required=True,
        key_label="Secret Access Key",
        key_placeholder="输入火山引擎 Secret Access Key",
    ),
    ProtocolSpec(
        code="niutrans",
        label="小牛翻译 (NiuTrans)",
        short="小牛翻译",
        category="cloud",
        default_proxy="direct",
        show_key=True,
        key_required=True,
        key_label="API Key",
        key_placeholder="输入小牛翻译 API Key",
    ),
    ProtocolSpec(
        code="youdao",
        label="有道翻译 (有道智云)",
        short="有道翻译",
        category="cloud",
        default_proxy="direct",
        show_id=True,
        id_required=True,
        id_label="应用 ID (AppKey)",
        id_placeholder="输入有道智云应用 ID",
        show_key=True,
        key_required=True,
        key_label="应用密钥 (AppSecret)",
        key_placeholder="输入有道智云应用密钥",
        info_hint="同时支持句段翻译与英文单词音标/词性/考试标签词典输出",
    ),
)

PROTOCOL_SPECS: Dict[str, ProtocolSpec] = {s.code: s for s in _PROTOCOL_SPECS_LIST}

API_PROTOCOLS: List[Tuple[str, str]] = [(s.code, s.label) for s in _PROTOCOL_SPECS_LIST]

PROTOCOL_LABELS: Dict[str, str] = {s.code: s.label for s in _PROTOCOL_SPECS_LIST}

PROTOCOL_SHORT: Dict[str, str] = {s.code: s.short for s in _PROTOCOL_SPECS_LIST}

PROTOCOL_PLACEHOLDERS: Dict[str, Tuple[str, str]] = {
    s.code: (s.url_placeholder, s.model_placeholder) for s in _PROTOCOL_SPECS_LIST
}


def is_llm_protocol(protocol: str) -> bool:
    return protocol in LLM_PROTOCOLS


def get_protocol_group(protocol: str) -> str:
    """Return 'api' for AI LLM model protocols, 'interface' for traditional MT & dictionary interfaces."""
    return "api" if is_llm_protocol(protocol) else "interface"


def get_protocols_for_group(group: str) -> List[Tuple[str, str]]:
    target = "api" if group == "api" else "interface"
    return [(code, label) for code, label in API_PROTOCOLS if get_protocol_group(code) == target]


def get_presets_for_group(group: str) -> List[Tuple[str, Tuple[str, str, str]]]:
    target = "api" if group == "api" else "interface"
    return [
        (name, spec)
        for name, spec in API_PRESETS.items()
        if get_protocol_group(spec[0]) == target
    ]


def get_protocol_spec(protocol: str, service_option: str = "") -> ProtocolSpec:
    """Return effective ProtocolSpec, resolving dynamic variants such as DeepL modes."""
    base = PROTOCOL_SPECS.get(protocol, PROTOCOL_SPECS["openai_chat"])
    if base.code == "deepl":
        mode = (service_option or base.default_option or "free").strip().lower()
        if mode == "api":
            return ProtocolSpec(
                code=base.code,
                label=base.label,
                short=base.short,
                category="cloud",
                default_proxy=base.default_proxy,
                default_option="api",
                show_key=True,
                key_required=True,
                key_label="DeepL Auth Key",
                key_placeholder="输入 DeepL Auth Key（自动识别 :fx 免费版 / :dp / 专业版）",
                option_label=base.option_label,
                options=base.options,
                info_hint="官方 API 免费版支持每月 50 万字符（Key 以 :fx 结尾自动走 api-free.deepl.com）",
            )
        if mode == "deeplx":
            return ProtocolSpec(
                code=base.code,
                label=base.label,
                short=base.short,
                category="cloud",
                default_url="http://127.0.0.1:1188/translate",
                default_proxy="direct",
                default_option="deeplx",
                show_url=True,
                url_required=True,
                url_label="DeepLX 接口地址",
                url_placeholder="例如 http://127.0.0.1:1188/translate",
                option_label=base.option_label,
                options=base.options,
                info_hint="连接自建或第三方 DeepLX 服务（POST JSON: source_lang / target_lang / text）",
            )
        return ProtocolSpec(
            code=base.code,
            label=base.label,
            short=base.short,
            category="free",
            default_proxy=base.default_proxy,
            default_option="free",
            option_label=base.option_label,
            options=base.options,
            info_hint="DeepL 免费内置模式（免 Key）；若遇官方风控限制，可切换上方模式为「官方 API」或「DeepLX」",
        )
    return base


THINKING_EFFORTS: List[Tuple[str, str]] = [
    ("low", "低（默认，兼顾速度与准确度）"),
    ("off", "关闭（极速，零思考）"),
    ("medium", "中（适合复杂长难句）"),
    ("high", "高（深度推理，延迟较高）"),
]

THINKING_SHORT: Dict[str, str] = {
    "off": "关",
    "low": "低",
    "medium": "中",
    "high": "高",
}


# Preset name -> (api_protocol, base_url, default_model)
API_PRESETS: Dict[str, Tuple[str, str, str]] = {
    # LLM 大模型
    "OpenAI (Chat Completions)": ("openai_chat", "https://api.openai.com/v1", "gpt-4o-mini"),
    "DeepSeek (OpenAI 兼容)": ("openai_chat", "https://api.deepseek.com/v1", "deepseek-chat"),
    "智谱 AI (ChatGLM)": ("chatglm", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash"),
    "Gemini Pro (Google 原生)": ("gemini", "https://generativelanguage.googleapis.com", "gemini-2.5-flash"),
    "Ollama (本地离线)": ("ollama", "http://127.0.0.1:11434", "qwen2.5:7b"),
    "OpenAI Responses 原生": ("openai_responses", "https://api.openai.com/v1", "gpt-4.1-mini"),
    "Anthropic Claude 原生": ("anthropic", "https://api.anthropic.com", "claude-3-5-haiku-latest"),
    "硅基流动 SiliconFlow": ("openai_chat", "https://api.siliconflow.cn/v1", "Qwen/Qwen2.5-7B-Instruct"),
    "阿里云百炼 DashScope": ("openai_chat", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-turbo"),
    "Moonshot Kimi": ("openai_chat", "https://api.moonshot.cn/v1", "moonshot-v1-8k"),
    "OpenRouter": ("openai_chat", "https://openrouter.ai/api/v1", "openai/gpt-4o-mini"),
    # 免密翻译 & 词典
    "Google 翻译 (免密)": ("google", "https://translate.google.com", ""),
    "Bing 翻译 (免密)": ("bing", "", ""),
    "Bing 词典 (免密)": ("bing_dict", "", ""),
    "剑桥词典 (免密)": ("cambridge_dict", "", ""),
    "DeepL (免费 / API / DeepLX)": ("deepl", "", ""),
    "Yandex 翻译 (免密)": ("yandex", "", ""),
    "Lingva 翻译 (免密)": ("lingva", "https://lingva.pot-app.com", ""),
    # 国内云翻译接口
    "阿里翻译 (阿里云)": ("alibaba", "", ""),
    "百度翻译": ("baidu", "", ""),
    "百度领域翻译": ("baidu_field", "", ""),
    "彩云小译": ("caiyun", "", ""),
    "腾讯翻译君 (腾讯云)": ("tencent", "", ""),
    "腾讯交互翻译 (TranSmart)": ("transmart", "", ""),
    "火山翻译 (字节)": ("volcengine", "", ""),
    "小牛翻译 (NiuTrans)": ("niutrans", "", ""),
    "有道翻译 (有道智云)": ("youdao", "", ""),
}


TARGET_LANGUAGES: List[Tuple[str, str]] = [
    ("auto", "自动（外文 → 中文 / 中文 → 英文）"),
    ("zh-CN", "简体中文"),
    ("en", "English"),
    ("ja", "日本語"),
    ("ko", "한국어"),
    ("fr", "Français"),
    ("de", "Deutsch"),
]


CAPTURE_MODES: List[Tuple[str, str]] = [
    ("auto", "智能双引擎（优先 UIA + 本地 OCR 兜底）"),
    ("ocr", "仅本地 OCR 屏幕取词（网页/图片/PDF/视频通用）"),
    ("uia", "仅 Windows UIA 取词（极速，不支持图片）"),
]


PROXY_MODES: List[Tuple[str, str]] = [
    ("direct", "直连（推荐，国内及中转 API 延迟最低）"),
    ("system", "跟随系统代理（访问海外官方 API 用）"),
]


THEMES: List[Tuple[str, str]] = [
    ("light", "浅色"),
    ("dark", "深色"),
]


TRANSLATION_MODES: List[Tuple[str, str]] = [
    ("hover", "悬停翻译"),
    ("pot", "选中翻译"),
    ("both", "双模式"),
]


TRANSLATION_MODE_DESCRIPTIONS: Dict[str, str] = {
    "hover": "鼠标移至文字停顿即在光标下方弹出译文，移开自动隐藏",
    "pot": "鼠标划选文字松手即自动翻译，同时支持快捷键划词、截图识别与输入窗口",
    "both": "悬停即译与鼠标划选自动翻译、截图识别、输入窗口同时可用",
}


def new_service_id() -> str:
    return uuid.uuid4().hex[:10]


@dataclass
class ServiceProfile:
    """A saved user-configured translation/dictionary service. Name is immutable once saved."""

    id: str = field(default_factory=new_service_id)
    name: str = ""
    api_protocol: str = "openai_chat"
    api_base_url: str = ""
    api_id: str = ""
    api_key: str = ""
    model: str = ""
    service_option: str = ""
    proxy_mode: str = "direct"
    thinking_effort: str = "low"
    enabled: bool = True
    available_models: List[str] = field(default_factory=list)

    def normalized(self) -> "ServiceProfile":
        valid_protocols = {c for c, _ in API_PROTOCOLS}
        valid_efforts = {c for c, _ in THINKING_EFFORTS}
        valid_proxies = {c for c, _ in PROXY_MODES}

        proto = self.api_protocol if self.api_protocol in valid_protocols else "openai_chat"
        base_spec = PROTOCOL_SPECS[proto]
        opt = (self.service_option or "").strip()
        if base_spec.options:
            valid_opts = {k for k, _ in base_spec.options}
            if opt not in valid_opts:
                opt = base_spec.default_option or base_spec.options[0][0]

        clean_models: List[str] = []
        seen: set[str] = set()
        for m in self.available_models or []:
            ms = str(m).strip()
            if ms and ms not in seen:
                seen.add(ms)
                clean_models.append(ms)
        model_str = (self.model or "").strip()
        if model_str and model_str not in seen:
            clean_models.insert(0, model_str)

        fallback_name = model_str or base_spec.short or "未命名服务"
        return ServiceProfile(
            id=(self.id or new_service_id()).strip(),
            name=(self.name or fallback_name).strip(),
            api_protocol=proto,
            api_base_url=(self.api_base_url or "").strip(),
            api_id=(self.api_id or "").strip(),
            api_key=(self.api_key or "").strip(),
            model=model_str,
            service_option=opt,
            proxy_mode=self.proxy_mode if self.proxy_mode in valid_proxies else "direct",
            thinking_effort=self.thinking_effort if self.thinking_effort in valid_efforts else "low",
            enabled=bool(self.enabled),
            available_models=clean_models,
        )

    def group(self) -> str:
        """Return 'api' (AI LLM) or 'interface' (non-LLM MT & dictionary)."""
        return get_protocol_group(self.api_protocol)

    def short_meta(self) -> str:
        """Concise Swiss metadata line for service cards, dropdowns, and popup headers."""
        spec = get_protocol_spec(self.api_protocol, self.service_option)
        if spec.category == "llm":
            model_part = self.model or "未设模型"
            if spec.supports_thinking:
                effort = THINKING_SHORT.get(self.thinking_effort, self.thinking_effort)
                return f"{model_part} · {spec.short} · 思考:{effort}"
            return f"{model_part} · {spec.short}"
        if self.api_protocol == "deepl":
            mode_names = {"free": "免费内置", "api": "官方API", "deeplx": "DeepLX"}
            return f"{spec.short} · {mode_names.get(self.service_option or 'free', '免费内置')}"
        if self.api_protocol == "baidu_field":
            return f"{spec.short} · {self.service_option or 'it'}"
        if spec.category == "dict":
            return f"{spec.short} · 词典"
        if spec.category == "free":
            return f"{spec.short} · 免密"
        return f"{spec.short} · 云接口"

    def display_label(self) -> str:
        meta = self.short_meta()
        if self.name:
            return f"{self.name}  ({meta})"
        return meta


@dataclass
class HotkeyConfig:
    hover_toggle: str = "Alt+Q"
    selection_translate: str = "Alt+D"
    screenshot_translate: str = "Alt+S"
    input_translate: str = "Alt+I"


@dataclass
class AppConfig:
    schema_version: int = 2
    theme: str = "light"
    font_size: int = 14
    translation_mode: str = "both"
    target_language: str = "auto"
    parallel_translate: bool = False
    capture_mode: str = "auto"
    hover_delay_ms: int = 320
    hover_show_source: bool = True
    auto_select_translate: bool = True
    clipboard_listen: bool = False
    minimize_to_tray: bool = True
    timeout_sec: float = 20.0
    max_source_chars: int = 800
    custom_prompt: str = ""
    hotkeys: HotkeyConfig = field(default_factory=HotkeyConfig)
    active_service_id: str = ""
    services: List[ServiceProfile] = field(default_factory=list)

    def ensure_valid(self) -> None:
        if self.theme not in ("light", "dark"):
            self.theme = "light"
        if self.translation_mode not in ("hover", "pot", "both"):
            self.translation_mode = "both"
        self.font_size = max(12, min(20, int(self.font_size)))
        self.hover_delay_ms = max(150, min(2000, int(self.hover_delay_ms)))
        self.timeout_sec = max(5.0, min(60.0, float(self.timeout_sec)))
        self.max_source_chars = max(100, min(3000, int(self.max_source_chars)))

        cleaned: List[ServiceProfile] = []
        seen_ids: set[str] = set()
        for item in self.services:
            svc = (
                item.normalized()
                if isinstance(item, ServiceProfile)
                else ServiceProfile(**item).normalized()
            )
            while svc.id in seen_ids:
                svc.id = new_service_id()
            seen_ids.add(svc.id)
            cleaned.append(svc)

        self.services = cleaned
        self.parallel_translate = False

        if not self.services:
            self.active_service_id = ""
            return

        # Enforce exclusive single-enabled invariant: at most ONE saved API can be enabled at a time
        enabled_services = [s for s in self.services if s.enabled]
        if len(enabled_services) > 1:
            winner = next(
                (s for s in enabled_services if s.id == self.active_service_id),
                enabled_services[0],
            )
            for s in self.services:
                s.enabled = s.id == winner.id
            self.active_service_id = winner.id
        elif len(enabled_services) == 1:
            if not any(s.id == self.active_service_id for s in self.services):
                self.active_service_id = enabled_services[0].id
        else:
            if not any(s.id == self.active_service_id for s in self.services):
                self.active_service_id = self.services[0].id

    def get_active_service(self) -> Optional[ServiceProfile]:
        if not self.services:
            self.active_service_id = ""
            return None
        for s in self.services:
            if s.id == self.active_service_id:
                return s
        enabled = self.get_enabled_service()
        if enabled is not None:
            self.active_service_id = enabled.id
            return enabled
        self.active_service_id = self.services[0].id
        return self.services[0]

    def get_enabled_service(self) -> Optional[ServiceProfile]:
        """Return the single currently enabled API service, or None if none is enabled."""
        for s in self.services:
            if s.enabled:
                return s
        return None

    def get_translation_services(self) -> List[ServiceProfile]:
        """Return the single enabled API service for translation (or [] if none enabled)."""
        enabled = self.get_enabled_service()
        return [enabled] if enabled is not None else []

    def has_service_name(self, name: str) -> bool:
        target = (name or "").strip().lower()
        return any(s.name.strip().lower() == target for s in self.services)

    def select_service(self, service_id: str) -> Optional[ServiceProfile]:
        """Select a saved service as active and exclusively enable it (auto-disables others)."""
        target = next((s for s in self.services if s.id == service_id), None)
        if target is None:
            return None
        self.active_service_id = target.id
        for s in self.services:
            s.enabled = s.id == target.id
        return target

    def set_service_enabled(self, service_id: str, enabled: bool) -> Optional[ServiceProfile]:
        """Toggle a saved service's enabled switch with strict mutual exclusion.
        Enabling one service automatically disables any previously enabled service."""
        target = next((s for s in self.services if s.id == service_id), None)
        if target is None:
            return None
        if enabled:
            for s in self.services:
                s.enabled = s.id == target.id
            self.active_service_id = target.id
        else:
            target.enabled = False
        return target

    def upsert_service(
        self, service: ServiceProfile, set_active: bool = True
    ) -> ServiceProfile:
        """Save service profile. Once saved, an existing service's name is strictly immutable."""
        svc = service.normalized()
        replaced = False
        for i, existing in enumerate(self.services):
            if existing.id == svc.id:
                svc.name = existing.name  # Immutable saved name!
                self.services[i] = svc
                replaced = True
                break
        if not replaced:
            self.services.append(svc)
        if set_active:
            self.active_service_id = svc.id
            if not replaced or svc.enabled:
                for s in self.services:
                    s.enabled = s.id == svc.id
        elif svc.enabled:
            for s in self.services:
                s.enabled = s.id == svc.id
        return svc

    def delete_service(self, service_id: str) -> bool:
        target = next((s for s in self.services if s.id == service_id), None)
        if target is None:
            return False
        was_enabled = target.enabled
        self.services = [s for s in self.services if s.id != service_id]
        if not self.services:
            self.active_service_id = ""
            return True
        if self.active_service_id == service_id:
            self.active_service_id = self.services[0].id
        if was_enabled and not any(s.enabled for s in self.services):
            self.services[0].enabled = True
            self.active_service_id = self.services[0].id
        return True

    def clone(self) -> "AppConfig":
        copied = AppConfig(
            schema_version=self.schema_version,
            theme=self.theme,
            font_size=self.font_size,
            translation_mode=self.translation_mode,
            target_language=self.target_language,
            parallel_translate=self.parallel_translate,
            capture_mode=self.capture_mode,
            hover_delay_ms=self.hover_delay_ms,
            hover_show_source=self.hover_show_source,
            auto_select_translate=self.auto_select_translate,
            clipboard_listen=self.clipboard_listen,
            minimize_to_tray=self.minimize_to_tray,
            timeout_sec=self.timeout_sec,
            max_source_chars=self.max_source_chars,
            custom_prompt=self.custom_prompt,
            hotkeys=HotkeyConfig(**asdict(self.hotkeys)),
            active_service_id=self.active_service_id,
            services=[ServiceProfile(**asdict(s)) for s in self.services],
        )
        copied.ensure_valid()
        return copied

    @classmethod
    def load(cls, path: Path = DEFAULT_CONFIG_PATH) -> "AppConfig":
        if not path.exists():
            cfg = cls()
            cfg.ensure_valid()
            return cfg
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            cfg = cls()
            cfg.ensure_valid()
            return cfg

        if not isinstance(raw, dict):
            cfg = cls()
            cfg.ensure_valid()
            return cfg

        # V2 native format
        if int(raw.get("schema_version", 1)) >= 2 and isinstance(raw.get("services"), list):
            hk_raw = raw.get("hotkeys") or {}
            hk_fields = set(HotkeyConfig.__dataclass_fields__)
            hotkeys = HotkeyConfig(**{k: v for k, v in hk_raw.items() if k in hk_fields})

            s_fields = set(ServiceProfile.__dataclass_fields__)
            services = [
                ServiceProfile(**{k: v for k, v in item.items() if k in s_fields}).normalized()
                for item in raw.get("services", [])
                if isinstance(item, dict)
            ]

            top_fields = {
                f for f in cls.__dataclass_fields__ if f not in ("hotkeys", "services")
            }
            filtered = {k: v for k, v in raw.items() if k in top_fields}
            cfg = cls(**filtered, hotkeys=hotkeys, services=services)
            cfg.ensure_valid()
            return cfg

        # Seamless migration from v0.x config.json (preserves user's API keys & saved profiles!)
        services: List[ServiceProfile] = []
        raw_profiles = raw.get("profiles")
        if isinstance(raw_profiles, list) and raw_profiles:
            for item in raw_profiles:
                if not isinstance(item, dict):
                    continue
                services.append(
                    ServiceProfile(
                        id=str(item.get("id") or new_service_id()),
                        name=str(item.get("name") or item.get("model") or "默认服务"),
                        api_protocol=str(item.get("api_protocol") or "openai_chat"),
                        api_base_url=str(item.get("api_base_url") or ""),
                        api_key=str(item.get("api_key") or ""),
                        model=str(item.get("model") or ""),
                        proxy_mode=str(item.get("proxy_mode") or "direct"),
                        thinking_effort=str(item.get("thinking_effort") or "low"),
                        enabled=True,
                        available_models=list(item.get("available_models") or []),
                    ).normalized()
                )
        else:
            services.append(
                ServiceProfile(
                    id=str(raw.get("active_profile_id") or new_service_id()),
                    name=str(raw.get("model") or "默认服务"),
                    api_protocol=str(raw.get("api_protocol") or "openai_chat"),
                    api_base_url=str(raw.get("api_base_url") or "https://api.deepseek.com/v1"),
                    api_key=str(raw.get("api_key") or ""),
                    model=str(raw.get("model") or "deepseek-chat"),
                    proxy_mode=str(raw.get("proxy_mode") or "direct"),
                    thinking_effort=str(raw.get("thinking_effort") or "low"),
                    enabled=True,
                ).normalized()
            )

        hotkeys = HotkeyConfig(
            hover_toggle=str(raw.get("hotkey") or "Alt+Q"),
            selection_translate="Alt+D",
            screenshot_translate="Alt+S",
            input_translate="Alt+I",
        )
        active_id = str(raw.get("active_profile_id") or services[0].id)
        cfg = cls(
            schema_version=2,
            theme="light",
            target_language=str(raw.get("target_language") or "auto"),
            capture_mode=str(raw.get("capture_mode") or "auto"),
            hover_delay_ms=int(raw.get("hover_delay_ms") or 320),
            hover_show_source=bool(raw.get("show_source_text", True)),
            minimize_to_tray=bool(raw.get("minimize_to_tray", True)),
            timeout_sec=float(raw.get("timeout_sec") or 20.0),
            max_source_chars=int(raw.get("max_source_chars") or 800),
            custom_prompt=str(raw.get("custom_prompt") or ""),
            hotkeys=hotkeys,
            active_service_id=active_id,
            services=services,
        )
        cfg.ensure_valid()
        return cfg

    def save(self, path: Path = DEFAULT_CONFIG_PATH) -> None:
        self.ensure_valid()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


# ── Protocol URL normalization helpers ────────────────────────────────────


def normalize_chat_completions_url(base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return ""
    if url.lower().endswith("/chat/completions"):
        return url
    sep = url.find("://")
    if sep != -1 and "/" not in url[sep + 3 :]:
        return f"{url}/v1/chat/completions"
    return f"{url}/chat/completions"


def normalize_responses_url(base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return ""
    if url.lower().endswith("/responses"):
        return url
    sep = url.find("://")
    if sep != -1 and "/" not in url[sep + 3 :]:
        return f"{url}/v1/responses"
    return f"{url}/responses"


def normalize_anthropic_url(base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return ""
    lower = url.lower()
    if lower.endswith("/messages"):
        return url
    if lower.endswith("/v1"):
        return f"{url}/messages"
    sep = url.find("://")
    if sep != -1 and "/" not in url[sep + 3 :]:
        return f"{url}/v1/messages"
    return f"{url}/messages"


def normalize_gemini_stream_url(base_url: str, model: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return ""
    clean_model = (model or "").strip()
    if clean_model.startswith("models/"):
        clean_model = clean_model[len("models/") :]
    lower = url.lower()
    if ":streamgeneratecontent" in lower:
        if "alt=sse" in lower:
            return url
        return f"{url}{'&' if '?' in url else '?'}alt=sse"
    if lower.endswith("/v1beta") or lower.endswith("/v1"):
        return f"{url}/models/{clean_model}:streamGenerateContent?alt=sse"
    sep = url.find("://")
    if sep != -1 and "/" not in url[sep + 3 :]:
        return f"{url}/v1beta/models/{clean_model}:streamGenerateContent?alt=sse"
    return f"{url}/models/{clean_model}:streamGenerateContent?alt=sse"


def normalize_ollama_chat_url(base_url: str) -> str:
    url = (base_url or "http://127.0.0.1:11434").strip().rstrip("/")
    if not url:
        return "http://127.0.0.1:11434/api/chat"
    if not url.lower().startswith(("http://", "https://")):
        url = f"http://{url}"
    lower = url.lower()
    if lower.endswith("/api/chat"):
        return url
    for suffix in ("/v1/chat/completions", "/v1", "/api/tags", "/api/generate"):
        if lower.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
            break
    return f"{url}/api/chat"


def normalize_chatglm_url(base_url: str) -> str:
    url = (base_url or "https://open.bigmodel.cn/api/paas/v4").strip().rstrip("/")
    if not url:
        return "https://open.bigmodel.cn/api/paas/v4/chat/completions"
    if url.lower().endswith("/chat/completions"):
        return url
    return f"{url}/chat/completions"


def normalize_endpoint_url(protocol: str, base_url: str, model: str = "") -> str:
    if protocol == "openai_responses":
        return normalize_responses_url(base_url)
    if protocol == "anthropic":
        return normalize_anthropic_url(base_url)
    if protocol == "gemini":
        return normalize_gemini_stream_url(base_url, model)
    if protocol == "chatglm":
        return normalize_chatglm_url(base_url)
    if protocol == "ollama":
        return normalize_ollama_chat_url(base_url)
    return normalize_chat_completions_url(base_url)


def normalize_models_list_url(protocol: str, base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if protocol == "ollama":
        url = url or "http://127.0.0.1:11434"
        if not url.lower().startswith(("http://", "https://")):
            url = f"http://{url}"
        lower = url.lower()
        for suffix in ("/api/chat", "/api/generate", "/api/tags", "/v1/chat/completions", "/v1"):
            if lower.endswith(suffix):
                url = url[: -len(suffix)].rstrip("/")
                break
        return f"{url}/api/tags"
    if protocol == "chatglm" and not url:
        url = "https://open.bigmodel.cn/api/paas/v4"
    if not url:
        return ""
    lower = url.lower()
    for suffix in ("/chat/completions", "/responses", "/messages"):
        if lower.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
            lower = url.lower()
            break

    if protocol == "gemini":
        if lower.endswith("/models"):
            return url
        if lower.endswith("/v1beta") or lower.endswith("/v1"):
            return f"{url}/models"
        sep = url.find("://")
        if sep != -1 and "/" not in url[sep + 3 :]:
            return f"{url}/v1beta/models"
        return f"{url}/models"

    if lower.endswith("/models"):
        return url
    sep = url.find("://")
    if sep != -1 and "/" not in url[sep + 3 :]:
        return f"{url}/v1/models"
    return f"{url}/models"
