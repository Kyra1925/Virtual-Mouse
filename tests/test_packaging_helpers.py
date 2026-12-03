"""Tests for resource paths, user-data config persistence, and single-instance lock."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import uuid

import pytest
from PySide6.QtWidgets import QApplication

from virtual_mouse.actions import GestureMappingConfig
from virtual_mouse.config import EngineConfig
from virtual_mouse.gui.main_window import MainWindow
from virtual_mouse.paths import (
    ensure_user_config,
    get_resource_path,
    get_user_data_dir,
)
from virtual_mouse.single_instance import SingleInstanceLock


def test_get_resource_path_dev_and_frozen(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    dev_path = get_resource_path("assets/virtual_mouse.ico")
    assert dev_path.is_file()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    frozen_path = get_resource_path("assets/default_config.json")
    assert frozen_path == tmp_path / "assets" / "default_config.json"


def test_get_user_data_dir_uses_appdata(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    if os.name == "nt":
        monkeypatch.setenv("APPDATA", str(tmp_path))
    else:
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert get_user_data_dir() == tmp_path / "VirtualMouse"


def test_ensure_user_config_creates_defaults_and_preserves_existing(tmp_path: Path) -> None:
    cfg_path = tmp_path / "nested" / "config.json"
    map_path = tmp_path / "nested" / "mappings.json"

    cfg, mappings, out_cfg, out_map = ensure_user_config(cfg_path, map_path)
    assert out_cfg == cfg_path
    assert out_map == map_path
    assert cfg_path.is_file()
    assert map_path.is_file()
    assert cfg.mappings_file == str(map_path)

    # Modify user config & mappings on disk, then verify re-running does not overwrite them.
    cfg.mouse.sensitivity = 1.75
    cfg.to_json(cfg_path)
    mappings.set_binding("double_click", "noop")
    mappings.to_json(map_path)

    loaded_cfg, loaded_map, _, _ = ensure_user_config(cfg_path, map_path)
    assert loaded_cfg.mouse.sensitivity == pytest.approx(1.75)
    binding = loaded_map.get_binding("double_click")
    assert binding is not None and binding.action == "noop"


def test_single_instance_lock_prevents_duplicate() -> None:
    mutex_name = f"Local\\VirtualMouse_Test_{uuid.uuid4().hex}"
    lock1 = SingleInstanceLock(mutex_name)
    lock2 = SingleInstanceLock(mutex_name)

    assert lock1.acquire() is True
    try:
        assert lock2.acquire() is False
    finally:
        lock1.release()

    assert lock2.acquire() is True
    lock2.release()


def test_main_window_persists_settings_and_mappings(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _ = QApplication.instance() or QApplication([])

    cfg_path = tmp_path / "config.json"
    map_path = tmp_path / "mappings.json"
    cfg = EngineConfig()
    mappings = GestureMappingConfig()

    win = MainWindow(
        config=cfg,
        mappings=mappings,
        config_path=cfg_path,
        mappings_path=map_path,
    )
    try:
        win.settings_page.mse_sensitivity.setValue(1.42)
        win.settings_page.apply_btn.click()
        reloaded_cfg = EngineConfig.from_json(cfg_path)
        assert reloaded_cfg.mouse.sensitivity == pytest.approx(1.42)

        win.mapping_page._combos["double_click"].setCurrentText("noop")
        win.mapping_page.apply_btn.click()
        reloaded_map = GestureMappingConfig.from_json(map_path)
        binding = reloaded_map.get_binding("double_click")
        assert binding is not None and binding.action == "noop"
    finally:
        win.close()
