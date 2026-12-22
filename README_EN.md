<div align="center">
  <img src="assets/glance_app_icon.png" alt="Glance Logo" width="96" height="96" />
  <h1>Glance</h1>
  <p><strong>Swiss International Typographic Style · Real-Time Windows Translator</strong></p>
  <p>Hover-to-Translate · Auto Selection Translate · Native Offline OCR · 22 Built-in LLM, Cloud MT &amp; Dictionary Interfaces</p>

  <p>
    <a href="README.md">简体中文</a> &nbsp;|&nbsp; <strong>English</strong>
  </p>

  <p>
    <img src="https://img.shields.io/badge/Version-v1.0.0-E1261C?style=flat-square" alt="Version v1.0.0" />
    <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-111111?style=flat-square" alt="Windows 10/11 x64" />
    <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square" alt="Python 3.12+" />
    <img src="https://img.shields.io/badge/UI-PySide6%20%7C%20Swiss%20Grid-222222?style=flat-square" alt="PySide6 Swiss Grid" />
    <img src="https://img.shields.io/badge/License-MIT-00875A?style=flat-square" alt="MIT License" />
  </p>
</div>

---

## Preview

| Swiss Paper · Workspace (Light) | Carbon Noir · Interface Services (Dark) |
| :---: | :---: |
| ![Glance Light Workspace](docs/screenshots/glance-light.png) | ![Glance Dark Services](docs/screenshots/glance-services-dark.png) |

<div align="center">
  <img src="docs/screenshots/glance-popup.png" alt="Glance Floating Selection Popup" width="520" />
  <br />
  <sub>Non-intrusive streaming popup directly beneath your cursor — switch services on the fly, dismiss with Esc or outside click.</sub>
</div>

---

## Key Features

- **Three Seamless Translation Modes**
  - **Hover Translate (`Alt+Q`)**: Point your cursor at any on-screen text to stream translations right below the cursor without stealing window focus. Powered by **Windows UI Automation + Windows 10/11 Native Offline OCR (`Windows.Media.Ocr`)** — zero bundled ML models, works across browsers, IDEs, PDFs, images, and video subtitles.
  - **Selection Translate (Auto-Translate on Mouse-Up)**: Drag-select a sentence or double-click a word in any app to translate automatically upon release (Tier-1 UIA zero-clipboard capture with lossless clipboard sequence fallback). Also supports Selection hotkey (`Alt+D`), Screenshot Region OCR (`Alt+S`), Standalone Input Window (`Alt+I`), and Clipboard Listener.
  - **Dual Mode**: Keep Hover Translate and Auto-Selection Translate active together.
- **22 Built-in Interfaces (`02 接口服务`) — Cleanly Subdivided**
  - **API Services (6 AI LLM Protocols)**: OpenAI Chat Completions, OpenAI Responses API, Anthropic Claude, Zhipu AI (BigModel / ChatGLM with HS256 JWT), Google Gemini Pro, and Ollama (local offline `/api/chat` + `/api/tags`), with presets for DeepSeek, SiliconFlow, DashScope, Moonshot Kimi, and OpenRouter.
  - **Translate Interfaces (16 Cloud MT & Free Dictionary Engines)**: Google, Bing, Bing Dictionary, Cambridge Dictionary, DeepL (Free / Official Auth Key / DeepLX), Yandex, Lingva, Alibaba Cloud, Baidu, Baidu Domain Field, Caiyun XiaoYi, Tencent TMT, Tencent TranSmart, Volcengine, NiuTrans, and Youdao.
  - Zero pre-created dummy services on first launch, immutable custom names once saved, global exclusive single-enabled switch, dynamic model discovery, and 4-level thinking effort (`off / low / medium / high`, default `low`) with automatic fallback.
- **Swiss International Style UI & Ultra-Slim Footprint**
  - Crisp 4-section numbered grid (`01 Workspace` / `02 Interface Services` / `03 Hotkeys` / `04 Preferences`), Light Paper & Dark Carbon Noir themes, custom 60fps spring-physics `SwissDropdown` and controls.
  - **~19.8 MB Windows Installer** / **~25.2 MB Portable ZIP** — pure stdlib + `httpx` + `PySide6-Essentials` + Windows native WinRT OCR.

---

## Download & Installation

Grab the latest release from **[GitHub Releases](../../releases)** (no Python installation required):

| Artifact | Best For | Config Location | Notes |
| :--- | :--- | :--- | :--- |
| **`Glance-v1.0.0-Windows-x64-Setup.exe`** | Most users (Recommended) | `%APPDATA%\Glance\config.json` | Per-user installer (no admin UAC required), Desktop/Start Menu shortcuts, optional auto-start minimized |
| **`Glance-v1.0.0-Windows-x64-Portable.zip`** | Portable / USB use | `config.json` next to `Glance.exe` | Unzip and run `Glance.exe` immediately (`portable.flag` included) |
| **`Glance-v1.0.0-Source.zip`** | Developers | Project root `config.json` | Clean secret-free source archive with unit tests & build scripts |

Verify checksums against `SHA256SUMS.txt`:
```powershell
certutil -hashfile Glance-v1.0.0-Windows-x64-Setup.exe SHA256
```

---

## Default Hotkeys

| Action | Default Hotkey | Description |
| :--- | :---: | :--- |
| Toggle Hover Translate | `Alt + Q` | Start / pause real-time cursor hover translation |
| Auto Selection Translate | Mouse drag / double-click | Translates selected text on mouse release |
| Selection Translate | `Alt + D` | Manually translate the current selection |
| Screenshot Region OCR | `Alt + S` | Drag a screen region for native offline OCR + translation |
| Standalone Input Window | `Alt + I` | Open editable input translation window (`Ctrl + Enter`) |
| Dismiss Popup | `Esc` / click outside | Close floating translation popup |

---

## Run & Build from Source

```powershell
# 1. Create virtual environment & install dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Launch Glance
python main.py

# 3. Run unit tests
python -m unittest discover -s tests -v

# 4. Build Setup.exe, Portable.zip, Source.zip & SHA256SUMS.txt
pip install -r requirements-build.txt
python packaging\build_release.py
```

---

## License

Released under the [MIT License](LICENSE).
