<div align="center">
  <img src="assets/glance_app_icon.png" alt="Glance Logo" width="96" height="96" />
  <h1>Glance（瞬译）</h1>
  <p><strong>瑞士国际主义极简风格 · Windows 实时大模型翻译工具</strong></p>
  <p>悬停光标即译 · 鼠标划选松手即译 · 离线截图 OCR · 22 种翻译与词典接口一站内置</p>

  <p>
    <strong>简体中文</strong> &nbsp;|&nbsp; <a href="README_EN.md">English</a>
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

## 界面预览

| 瑞士纸白 · 工作台（Light） | 瑞士炭黑 · 接口服务配置（Dark） |
| :---: | :---: |
| ![Glance Light Workspace](docs/screenshots/glance-light.png) | ![Glance Dark API Services](docs/screenshots/glance-services-dark.png) |

<div align="center">
  <img src="docs/screenshots/glance-popup.png" alt="Glance Floating Selection Popup" width="520" />
  <br />
  <sub>光标正下方零打扰流式译文弹窗（支持顶栏一键切换 API 与模型，点击外部或按 Esc 自动收起）</sub>
</div>

---

## 核心特性

- **三种翻译工作方式自由切换**
  - **悬停翻译（`Alt+Q`）**：开启后将鼠标停留在屏幕任意文字上，**光标正下方**即刻流式弹出译文；不抢占前台窗口焦点，移开自动隐藏。内置 **Windows UI Automation + Windows 10/11 系统原生离线 OCR（`Windows.Media.Ocr`）** 双引擎，零模型体积负担，浏览器、IDE、PDF、图片与视频字幕均可取词。
  - **选中翻译（默认支持划选即译）**：在任意 Windows 应用中用鼠标拖拽选中一句话或双击单词，**松手即在光标下方自动弹出译文**（优先 UIA 零剪贴板读取，回退剪贴板序列号无损读取，不破坏原剪贴板图片/文件）；同时支持快捷键划词（`Alt+D`）、截图 OCR（`Alt+S`）、独立输入窗（`Alt+I`）与剪贴板监听。
  - **双模式**：悬停即译与选中自动翻译、截图 OCR、输入窗口同时可用。
- **22 种大模型 / 云翻译 / 免密翻译与词典接口一站内置**
  - **AI 大模型流式接口（6 种）**：原生支持 **OpenAI Chat Completions**、**OpenAI Responses API**、**Anthropic Claude**、**智谱 AI (BigModel/ChatGLM)**、**Google Gemini Pro**、**Ollama (本地离线)**，并内置 DeepSeek / SiliconFlow / 阿里云百炼 / Kimi / OpenRouter 等一键模板。
  - **免密翻译与词典接口（7 种）**：内置 **Google 翻译**、**Bing 翻译**、**Bing 词典**、**剑桥词典**、**DeepL（免费 / 官方 API / DeepLX）**、**Yandex 翻译**、**Lingva 镜像**，免密钥开箱即用。
  - **国内云翻译接口（9 种）**：完整支持 **阿里翻译**、**百度翻译**、**百度领域翻译**、**彩云小译**、**腾讯翻译君**、**腾讯交互翻译 (TranSmart)**、**火山翻译**、**小牛翻译**、**有道翻译**（均采用纯 Python 标准库原生签名实现，零额外体积负担）。
  - 首次启动零默认冗余，由用户自定义配置首个接口；表单依据所选协议**自动动态显示/隐藏所需字段**；支持**自定义名称保存多套服务**（保存后名称永久锁定不可误改），右侧启用开关采用**单选互斥机制**（启用新服务时自动关闭此前启用的服务），支持**「获取模型」**并在工作台、弹窗顶栏与系统托盘随时秒切。
  - 内置 **4 档思考强度选择器**（`关闭 / 低 / 中 / 高`，默认 **`低`**），自动兼容推理模型与普通模型并在参数不支持时自动降级重试。
  - 复用 `httpx` HTTP Keep-Alive 连接池，支持 **直连模式**（绕过异常本地代理，显著降低国内与中转 API 首字延迟）与 **系统代理模式**，内置 512 条 LRU 翻译缓存。
- **瑞士国际主义 UI & 60fps 弹簧动效**
  - 极简 4 栏编号网格架构（`01 工作台` / `02 接口服务` / `03 快捷键` / `04 偏好设置`），其中 `02 接口服务` 细分为 **`API 服务`（AI 大模型）** 与 **`接口翻译`（传统翻译 / 词典）** 双分页；纸白（Swiss Paper）与炭黑（Carbon Noir）双高对比主题 + 瑞士朱红信号色。
  - 摒弃系统原生僵硬控件，全部自绘 **60fps 弹簧物理动效** `SwissDropdown` 下拉菜单、分段开关、折叠抽屉、思考强度条与 3×3 点阵状态灯；静止自动休眠，0% 后台空转 CPU。
  - 完整原生 Windows 集成：独立 `AppUserModelID` + 任务栏 / 标题栏 / 系统托盘矢量图标、单实例防多开唤醒、开机静默驻留托盘。

