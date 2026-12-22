# -*- mode: python ; coding: utf-8 -*-
"""Ultra-slim PyInstaller spec for Glance v1.0.0 (Windows x64).

Uses Windows 10/11 native offline OCR (Windows.Media.Ocr via lightweight winrt)
and pure PySide6 QtGui QImage — ZERO OpenCV, ZERO ONNXRuntime, ZERO NumPy, ZERO Pillow.
Never bundles any personal `config.json`.
"""

from pathlib import Path
from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

PROJECT_ROOT = Path(SPECPATH).resolve().parent

datas = [
    (str(PROJECT_ROOT / "assets" / "glance.ico"), "assets"),
    (str(PROJECT_ROOT / "assets" / "glance_app_icon.png"), "assets"),
]
datas += collect_data_files("certifi")
datas += collect_data_files("uiautomation")

binaries = []
binaries += collect_dynamic_libs("uiautomation")
binaries += collect_dynamic_libs("winrt")

hiddenimports = [
    "httpx",
    "httpcore",
    "httpcore._sync",
    "h11",
    "certifi",
    "idna",
    "anyio",
    "mss",
    "mss.windows",
    "uiautomation",
    "comtypes",
    "comtypes.client",
    "comtypes.stream",
    "shiboken6",
]
hiddenimports += collect_submodules("winrt")

excludes = [
    # Heavy ML / imaging / scientific stacks completely eliminated
    "cv2",
    "numpy",
    "onnxruntime",
    "rapidocr_onnxruntime",
    "PIL",
    "Pillow",
    "shapely",
    "pyclipper",
    "yaml",
    "PyYAML",
    "scipy",
    "matplotlib",
    "pandas",
    "tkinter",
    "_tkinter",
    "IPython",
    "jupyter",
    "pytest",
    # Unused Python stdlib bloat
    "unittest",
    "test",
    "pydoc",
    "doctest",
    "distutils",
    "lib2to3",
    "ensurepip",
    "venv",
    "pip",
    "setuptools",
    "pkg_resources",
    "sqlite3",
    "_sqlite3",
    "xmlrpc",
    "ftplib",
    "imaplib",
    "poplib",
    "smtplib",
    "telnetlib",
    "nntplib",
    "turtle",
    "turtledemo",
    "curses",
    "bdb",
    "pdb",
    "cProfile",
    "profile",
    "pstats",
    "idlelib",
    # Unused PySide6 modules (keep QtCore, QtGui, QtWidgets only)
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DAnimation",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtSql",
    "PySide6.QtNetwork",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtPositioning",
    "PySide6.QtLocation",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtRemoteObjects",
    "PySide6.QtScxml",
    "PySide6.QtStateMachine",
    "PySide6.QtTest",
    "PySide6.QtXml",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtPrintSupport",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
]

a = Analysis(
    [str(PROJECT_ROOT / "main.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=2,
)

# Prune unneeded Qt6 modules, unused plugins, x86 DLLs, and accidental heavy libs
_DROP_SUBSTRINGS = (
    # Unused Qt6 core DLLs
    "qt6network",
    "qt6qml",
    "qt6quick",
    "qt6sql",
    "qt6opengl",
    "qt6pdf",
    "qt6svg",
    "qt6dbus",
    "qt6virtualkeyboard",
    "opengl32sw.dll",
    "d3dcompiler_47.dll",
    # Unused Qt6 plugins (we only need qwindows.dll, qico.dll, qmodernwindowsstyle.dll)
    "qdirect2d.dll",
    "qoffscreen.dll",
    "qminimal.dll",
    "qtiff.dll",
    "qjpeg.dll",
    "qwebp.dll",
    "qicns.dll",
    "qgif.dll",
    "qsvg.dll",
    "qtga.dll",
    "qwbmp.dll",
    "qsvgicon.dll",
    "qtuiotouchplugin.dll",
    # Unused 32-bit UIA DLL (x64-only build)
    "uiautomationclient_vc140_x86.dll",
    # Unused stdlib DLLs
    "sqlite3.dll",
    "_sqlite3.pyd",
    # Double safety against heavy libs
    "opencv_videoio_ffmpeg",
    "cv2.pyd",
    "onnxruntime",
)

def _norm(p: str) -> str:
    return p.replace("\\", "/").lower()

# Deduplicate MSVC runtime DLLs copied redundantly into PySide6/ and shiboken6/
_ROOT_CRT = {"msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll"}
_existing_root_bins = {Path(b[0]).name.lower() for b in a.binaries if "/" not in b[0].replace("\\", "/")}

filtered_bins = []
for b in a.binaries:
    np = _norm(b[0])
    if any(sub in np for sub in _DROP_SUBSTRINGS):
        continue
    base = Path(np).name
    if (np.startswith("pyside6/") or np.startswith("shiboken6/")) and base in _ROOT_CRT and base in _existing_root_bins:
        continue
    filtered_bins.append(b)
a.binaries = filtered_bins

a.datas = [
    d for d in a.datas
    if not any(
        sub in _norm(d[0])
        for sub in (
            "pyside6/translations",
            "uiautomationclient_vc140_x86.dll",
            ".pyi",
        )
    )
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Glance",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(PROJECT_ROOT / "assets" / "glance.ico"),
    version=str(PROJECT_ROOT / "packaging" / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Glance",
)
