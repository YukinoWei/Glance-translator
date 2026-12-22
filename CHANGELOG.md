# Changelog

All notable changes to **Glance（瞬译）** are documented in this file.

## [1.0.0] - 2026-12-22

### Added
- **Three Translation Modes**:
  - **悬停翻译 (`Alt+Q`)**: Non-activating floating popup below cursor using Windows UI Automation + Windows 10/11 native offline OCR (`Windows.Media.Ocr`).
  - **选中翻译（默认支持划选自动翻译）**: Drag-select or double-click any text to translate on mouse-up (Tier-1 UIA + Tier-2 lossless clipboard fallback), plus Selection hotkey (`Alt+D`), Screenshot Region OCR (`Alt+S`), Standalone Input Window (`Alt+I`), and Clipboard Listener.
  - **双模式**: Run Hover Translate and Auto-Selection Translate simultaneously.
- **22 Built-in Interfaces (`02 接口服务`)** subdivided cleanly into:
  - **API 服务 (AI Models — 6 protocols)**: OpenAI Chat Completions, OpenAI Responses API, Anthropic Claude, 智谱 AI (BigModel / ChatGLM with HS256 JWT), Google Gemini Pro, and Ollama (local offline `/api/chat` + `/api/tags`).
  - **接口翻译 (Traditional MT & Dictionaries — 16 interfaces)**: Google, Bing, Bing 词典, 剑桥词典, DeepL (Free / Official Auth Key / DeepLX), Yandex, Lingva, 阿里翻译, 百度翻译, 百度领域翻译, 彩云小译, 腾讯翻译君, 腾讯交互翻译 (TranSmart), 火山翻译, 小牛翻译, 有道翻译.
- **Strict API Governance**:
  - Zero pre-created default services on fresh install.
  - Immutable custom names once saved (`LOCKED` badge).
  - Global exclusive single-enabled toggle (enabling a service automatically disables the previous one).
  - 4-level thinking effort selector (`off / low / medium / high`, default `low`) with automatic 400/422 fallback.
- **Swiss International Typographic Style UI**:
  - Minimalist 4-section architectural grid (`01 工作台` / `02 接口服务` / `03 快捷键` / `04 偏好设置`), Light Swiss Paper & Dark Carbon Noir themes.
  - Bespoke 60fps spring-animated `SwissDropdown`, segmented controls, accordion drawer, toggles, and 3×3 dot-matrix indicator.
  - Custom Windows AppUserModelID, taskbar/titlebar/tray icon, and single-instance mutex activation.
- **Ultra-Slim Windows Packaging**:
  - Replaced heavy ML OCR stacks with native Windows 10/11 `Windows.Media.Ocr` + pure PySide6 `QImage`, shrinking the Windows installer to ~19.8 MB and Portable ZIP to ~25.2 MB.
  - One-command GitHub Release pipeline (`packaging/build_release.py`) with automated Zero-Secret Audit and `SHA256SUMS.txt`.