---

## 下载与安装

前往本仓库的 **[Releases 页面](../../releases)** 下载最新 `v1.0.0` 发布包（无需预装 Python 或任何运行库）：

| 发布包 | 适用人群 | 配置保存位置 | 说明 |
| :--- | :--- | :--- | :--- |
| **`Glance-v1.0.0-Windows-x64-Setup.exe`** | **大多数用户（推荐）** | `%APPDATA%\Glance\config.json` | 标准 Windows 安装向导：支持当前用户免管理员安装、桌面与开始菜单快捷方式、可选开机静默自启与干净卸载 |
| **`Glance-v1.0.0-Windows-x64-Portable.zip`** | 便携 / U 盘 / 免安装用户 | 软件同目录 `config.json` | **解压即用**：内置 `portable.flag`，双击 `Glance.exe` 立即运行，所有配置随文件夹携带 |
| **`Glance-v1.0.0-Source.zip`** | 开发者 / 二次定制 | 项目根目录 `config.json` | 完整纯净源码包（含单元测试、品牌图标与一键打包脚本，不含个人配置与密钥） |

> 校验文件完整性可对照 Releases 附带的 `SHA256SUMS.txt` 执行 `certutil -hashfile <文件名> SHA256`。

---

## 快速上手

1. **配置翻译服务**：打开 Glance → 切换至左侧 **`02 接口服务`** → 按需选择 **`API 服务`**（AI 大模型）或 **`接口翻译`**（Google / Bing / 词典 / DeepL / 百度 / 阿里 / 腾讯 / 有道等）→ 选择模板或协议并点击 **「保存并应用」**。
2. **开始实时翻译**：
   - 在 **`01 工作台`** 选择 **`选中翻译`**（默认已开启 **鼠标划选自动翻译**）：在浏览器、文档或聊天窗口直接拖拽选中一段英文，松手即在光标下方看到译文。
   - 或切换至 **`悬停翻译` / `双模式`**，按下 **`Alt+Q`** 开启悬停实时翻译，把鼠标停在任意文字上即可流式出译文。
3. **快速切换与托盘常驻**：关闭主窗口默认最小化到右下角系统托盘；左键托盘图标打开设置中心，右键可快速切换翻译模式、已保存 API 或触发截图 OCR。

---

## 默认快捷键

所有快捷键均可在 **`03 快捷键`** 页面自定义（录制时自动暂停全局热键防止冲突）：

| 操作 | 默认快捷键 | 说明 |
| :--- | :---: | :--- |
| 开启 / 暂停悬停翻译 | `Alt + Q` | 切换悬停实时取词状态（系统托盘图标变红提示运行中） |
| 鼠标划选自动翻译 | 鼠标拖选 / 双击 | 选中翻译或双模式下默认开启，松手即译 |
| 手动划词翻译 | `Alt + D` | 主动提取当前选中文本并弹出译文面板 |
| 截图 OCR 翻译 | `Alt + S` | 框选屏幕任意区域，调用 Windows 原生离线 OCR 识别并流式翻译 |
| 独立输入翻译窗 | `Alt + I` | 打开可编辑输入译文窗（`Ctrl + Enter` 立即翻译） |
| 关闭当前浮窗 | `Esc` 或点击外部 | 立即收起悬停或选中翻译弹窗 |

---

## 支持的翻译与词典接口（共 22 种）

| 分类 | 内置接口 | 认证方式 / 特点 |
| :--- | :--- | :--- |
| **AI 大模型 (LLM)** | **OpenAI**（Chat Completions & Responses）、**智谱 AI (ChatGLM)**、**Gemini Pro**、**Ollama (离线)**、**Anthropic Claude** | 流式输出、支持「获取模型」、4 档思考强度（默认低）、支持 DeepSeek / 百炼 / 硅基流动 / Kimi / OpenRouter 等兼容中转 |
| **免密翻译与词典** | **Google**、**Bing**、**Bing 词典**、**剑桥词典**、**DeepL**（免费 / 官方 Auth Key / DeepLX）、**Yandex**、**Lingva** | 开箱即用免密钥；词典接口支持音标、词性释义与词形变化展示 |
| **国内云翻译接口** | **阿里翻译**、**百度翻译**、**百度领域翻译**、**彩云小译**、**腾讯翻译君**、**腾讯交互翻译 (TranSmart)**、**火山翻译**、**小牛翻译**、**有道翻译** | 纯标准库原生签名（HMAC-SHA1 / MD5 / TC3-HMAC-SHA256 / Volcengine V4 / 有道 SHA256 v3）；腾讯交互翻译支持留空免密使用 |

