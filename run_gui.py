"""Desktop GUI entrypoint for Virtual Mouse."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from virtual_mouse.gui.main_window import MainWindow
from virtual_mouse.gui.theme import create_app_icon
from virtual_mouse.paths import ensure_user_config
from virtual_mouse.single_instance import SingleInstanceLock


def _ensure_std_streams() -> None:
    """Ensure sys.stdout and sys.stderr are valid in windowed PyInstaller builds."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Virtual Mouse Desktop GUI")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional path to a JSON EngineConfig file.",
    )
    parser.add_argument(
        "--mappings",
        type=Path,
        default=None,
        help="Optional path to a JSON GestureMappingConfig file.",
    )
    parser.add_argument(
        "--autostart",
        action="store_true",
        help="Automatically start webcam tracking on launch.",
    )
    parser.add_argument(
        "--allow-multiple",
        action="store_true",
        help="Allow launching multiple instances (disabled by default).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    _ensure_std_streams()
    args = parse_args(argv)

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Virtual Mouse")
    app.setOrganizationName("VirtualMouse")
    app.setWindowIcon(create_app_icon())

    instance_lock = SingleInstanceLock()
    if not args.allow_multiple and not instance_lock.acquire():
        QMessageBox.information(
            None,
            "Virtual Mouse",
            "Virtual Mouse is already running.\nCheck your taskbar or system tray.",
        )
        return 0

    try:
        config, mappings, cfg_path, map_path = ensure_user_config(
            config_path=args.config,
            mappings_path=args.mappings,
        )
    except Exception as exc:
        QMessageBox.critical(
            None,
            "Configuration Error",
            f"Failed to load or initialize user configuration:\n{exc}",
        )
        instance_lock.release()
        return 1

    try:
        window = MainWindow(
            config=config,
            mappings=mappings,
            config_path=cfg_path,
            mappings_path=map_path,
        )
        app.aboutToQuit.connect(window.stop_tracking)
        window.show()

        if args.autostart:
            window.start_tracking()

        return app.exec()
    finally:
        instance_lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
