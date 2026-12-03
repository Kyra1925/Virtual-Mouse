"""Resource-path and user-data directory helpers for development and PyInstaller builds."""

from __future__ import annotations

import os
from pathlib import Path
import sys

from virtual_mouse.actions import GestureMappingConfig
from virtual_mouse.config import EngineConfig

APP_DIR_NAME = "VirtualMouse"


def get_base_resource_dir() -> Path:
    """Return the base directory for bundled read-only application assets."""
    meipass = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


def get_resource_path(relative_path: str | Path) -> Path:
    """Resolve a relative asset path for both source execution and PyInstaller."""
    rel = Path(relative_path)
    if rel.is_absolute():
        return rel
    return get_base_resource_dir() / rel


def get_user_data_dir(app_name: str = APP_DIR_NAME) -> Path:
    """Return the per-user writable data directory outside the executable folder."""
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / app_name
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / app_name


def get_user_config_path(user_dir: Path | None = None) -> Path:
    """Return the path to the persistent user EngineConfig JSON file."""
    return (user_dir or get_user_data_dir()) / "config.json"


def get_user_mappings_path(user_dir: Path | None = None) -> Path:
    """Return the path to the persistent user GestureMappingConfig JSON file."""
    return (user_dir or get_user_data_dir()) / "mappings.json"


def _load_default_config() -> EngineConfig:
    """Load default EngineConfig from bundled assets if present, else code defaults."""
    bundled = get_resource_path(Path("assets") / "default_config.json")
    if bundled.is_file():
        return EngineConfig.from_json(bundled)
    return EngineConfig()


def _load_default_mappings() -> GestureMappingConfig:
    """Load default GestureMappingConfig from bundled assets if present, else code defaults."""
    bundled = get_resource_path(Path("assets") / "default_mappings.json")
    if bundled.is_file():
        return GestureMappingConfig.from_json(bundled)
    return GestureMappingConfig()


def ensure_user_config(
    config_path: Path | None = None,
    mappings_path: Path | None = None,
) -> tuple[EngineConfig, GestureMappingConfig, Path, Path]:
    """Load user config & mappings from user-data dir, creating defaults if missing.

    Existing user configuration files are never overwritten.
    """
    user_dir = get_user_data_dir()
    cfg_path = config_path or get_user_config_path(user_dir)
    map_path = mappings_path or get_user_mappings_path(user_dir)

    if map_path.is_file():
        mappings = GestureMappingConfig.from_json(map_path)
    else:
        mappings = _load_default_mappings()
        mappings.to_json(map_path)

    if cfg_path.is_file():
        config = EngineConfig.from_json(cfg_path)
    else:
        config = _load_default_config()
        if config.mappings_file is None:
            config.mappings_file = str(map_path)
        if config.gesture.screenshot_dir == "screenshots":
            config.gesture.screenshot_dir = str(cfg_path.parent / "screenshots")
        config.to_json(cfg_path)

    return config, mappings, cfg_path, map_path
