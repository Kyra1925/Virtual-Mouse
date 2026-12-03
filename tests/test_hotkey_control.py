"""Tests for Global Hotkey Control, UI recording, persistence, and lifecycle."""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from tests.test_stage3_gui import _make_fake_engine, _pump_until
from virtual_mouse.actions import GestureMappingConfig
from virtual_mouse.config import EngineConfig
from virtual_mouse.gui.hotkey import (
    DEFAULT_HOTKEY,
    GlobalHotkeyManager,
    load_saved_hotkey,
    parse_hotkey,
    save_hotkey,
)
from virtual_mouse.gui.main_window import MainWindow
from virtual_mouse.gui.widgets import HotkeyControlWidget
from virtual_mouse.gui.worker import WorkerState


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    yield app


class FakeKeyListener:
    """In-memory stand-in for pynput.keyboard.Listener."""

    instances: list[FakeKeyListener] = []

    def __init__(self, on_press, on_release) -> None:
        self.on_press = on_press
        self.on_release = on_release
        self.daemon = False
        self.started = False
        self.stopped = False
        FakeKeyListener.instances.append(self)

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True


def _vk_key(vk: int) -> SimpleNamespace:
    return SimpleNamespace(vk=vk, char=None)


def test_sidebar_removed_gestures_and_added_hotkey_control(qapp) -> None:
    FakeKeyListener.instances.clear()
    win = MainWindow(hotkey_listener_factory=FakeKeyListener)
    labels = [btn.text().strip() for btn in win.nav_buttons]
    assert labels == ["Dashboard", "Hotkey Control", "Controls", "Mappings", "Settings"]
    assert "Gestures" not in labels
    win.close()


def test_hotkey_manager_no_duplicate_listeners_and_anti_repeat(qapp) -> None:
    FakeKeyListener.instances.clear()
    mgr = GlobalHotkeyManager(hotkey="Ctrl+Alt+M", listener_factory=FakeKeyListener)
    assert mgr.start() is True
    assert mgr.start() is True  # Calling start again must not spawn a second listener
    assert len(FakeKeyListener.instances) == 1

    listener = FakeKeyListener.instances[0]
    triggered: list[bool] = []
    mgr.hotkey_triggered.connect(lambda: triggered.append(True))

    # Simulate holding Ctrl (0x11 / 17) + Alt (0x12 / 18) + M (0x4D / 77)
    from pynput.keyboard import Key

    mgr._on_press(Key.ctrl_l)
    mgr._on_press(Key.alt_l)
    mgr._on_press(_vk_key(0x4D))
    # Repeated key-press while still held must NOT re-trigger
    mgr._on_press(_vk_key(0x4D))
    mgr._on_press(_vk_key(0x4D))
    QCoreApplication.processEvents()
    assert len(triggered) == 1

    # Release M and press again -> triggers second time
    mgr._on_release(_vk_key(0x4D))
    mgr._on_press(_vk_key(0x4D))
    QCoreApplication.processEvents()
    assert len(triggered) == 2

    mgr.stop()
    assert listener.stopped is True
    assert mgr.is_running is False


def test_hotkey_starts_and_stops_virtual_mouse_even_when_minimized(qapp, monkeypatch) -> None:
    monkeypatch.setattr(QMessageBox, "critical", lambda *args, **kwargs: None)
    FakeKeyListener.instances.clear()
    original_hotkey = load_saved_hotkey()
    save_hotkey(DEFAULT_HOTKEY)

    try:
        def factory(cfg: EngineConfig, maps: GestureMappingConfig):
            engine, *_ = _make_fake_engine(cfg, maps)
            return engine

        win = MainWindow(engine_factory=factory, hotkey_listener_factory=FakeKeyListener)
        win.showMinimized()
        QCoreApplication.processEvents()

        assert len(FakeKeyListener.instances) == 1
        listener = FakeKeyListener.instances[0]
        assert listener.started is True
        assert win._worker_state == WorkerState.STOPPED

        # 1. Press Ctrl+Alt+M -> starts Virtual Mouse
        from pynput.keyboard import Key

        listener.on_press(Key.ctrl_l)
        listener.on_press(Key.alt_l)
        listener.on_press(_vk_key(0x4D))
        _pump_until(lambda: win._worker_state == WorkerState.RUNNING)
        assert "Running" in win.hotkey_dashboard_card.state_badge.text()

        # Release M, then press again -> stops Virtual Mouse
        listener.on_release(_vk_key(0x4D))
        listener.on_press(_vk_key(0x4D))
        _pump_until(lambda: win._worker_state == WorkerState.STOPPED)
        assert "Stopped" in win.hotkey_dashboard_card.state_badge.text()

        # 2. Manual Start/Stop still works
        win.start_tracking()
        _pump_until(lambda: win._worker_state == WorkerState.RUNNING)
        win.stop_tracking()
        _pump_until(lambda: win._worker_state == WorkerState.STOPPED)

        win.close()
        assert listener.stopped is True
    finally:
        save_hotkey(original_hotkey)


def test_hotkey_control_ui_recording_validation_and_persistence(qapp) -> None:
    original_hotkey = load_saved_hotkey()
    try:
        save_hotkey(DEFAULT_HOTKEY)
        FakeKeyListener.instances.clear()
        win = MainWindow(hotkey_listener_factory=FakeKeyListener)
        page: HotkeyControlWidget = win.hotkey_page

        assert page.current_hotkey_lbl.text() == "Ctrl + Alt + M"
        page.change_btn.click()
        assert page.recorder.is_recording is True
        assert page.save_btn.isEnabled() is False

        # Invalid bare key 'K' without modifier
        bad_ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_K, Qt.KeyboardModifier.NoModifier)
        page.recorder.keyPressEvent(bad_ev)
        assert page.validation_lbl.isHidden() is False
        assert page.save_btn.isEnabled() is False

        # Valid combo Ctrl+Shift+K
        good_ev = QKeyEvent(
            QKeyEvent.Type.KeyPress,
            Qt.Key.Key_K,
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
        )
        page.recorder.keyPressEvent(good_ev)
        assert page.save_btn.isEnabled() is True
        page.save_btn.click()

        assert win._hotkey == "Ctrl+Shift+K"
        assert load_saved_hotkey() == "Ctrl+Shift+K"
        assert win.hotkey_dashboard_card.hotkey_lbl.text() == "Ctrl + Shift + K"
        win.close()

        # Simulate restart: new MainWindow loads persisted hotkey
        win2 = MainWindow(hotkey_listener_factory=FakeKeyListener)
        assert win2._hotkey == "Ctrl+Shift+K"
        assert win2.hotkey_page.current_hotkey_lbl.text() == "Ctrl + Shift + K"

        # Reset to default
        win2.hotkey_page.reset_btn.click()
        assert win2._hotkey == DEFAULT_HOTKEY
        assert load_saved_hotkey() == DEFAULT_HOTKEY
        win2.close()
    finally:
        save_hotkey(original_hotkey)


def test_parse_hotkey_rejects_reserved_and_invalid_combos() -> None:
    with pytest.raises(ValueError):
        parse_hotkey("")
    with pytest.raises(ValueError):
        parse_hotkey("Ctrl+Alt")
    with pytest.raises(ValueError):
        parse_hotkey("Ctrl+Alt+Delete")
    mods, key = parse_hotkey("alt + ctrl + m")
    assert mods == frozenset({"Ctrl", "Alt"})
    assert key == "M"
