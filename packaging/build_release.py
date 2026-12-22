"""One-command GitHub Release builder for Glance v1.0.0.

Produces three clean, secret-free release artifacts inside `release/`:
  1. Glance-v1.0.0-Windows-x64-Setup.exe     (Inno Setup 6 Windows installer)
  2. Glance-v1.0.0-Windows-x64-Portable.zip  (Unzip-and-run portable bundle)
  3. Glance-v1.0.0-Source.zip                (Clean GitHub source archive)
  4. SHA256SUMS.txt                          (SHA-256 verification manifest)
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PACKAGING_DIR = PROJECT_ROOT / "packaging"
DIST_APP_DIR = PROJECT_ROOT / "dist" / "Glance"
RELEASE_DIR = PROJECT_ROOT / "release"

sys.path.insert(0, str(PROJECT_ROOT))
from src.core.config import APP_NAME, APP_VERSION  # noqa: E402

SETUP_FILENAME = f"{APP_NAME}-v{APP_VERSION}-Windows-x64-Setup.exe"
PORTABLE_FILENAME = f"{APP_NAME}-v{APP_VERSION}-Windows-x64-Portable.zip"
SOURCE_FILENAME = f"{APP_NAME}-v{APP_VERSION}-Source.zip"

PORTABLE_README = f"""====================================================================
  Glance（瞬译）v{APP_VERSION} — Windows x64 解压即用便携版
====================================================================

【快速使用】
1. 将本压缩包解压到任意文件夹（不要直接在压缩包预览窗口中双击运行）。
2. 双击运行「Glance.exe」即可启动，无需安装 Python 或任何运行库。
3. 首次打开后，在左侧「02 接口服务」中可按「API 服务（AI 大模型）」与
   「接口翻译（传统翻译 / 词典）」两大分类选择任意接口（已内置 OpenAI /
   智谱 AI / Gemini Pro / Ollama / Anthropic Claude / 阿里 / 百度 / 彩云小译 /
   腾讯翻译君 / 腾讯交互 / 火山 / 小牛 / 有道 / Google / Bing / Bing 词典 /
   DeepL / 剑桥词典 / Yandex / Lingva 等 22 种接口），填写名称并
   「保存并应用」即可开始实时翻译（免密接口开箱即用）。

【默认快捷键】
  - Alt+Q : 开启 / 暂停 悬停翻译（鼠标停在任意文字上，光标下方即出译文）
  - 选中自动翻译 : 选中翻译模式默认开启，鼠标拖拽/双击选中文字松手即译
  - Alt+D : 划词翻译
  - Alt+S : 截图框选 OCR 翻译（调用 Windows 10/11 系统原生离线 OCR，零模型负担、无需联网识字）
  - Alt+I : 打开独立输入翻译窗口（Ctrl+Enter 快速翻译）

【便携模式说明】
本目录包含「portable.flag」标记文件，你的 API 配置与偏好设置将直接保存在
本目录下的 config.json 中，不会写入系统目录，方便放进 U 盘或同步盘随身携带。
（请勿将包含个人 API Key 的 config.json 上传到公开仓库。）