---

## 从源码运行与自行打包

### 环境要求
- Windows 10 / 11（64 位）
- Python 3.12+
- 如需编译 `Setup.exe` 安装程序，需安装 [Inno Setup 6](https://jrsoftware.org/isinfo.php)（可通过 `winget install JRSoftware.InnoSetup` 一键安装）

### 本地开发运行

```powershell
# 1. 创建并激活虚拟环境
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. 安装运行依赖
pip install -r requirements.txt

# 3. 启动 Glance
python main.py
```

也可直接双击仓库根目录的 `启动 Glance.bat` 无控制台黑框启动。

### 运行单元测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

### 一键构建全部发布包（Setup.exe + Portable.zip + Source.zip）

```powershell
# 安装构建依赖（含 PyInstaller）
pip install -r requirements-build.txt

# 一键构建全部发行包并自动执行无密钥泄露安全审计
.\.venv\Scripts\python.exe packaging\build_release.py
```

构建产物将输出至 `release/` 目录：
- `release/Glance-v1.0.0-Windows-x64-Setup.exe`
- `release/Glance-v1.0.0-Windows-x64-Portable.zip`
- `release/Glance-v1.0.0-Source.zip`
- `release/SHA256SUMS.txt`

---

## 项目结构

```text
glance/
├── main.py                       # 应用入口（单实例互斥锁、AppUserModelID、--minimized）
├── requirements.txt              # 运行时依赖
├── requirements-build.txt        # 打包构建依赖
├── config.example.json           # 配置结构示例（不含任何密钥）
├── 启动 Glance.bat               # Windows 无黑框快捷启动脚本
├── assets/                       # 品牌图标（glance.ico / glance_app_icon.png / logo.svg）
├── docs/screenshots/             # README 界面展示截图
├── src/
│   ├── app_controller.py         # 核心控制器（悬停轮询、全局划选监测、热键、托盘、并行流式调度）
│   ├── core/
│   │   ├── config.py             # 配置模型、便携/安装路径解析、不可变命名、协议 URL 规范化
│   │   ├── extractor.py          # UI Automation + Windows 原生离线 OCR + 无损剪贴板提取
│   │   ├── hotkeys.py            # Win32 RegisterHotKey + 单实例唤醒消息过滤
│   │   └── translator.py         # 4 协议 SSE 流式引擎、模型发现、思考强度自适应回退、LRU 缓存
│   └── ui/
│       ├── brand.py              # 极简几何品牌渲染与 Win32 任务栏图标注入
│       ├── motion.py             # 60fps 阻尼弹簧物理引擎（自动休眠）
│       ├── theme.py              # 瑞士纸白 / 炭黑双主题色彩系统
│       ├── icons.py              # HiDPI 几何矢量图标绘制
│       ├── widgets.py            # 自研 SwissDropdown / 分段控制 / 思考强度条 / 折叠抽屉 / 点阵灯
│       ├── settings_window.py    # 4 栏编号网格设置中心
│       ├── translate_window.py   # 光标跟随浮窗与多服务对比卡片
│       ├── screenshot_overlay.py # 瑞士朱红框选截图遮罩
│       └── toast_hud.py          # 右下角极简状态提示条
├── packaging/
│   ├── Glance.spec               # PyInstaller 独立可执行打包规格
│   ├── GlanceSetup.iss           # Inno Setup 6 Windows 安装程序脚本
│   ├── ChineseSimplified.isl     # 安装向导简体中文语言包
│   ├── version_info.txt          # Windows EXE PE 版本信息
│   ├── make_wizard_art.py        # 瑞士风格安装向导侧栏图生成脚本
│   └── build_release.py          # 一键构建 Setup / Portable / Source 与安全审计脚本
└── tests/
    └── test_v2.py                # 配置迁移、协议流式、UI 主题切换与打包路径单元测试
```

---

## 隐私与安全说明

- **纯本地直连**：Glance 不包含任何遥测、埋点或中转服务器；所有翻译请求均直接从本机 HTTPS 发送至你自己配置的 API 端点。
- **密钥隔离**：个人 `config.json` 已加入 `.gitignore`，官方发布脚本在打包 `Setup.exe`、`Portable.zip` 与 `Source.zip` 时会自动校验并拦截任何个人配置文件或密钥泄露。

---

## 开源协议与致谢

- 本项目基于 **[MIT License](LICENSE)** 开源。
- 交互与视觉灵感参考：
  - [pot-app/pot-desktop](https://github.com/pot-app/pot-desktop) — 划词、截图 OCR 与多服务并行翻译体验启发
  - [leishifu666/LeiBox](https://github.com/leishifu666/LeiBox) — 弹簧物理动效曲线与微交互启发
  - [minimal-logo-design](https://github.com/dacnay816y62-hub/minimal-logo-design) — 极简几何品牌标识规范
