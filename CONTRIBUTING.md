# Contributing to Glance

感谢你对 **Glance（瞬译）** 的关注与支持！欢迎提交 Issue、翻译接口适配或 Pull Request。

## 开发环境搭建

- Windows 10 / 11 (x64)
- Python 3.12+

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## 运行测试

提交代码前请确保全部单元测试通过：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 开发约束

1. **禁止提交个人配置与密钥**：`config.json` 已在 `.gitignore` 中忽略，切勿将真实 API Key 写入任何代码或测试文件。
2. **保持极简体积**：新增翻译接口请优先使用 Python 标准库与已内置的 `httpx`，避免引入 `opencv`、`numpy`、`onnxruntime`、`beautifulsoup4` 等重型依赖。
3. **保持瑞士极简设计规范**：所有新增控件应使用 `src/ui/widgets.py` 中的 `SwissDropdown` / `SwissToggle` / `SwissSegmentedControl` 及 `src/ui/theme.py` 主题 Token，同时兼顾浅色与深色模式。

## 构建发行包

```powershell
pip install -r requirements-build.txt
.\.venv\Scripts\python.exe packaging\build_release.py
```