【项目主页与反馈】
GitHub Releases / README.md 见源码包或项目主页。
"""

# Directories & files strictly excluded from the clean Source ZIP
SOURCE_EXCLUDE_DIRS = {
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".git",
    ".idea",
    "build",
    "dist",
    "release",
    "Output",
    ".pytest_cache",
    "branding",
}
SOURCE_EXCLUDE_FILES = {
    "config.json",
    "Thumbs.db",
    ".DS_Store",
    "desktop.ini",
    "hoverpot.ico",
    "hoverpot_app_icon.png",
    "hoverpot_mark_transparent.png",
    "logo_dir1_mark.svg",
    "logo_dir2_cut.svg",
    "logo_dir3_wordmark.svg",
    "启动悬停翻译.bat",
    "wizard_banner.bmp",
    "wizard_side.bmp",
    "wizard_small.bmp",
}
SOURCE_EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".pyd", ".log"}

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r'"api_key"\s*:\s*"[^"]{8,}"'),
]


def _find_iscc() -> Path:
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ]
    which_iscc = shutil.which("ISCC")
    if which_iscc:
        candidates.insert(0, Path(which_iscc))
    for p in candidates:
        if p.is_file():
            return p
    raise FileNotFoundError(
        "Inno Setup 6 (ISCC.exe) not found. Install via: winget install JRSoftware.InnoSetup"
    )


def _ensure_utf8_bom(path: Path) -> None:
    raw = path.read_bytes()
    if not raw.startswith(b"\xef\xbb\xbf"):
        path.write_bytes(b"\xef\xbb\xbf" + raw)


def _run(cmd: list[str], cwd: Path = PROJECT_ROOT) -> None:
    print(f"[RUN] {' '.join(str(c) for c in cmd)}")
    subprocess.run(cmd, cwd=str(cwd), check=True)


def build_pyinstaller() -> None:
    _run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", str(PACKAGING_DIR / "Glance.spec")])
    exe_path = DIST_APP_DIR / "Glance.exe"
    if not exe_path.is_file():
        raise RuntimeError(f"Expected built executable not found: {exe_path}")


def build_setup_exe() -> Path:
    _run([sys.executable, str(PACKAGING_DIR / "make_wizard_art.py")])
    _ensure_utf8_bom(PACKAGING_DIR / "ChineseSimplified.isl")
    iscc = _find_iscc()
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    _run([str(iscc), str(PACKAGING_DIR / "GlanceSetup.iss")])
    out = RELEASE_DIR / SETUP_FILENAME
    if not out.is_file():
        raise RuntimeError(f"Setup installer not produced: {out}")
    return out


def build_portable_zip() -> Path:
    if not (DIST_APP_DIR / "Glance.exe").is_file():
        raise RuntimeError(f"Missing built app directory: {DIST_APP_DIR}")
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    out = RELEASE_DIR / PORTABLE_FILENAME
    root_folder = f"{APP_NAME}-v{APP_VERSION}-Portable"

    if out.exists():
        out.unlink()

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for file_path in sorted(DIST_APP_DIR.rglob("*")):
            if not file_path.is_file():
                continue
            if file_path.name.lower() == "config.json":
                continue
            arcname = f"{root_folder}/{file_path.relative_to(DIST_APP_DIR).as_posix()}"
            zf.write(file_path, arcname)

        # Marker file activating self-contained portable config.json storage
        zf.writestr(
            f"{root_folder}/portable.flag",
            "Glance Portable Mode Marker — keeps config.json inside this folder.\n",
        )
        zf.writestr(f"{root_folder}/使用说明-README.txt", PORTABLE_README)
        if (PROJECT_ROOT / "LICENSE").is_file():
            zf.write(PROJECT_ROOT / "LICENSE", f"{root_folder}/LICENSE")

    return out


def _iter_clean_source_files() -> list[tuple[Path, str]]:
    """Collect all clean GitHub repository files (excluding venv, secrets, build outputs, legacy assets)."""
    collected: list[tuple[Path, str]] = []
    for dirpath, dirnames, filenames in os.walk(PROJECT_ROOT):
        rel_dir = Path(dirpath).relative_to(PROJECT_ROOT)
        dirnames[:] = sorted(
            d for d in dirnames if d not in SOURCE_EXCLUDE_DIRS and not d.endswith(".egg-info")
        )
        for fname in sorted(filenames):
            if fname in SOURCE_EXCLUDE_FILES:
                continue
            fpath = Path(dirpath) / fname
            if fpath.suffix.lower() in SOURCE_EXCLUDE_SUFFIXES:
                continue
            rel_posix = (rel_dir / fname).as_posix() if str(rel_dir) != "." else fname
            collected.append((fpath, rel_posix))
    return collected


def build_source_zip() -> Path:
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    out = RELEASE_DIR / SOURCE_FILENAME
    root_folder = f"{APP_NAME}-v{APP_VERSION}-Source"

    if out.exists():
        out.unlink()

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fpath, rel_posix in _iter_clean_source_files():
            zf.write(fpath, f"{root_folder}/{rel_posix}")

    return out


def export_github_repo_dir() -> Path:
    """Export a clean, ready-to-push/upload GitHub repository folder under release/Glance-GitHub/."""
    target = RELEASE_DIR / f"{APP_NAME}-GitHub"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)
    for fpath, rel_posix in _iter_clean_source_files():
        dest = target / rel_posix
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fpath, dest)
    return target


def audit_zip_for_secrets(zip_path: Path) -> None:
    """Verify no personal config.json or live API keys exist inside a release archive."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            base = Path(info.filename).name.lower()
            if base == "config.json":
                raise RuntimeError(f"SECURITY BLOCK: personal config.json found in {zip_path.name}!")
            if info.file_size <= 256_000 and Path(info.filename).suffix.lower() in {
                ".py",
                ".json",
                ".txt",
                ".md",
                ".bat",
                ".iss",
                ".isl",
                ".spec",
                ".yaml",
                ".yml",
            }:
                text = zf.read(info.filename).decode("utf-8", errors="ignore")
                for pat in SECRET_PATTERNS:
                    m = pat.search(text)
                    if m:
                        # Ignore synthetic unit test dummy values like sk-keep-me / sk-1 / sk-test
                        val = m.group(0)
                        if any(tok in val for tok in ("sk-keep", "sk-test", "sk-fake", "sk-example", "sk-xxx")):
                            continue
                        raise RuntimeError(
                            f"SECURITY BLOCK: potential secret pattern in {zip_path.name}:{info.filename}"
                        )
    print(f"[AUDIT PASS] {zip_path.name}: zero personal config.json & zero live secrets.")


def write_checksums(files: list[Path]) -> Path:
    lines = []
    for p in files:
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        lines.append(f"{h.hexdigest()}  {p.name}")
    manifest = RELEASE_DIR / "SHA256SUMS.txt"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Glance GitHub release packages.")
    parser.add_argument(
        "--skip-pyinstaller",
        action="store_true",
        help="Reuse existing dist/Glance build instead of re-running PyInstaller.",
    )
    args = parser.parse_args()

    if not args.skip_pyinstaller:
        build_pyinstaller()

    # Safety check: ensure dist/Glance has no config.json
    dist_cfg = DIST_APP_DIR / "config.json"
    if dist_cfg.exists():
        dist_cfg.unlink()

    setup_exe = build_setup_exe()
    portable_zip = build_portable_zip()
    source_zip = build_source_zip()
    github_dir = export_github_repo_dir()

    audit_zip_for_secrets(portable_zip)
    audit_zip_for_secrets(source_zip)

    checksums = write_checksums([setup_exe, portable_zip, source_zip])

    print("\n=== RELEASE ARTIFACTS READY ===")
    for p in (setup_exe, portable_zip, source_zip, checksums):
        mb = p.stat().st_size / (1024 * 1024)
        print(f"  {p.name:<44} {mb:7.2f} MB  -> {p}")
    print(f"  {github_dir.name + '/':<44}   DIR    -> {github_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
