"""Tests for the redesigned Virtual Mouse frontend (themes, navigation, controls, motion)."""

from __future__ import annotations

import os

import pytest
from PySide6.QtCore import QCoreApplication, QSize
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QMessageBox

from virtual_mouse.actions import GestureMappingConfig
from virtual_mouse.config import EngineConfig
from virtual_mouse.gui.main_window import MainWindow
from virtual_mouse.gui.motion import (
    CollapsibleSection,
    ToggleSwitch,
    set_reduced_motion_override,
)
from virtual_mouse.gui.theme import load_saved_theme, save_theme
from virtual_mouse.gui.widgets import ControlsWidget


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    yield app


def test_navigation_switches_all_five_pages(qapp) -> None:
    win = MainWindow()
    assert len(win.nav_buttons) == 5
    assert win.pages.count() == 5

    for idx in range(5):
        win.nav_buttons[idx].click()
        QCoreApplication.processEvents()
        assert win.pages.currentIndex() == idx
        assert win.nav_buttons[idx].property("active") is True

    win.close()


def test_theme_switching_and_persistence(qapp) -> None:
    original = load_saved_theme()
    try:
        win = MainWindow()
        win._apply_theme("light", persist=True)
        assert win._theme_name == "light"
        assert load_saved_theme() == "light"
        assert "#F6F7F9" in win.styleSheet()

        win._apply_theme("dark", persist=True)
        assert win._theme_name == "dark"
        assert load_saved_theme() == "dark"
        assert "#0D0F14" in win.styleSheet()
        win.close()
    finally:
        save_theme(original)


def test_window_resizing_and_video_preview(qapp) -> None:
    win = MainWindow()
    win.show()
    win.resize(QSize(1120, 720))
    QCoreApplication.processEvents()
    win.resize(QSize(1360, 860))
    QCoreApplication.processEvents()

    # Feed a synthetic frame to VideoPreviewWidget
    img = QImage(320, 240, QImage.Format.Format_RGB888)
    img.fill(0x112233)
    win.video_preview.update_frame(img)
    QCoreApplication.processEvents()
    assert win.video_preview.pixmap() is not None
    assert not win.video_preview.pixmap().isNull()

    win.close()


def test_controls_widget_binds_and_syncs_with_main_window(qapp) -> None:
    cfg = EngineConfig()
    controls = ControlsWidget(cfg)

    emitted: list[EngineConfig] = []
    controls.controls_applied.connect(emitted.append)

    controls.ctrl_sensitivity.set_value(1.85)
    controls.ctrl_scroll_speed.set_value(72.0)
    controls.ctrl_thumb_enabled.setChecked(False)
    controls.ctrl_drag_hold.set_value(0.75)
    controls.apply_btn.click()

    assert len(emitted) == 1
    updated = emitted[0]
    assert updated.mouse.sensitivity == pytest.approx(1.85)
    assert updated.gesture.scroll_speed == pytest.approx(72.0)
    assert updated.gesture.thumb_lock_enabled is False
    assert updated.gesture.drag_hold_duration_s == pytest.approx(0.75)

    # Verify MainWindow synchronization between Controls and Settings
    win = MainWindow(config=cfg)
    win.controls_page.ctrl_sensitivity.set_value(2.1)
    win.controls_page.apply_btn.click()
    assert win.config.mouse.sensitivity == pytest.approx(2.1)
    assert win.settings_page.mse_sensitivity.value() == pytest.approx(2.1)
    win.close()


def test_motion_widgets_and_reduced_motion(qapp, monkeypatch) -> None:
    monkeypatch.setattr(QMessageBox, "critical", lambda *args, **kwargs: None)
    set_reduced_motion_override(True)
    try:
        sw = ToggleSwitch("Test")
        sw.setChecked(True)
        assert sw.isChecked() is True
        assert sw.thumb_pos == pytest.approx(1.0)

        sec = CollapsibleSection("Advanced", expanded=False)
        assert sec.is_expanded() is False
        sec.toggle()
        assert sec.is_expanded() is True
    finally:
        set_reduced_motion_override(None)
