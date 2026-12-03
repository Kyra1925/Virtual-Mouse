# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for standalone one-file VirtualMouse.exe."""

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

mediapipe_datas = collect_data_files("mediapipe")
cv2_binaries = collect_dynamic_libs("cv2")

hidden_imports = [
    "pynput.keyboard._win32",
    "pynput.mouse._win32",
    "pynput._util.win32",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "cv2",
    "numpy",
    "pyautogui",
    "pygetwindow",
    "pyscreeze",
    "pytweening",
    "pyperclip",
] + collect_submodules("mediapipe.solutions")

a = Analysis(
    ["run_gui.py"],
    pathex=[],
    binaries=cv2_binaries,
    datas=[("assets", "assets"), *mediapipe_datas],
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.QtQuick",
        "PySide6.QtQml",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="VirtualMouse",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/virtual_mouse.ico",
)
