"""Main PySide6 desktop window, dashboard, sidebar navigation, and system tray controller."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QSize, Qt, QThread, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from virtual_mouse.actions import ActionRegistry, GestureMappingConfig
from virtual_mouse.config import EngineConfig
from virtual_mouse.engine import VirtualMouseEngine
from virtual_mouse.gui.hotkey import (
    GlobalHotkeyManager,
    format_hotkey_display,
    load_saved_hotkey,
    save_hotkey,
)
from virtual_mouse.gui.icons import render_line_icon
from virtual_mouse.gui.motion import (
    AnimatedStackedWidget,
    LoadingSpinner,
    SidebarIndicator,
    ToastNotification,
    ToggleSwitch,
    set_reduced_motion_override,
)
from virtual_mouse.gui.theme import (
    ThemeTokens,
    build_stylesheet,
    create_app_icon,
    get_theme_tokens,
    load_saved_theme,
    load_ui_pref,
    save_theme,
    save_ui_pref,
)
from virtual_mouse.gui.widgets import (
    ControlsWidget,
    DebugPanelWidget,
    HotkeyControlWidget,
    HotkeyDashboardCard,
    MappingEditorWidget,
    SettingsWidget,
    StatusCard,
    StatusPill,
    VideoPreviewWidget,
)
from virtual_mouse.gui.worker import FrameTelemetry, TrackingWorker, WorkerState


class MainWindow(QMainWindow):
    """Minimal Fluent/Linear-inspired desktop UI for Virtual Mouse."""

    NAV_ITEMS: list[tuple[str, str]] = [
        ("Dashboard", "dashboard"),
        ("Hotkey Control", "hotkey"),
        ("Controls", "controls"),
        ("Mappings", "mappings"),
        ("Settings", "settings"),
    ]

    def __init__(
        self,
        config: EngineConfig | None = None,
        mappings: GestureMappingConfig | None = None,
        engine_factory: Callable[
            [EngineConfig, GestureMappingConfig], VirtualMouseEngine
        ]
        | None = None,
        config_path: Path | None = None,
        mappings_path: Path | None = None,
        hotkey_listener_factory: Callable[..., object] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config or EngineConfig()
        self._config_path = config_path
        self._mappings_path = mappings_path
        if mappings is not None:
            self.mappings = mappings
        elif self.config.mappings_file and Path(self.config.mappings_file).is_file():
            self.mappings = GestureMappingConfig.from_json(self.config.mappings_file)
        else:
            self.mappings = GestureMappingConfig()

        self._engine_factory = engine_factory
        self._action_registry = ActionRegistry()
        self._worker_thread: QThread | None = None
        self._worker: TrackingWorker | None = None
        self._worker_state: WorkerState = WorkerState.STOPPED
        self._force_quit: bool = False
        self._theme_name: str = load_saved_theme()
        self._tokens: ThemeTokens = get_theme_tokens(self._theme_name)
        self._active_nav_index: int = 0
        self._hotkey: str = load_saved_hotkey()
        self.hotkey_manager = GlobalHotkeyManager(
            hotkey=self._hotkey,
            listener_factory=hotkey_listener_factory,
            parent=self,
        )

        self.setWindowTitle("Virtual Mouse")
        self.setMinimumSize(1080, 700)
        self.resize(1220, 760)
        self.setWindowIcon(create_app_icon())

        self._build_ui()
        self._build_tray()
        self._apply_theme(self._theme_name, persist=False)
        self._sync_controls(WorkerState.STOPPED)

        self.hotkey_manager.hotkey_triggered.connect(self.toggle_tracking_via_hotkey)
        self.hotkey_manager.listener_error.connect(self._on_hotkey_listener_error)
        self.hotkey_manager.start()

        QTimer.singleShot(0, lambda: self.nav_indicator.move_to_widget(self.nav_buttons[0], animate=False))

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- Slim Sidebar ---
        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(220)
        sb_layout = QVBoxLayout(self.sidebar)
        sb_layout.setContentsMargins(12, 18, 12, 14)
        sb_layout.setSpacing(4)

        # Brand Header
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 0, 6, 8)
        brand_row.setSpacing(10)
        logo_lbl = QLabel()
        logo_lbl.setPixmap(create_app_icon(32).pixmap(32, 32))
        logo_lbl.setFixedSize(32, 32)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        title = QLabel("Virtual Mouse")
        title.setObjectName("AppTitle")
        subtitle = QLabel("Hand Gesture Control")
        subtitle.setObjectName("VersionMeta")
        brand_text.addWidget(title)
        brand_text.addWidget(subtitle)
        brand_row.addWidget(logo_lbl)
        brand_row.addLayout(brand_text)
        brand_row.addStretch()
        sb_layout.addLayout(brand_row)
        sb_layout.addSpacing(10)

        # Navigation Buttons
        self.nav_buttons: list[QPushButton] = []
        for idx, (label, _icon_name) in enumerate(self.NAV_ITEMS):
            btn = QPushButton(f"  {label}")
            btn.setObjectName("NavButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIconSize(QSize(17, 17))
            btn.setProperty("active", idx == 0)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            sb_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        self.nav_indicator = SidebarIndicator(self.sidebar)
        self.nav_indicator.raise_()

        sb_layout.addStretch()

        # Divider
        divider = QFrame()
        divider.setObjectName("Divider")
        sb_layout.addWidget(divider)
        sb_layout.addSpacing(6)

        # Theme quick toggle
        self.theme_toggle_btn = QPushButton("  Light Mode" if self._theme_name == "dark" else "  Dark Mode")
        self.theme_toggle_btn.setObjectName("GhostButton")
        self.theme_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_toggle_btn.setIconSize(QSize(16, 16))
        self.theme_toggle_btn.setStyleSheet("text-align: left; padding: 7px 10px;")
        self.theme_toggle_btn.clicked.connect(self._toggle_theme)
        sb_layout.addWidget(self.theme_toggle_btn)

        # Tray controls
        self.close_to_tray_cb = ToggleSwitch("Close to tray")
        close_tray_pref = str(load_ui_pref("close_to_tray", "false")).lower() == "true"
        self.close_to_tray_cb.setChecked(close_tray_pref)
        self.close_to_tray_cb.toggled.connect(lambda v: save_ui_pref("close_to_tray", v))

        self.hide_to_tray_btn = QPushButton("  Hide to Tray")
        self.hide_to_tray_btn.setObjectName("GhostButton")
        self.hide_to_tray_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hide_to_tray_btn.setIconSize(QSize(16, 16))
        self.hide_to_tray_btn.setStyleSheet("text-align: left; padding: 7px 10px;")
        self.hide_to_tray_btn.clicked.connect(self._hide_to_tray)

        sb_layout.addWidget(self.close_to_tray_cb)
        sb_layout.addWidget(self.hide_to_tray_btn)
        sb_layout.addSpacing(6)

        version_lbl = QLabel("v3.0 · Fluent Edition")
        version_lbl.setObjectName("VersionMeta")
        version_lbl.setContentsMargins(8, 0, 8, 0)
        sb_layout.addWidget(version_lbl)

        root.addWidget(self.sidebar)

        # --- Main Content Area ---
        self.pages = AnimatedStackedWidget()
        page_wrapper = QWidget()
        pw_layout = QVBoxLayout(page_wrapper)
        pw_layout.setContentsMargins(24, 20, 24, 16)
        pw_layout.addWidget(self.pages)
        root.addWidget(page_wrapper, 1)

        self.dashboard_page = self._build_dashboard_page()
        self.hotkey_page = HotkeyControlWidget(self._hotkey)
        self.controls_page = ControlsWidget(self.config)
        self.mapping_page = MappingEditorWidget(self.mappings, self._action_registry)
        self.settings_page = SettingsWidget(self.config, current_theme=self._theme_name)

        self.hotkey_page.hotkey_changed.connect(self._on_hotkey_changed)
        self.controls_page.controls_applied.connect(self._on_settings_applied)
        self.mapping_page.mappings_applied.connect(self._on_mappings_applied)
        self.settings_page.settings_applied.connect(self._on_settings_applied)
        self.settings_page.theme_changed.connect(lambda name: self._apply_theme(name, persist=True))
        self.settings_page.reduced_motion_changed.connect(self._on_reduced_motion_changed)

        self.pages.addWidget(self.dashboard_page)
        self.pages.addWidget(self.hotkey_page)
        self.pages.addWidget(self.controls_page)
        self.pages.addWidget(self.mapping_page)
        self.pages.addWidget(self.settings_page)

        # --- Status Bar & Toast ---
        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        status_bar.showMessage("Ready")

        self.toast = ToastNotification(self)

    def _build_dashboard_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # --- Top Section: Title + Action Controls ---
        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)
        header_col = QVBoxLayout()
        header_col.setSpacing(2)
        title = QLabel("Control Center")
        title.setObjectName("PageTitle")
        sub = QLabel("Live webcam preview, hand landmark tracking, and gesture telemetry.")
        sub.setObjectName("PageSubtitle")
        header_col.addWidget(title)
        header_col.addWidget(sub)
        top_bar.addLayout(header_col)
        top_bar.addStretch()

        self.loading_spinner = LoadingSpinner(18, self._tokens.accent, self)
        top_bar.addWidget(self.loading_spinner)

        self.start_btn = QPushButton(" Start")
        self.start_btn.setObjectName("StartButton")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pause_btn = QPushButton(" Pause")
        self.pause_btn.setObjectName("PauseButton")
        self.pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.resume_btn = QPushButton(" Resume")
        self.resume_btn.setObjectName("StartButton")
        self.resume_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn = QPushButton(" Stop")
        self.stop_btn.setObjectName("StopButton")
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.start_btn.clicked.connect(self.start_tracking)
        self.pause_btn.clicked.connect(self.pause_tracking)
        self.resume_btn.clicked.connect(self.resume_tracking)
        self.stop_btn.clicked.connect(self.stop_tracking)

        for btn in (self.start_btn, self.pause_btn, self.resume_btn, self.stop_btn):
            btn.setIconSize(QSize(14, 14))
            top_bar.addWidget(btn)

        layout.addLayout(top_bar)

        # --- Status Pills Strip + Quick Switches ---
        status_strip = QHBoxLayout()
        status_strip.setSpacing(10)
        self.app_pill = StatusPill("Application", "Stopped")
        self.cam_pill = StatusPill("Camera", "Disconnected")
        self.mouse_pill = StatusPill("Mouse Control", "Idle")
        status_strip.addWidget(self.app_pill)
        status_strip.addWidget(self.cam_pill)
        status_strip.addWidget(self.mouse_pill)
        status_strip.addStretch()

        self.landmarks_cb = ToggleSwitch("Landmark Overlay")
        self.landmarks_cb.setChecked(self.config.gesture.show_landmarks)
        self.debug_mode_cb = ToggleSwitch("Debug Mode")
        self.debug_mode_cb.setChecked(self.config.gesture.debug_mode)
        self.landmarks_cb.toggled.connect(self._on_quick_toggles_changed)
        self.debug_mode_cb.toggled.connect(self._on_quick_toggles_changed)

        status_strip.addWidget(self.landmarks_cb)
        status_strip.addSpacing(8)
        status_strip.addWidget(self.debug_mode_cb)
        layout.addLayout(status_strip)

        # --- Main Section: Video Preview + Telemetry Cards ---
        body = QHBoxLayout()
        body.setSpacing(16)

        video_col = QVBoxLayout()
        video_col.setSpacing(10)
        video_frame = QFrame()
        video_frame.setObjectName("VideoFrame")
        vf_layout = QVBoxLayout(video_frame)
        vf_layout.setContentsMargins(6, 6, 6, 6)
        self.video_preview = VideoPreviewWidget()
        vf_layout.addWidget(self.video_preview)
        video_col.addWidget(video_frame, 1)

        self.debug_panel = DebugPanelWidget()
        self.debug_panel.setVisible(self.config.gesture.debug_mode)
        video_col.addWidget(self.debug_panel)
        body.addLayout(video_col, 3)

        # Telemetry Grid / Column
        telemetry_col = QVBoxLayout()
        telemetry_col.setSpacing(10)

        self.hotkey_dashboard_card = HotkeyDashboardCard(self._hotkey)
        telemetry_col.addWidget(self.hotkey_dashboard_card)

        self.status_card = StatusCard("Tracking State", WorkerState.STOPPED.value)
        self.hand_card = StatusCard("Hand Detection", "Not Detected")
        self.gesture_card = StatusCard("Detected Gesture", "none")
        self.thumb_lock_card = StatusCard("Thumb-Lock", "Open — Cursor Active")
        self.fps_card = StatusCard("Tracking FPS", "0.0", "Frames per second")
        self.mode_card = StatusCard("Cursor & Scroll", "Idle")

        telemetry_grid = QGridLayout()
        telemetry_grid.setSpacing(10)
        telemetry_grid.addWidget(self.status_card, 0, 0)
        telemetry_grid.addWidget(self.fps_card, 0, 1)
        telemetry_grid.addWidget(self.hand_card, 1, 0, 1, 2)
        telemetry_grid.addWidget(self.gesture_card, 2, 0, 1, 2)
        telemetry_grid.addWidget(self.thumb_lock_card, 3, 0, 1, 2)
        telemetry_grid.addWidget(self.mode_card, 4, 0, 1, 2)

        telemetry_col.addLayout(telemetry_grid)
        telemetry_col.addStretch()

        body.addLayout(telemetry_col, 1)
        layout.addLayout(body, 1)
        return page

    def _build_tray(self) -> None:
        self.tray_icon: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.hide_to_tray_btn.setEnabled(False)
            self.close_to_tray_cb.setEnabled(False)
            return

        tray = QSystemTrayIcon(create_app_icon(), self)
        tray.setToolTip("Virtual Mouse")

        menu = QMenu(self)
        self.tray_show_action = QAction("Show Window", self)
        self.tray_start_action = QAction("Start Tracking", self)
        self.tray_pause_action = QAction("Pause Tracking", self)
        self.tray_resume_action = QAction("Resume Tracking", self)
        self.tray_stop_action = QAction("Stop Tracking", self)
        self.tray_quit_action = QAction("Quit", self)

        self.tray_show_action.triggered.connect(self.restore_from_tray)
        self.tray_start_action.triggered.connect(self.start_tracking)
        self.tray_pause_action.triggered.connect(self.pause_tracking)
        self.tray_resume_action.triggered.connect(self.resume_tracking)
        self.tray_stop_action.triggered.connect(self.stop_tracking)
        self.tray_quit_action.triggered.connect(self.quit_application)

        menu.addAction(self.tray_show_action)
        menu.addSeparator()
        menu.addAction(self.tray_start_action)
        menu.addAction(self.tray_pause_action)
        menu.addAction(self.tray_resume_action)
        menu.addAction(self.tray_stop_action)
        menu.addSeparator()
        menu.addAction(self.tray_quit_action)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self.tray_icon = tray

    # ------------------------------------------------------------------
    # Theme & Motion
    # ------------------------------------------------------------------
    def _toggle_theme(self) -> None:
        next_theme = "light" if self._theme_name == "dark" else "dark"
        self._apply_theme(next_theme, persist=True)
        self.toast.show_message(f"Switched to {next_theme.title()} theme", self._tokens.accent)

    def _apply_theme(self, theme_name: str, persist: bool = True) -> None:
        self._theme_name = theme_name if theme_name in ("dark", "light") else "dark"
        self._tokens = get_theme_tokens(self._theme_name)
        if persist:
            save_theme(self._theme_name)

        self.setStyleSheet(build_stylesheet(self._theme_name))
        self.nav_indicator.set_color(self._tokens.accent)
        self.loading_spinner.set_color(self._tokens.accent)

        # Update sidebar icons
        for idx, (_label, icon_name) in enumerate(self.NAV_ITEMS):
            is_active = idx == self._active_nav_index
            icon_color = self._tokens.accent_text if is_active else self._tokens.text_secondary
            self.nav_buttons[idx].setIcon(render_line_icon(icon_name, icon_color, 17))

        # Update theme toggle button & tray button icons
        if self._theme_name == "dark":
            self.theme_toggle_btn.setText("  Light Mode")
            self.theme_toggle_btn.setIcon(render_line_icon("sun", self._tokens.text_secondary, 16))
        else:
            self.theme_toggle_btn.setText("  Dark Mode")
            self.theme_toggle_btn.setIcon(render_line_icon("moon", self._tokens.text_secondary, 16))
        self.hide_to_tray_btn.setIcon(render_line_icon("tray", self._tokens.text_secondary, 16))

        # Dashboard control icons
        self.start_btn.setIcon(render_line_icon("play", "#FFFFFF", 14))
        self.resume_btn.setIcon(render_line_icon("play", "#FFFFFF", 14))
        self.pause_btn.setIcon(render_line_icon("pause", self._tokens.warning, 14))
        self.stop_btn.setIcon(render_line_icon("stop", self._tokens.danger, 14))

        # Switches
        for sw in (self.close_to_tray_cb, self.landmarks_cb, self.debug_mode_cb):
            sw.set_theme_colors(self._tokens.accent, self._tokens.border_strong)

        self.hotkey_dashboard_card.apply_theme(self._tokens)
        self.hotkey_dashboard_card.set_running_status(
            self._worker_state == WorkerState.RUNNING,
            self._worker_state == WorkerState.PAUSED,
        )
        self.hotkey_page.apply_theme(self._tokens)
        self.controls_page.apply_theme(self._tokens)
        self.settings_page.apply_theme(self._tokens)

        # Keep settings combo synced
        idx = self.settings_page.theme_combo.findData(self._theme_name)
        if idx >= 0 and self.settings_page.theme_combo.currentIndex() != idx:
            self.settings_page.theme_combo.blockSignals(True)
            self.settings_page.theme_combo.setCurrentIndex(idx)
            self.settings_page.theme_combo.blockSignals(False)

    def _on_reduced_motion_changed(self, mode: str) -> None:
        save_ui_pref("reduced_motion", mode)
        if mode == "true":
            set_reduced_motion_override(True)
        elif mode == "false":
            set_reduced_motion_override(False)
        else:
            set_reduced_motion_override(None)
        self.toast.show_message("Motion preference updated", self._tokens.accent)

    # ------------------------------------------------------------------
    # Navigation & Tray
    # ------------------------------------------------------------------
    def _switch_page(self, index: int) -> None:
        self._active_nav_index = index
        self.pages.switch_to(index)
        for i, btn in enumerate(self.nav_buttons):
            active = i == index
            btn.setProperty("active", active)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            _label, icon_name = self.NAV_ITEMS[i]
            icon_color = self._tokens.accent_text if active else self._tokens.text_secondary
            btn.setIcon(render_line_icon(icon_name, icon_color, 17))
        self.nav_indicator.move_to_widget(self.nav_buttons[index], animate=True)

    def resizeEvent(self, event: QResizeEvent) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast._reposition()
        if hasattr(self, "nav_indicator") and self.nav_buttons:
            self.nav_indicator.move_to_widget(self.nav_buttons[self._active_nav_index], animate=False)

    def _hide_to_tray(self) -> None:
        if self.tray_icon is not None:
            self.hide()
            self.tray_icon.showMessage(
                "Virtual Mouse",
                "Running in system tray. Double-click the tray icon to restore.",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )

    def restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            if self.isVisible():
                self.hide()
            else:
                self.restore_from_tray()

    # ------------------------------------------------------------------
    # Worker Lifecycle (Start / Pause / Resume / Stop)
    # ------------------------------------------------------------------
    def start_tracking(self) -> None:
        if self._worker_thread is not None and self._worker_thread.isRunning():
            return

        thread = QThread(self)
        worker = TrackingWorker(
            config=self.config,
            mappings=self.mappings,
            engine_factory=self._engine_factory,
        )
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.frame_ready.connect(self.video_preview.update_frame)
        worker.telemetry_updated.connect(self._on_telemetry)
        worker.state_changed.connect(self._on_state_changed)
        worker.error_occurred.connect(self._on_worker_error)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_thread_finished)

        self._worker_thread = thread
        self._worker = worker
        self.loading_spinner.start()
        self.app_pill.set_status("Starting…", self._tokens.accent, pulsing=True)
        thread.start()
        self.statusBar().showMessage("Starting webcam and hand tracker...")

    def pause_tracking(self) -> None:
        if self._worker is not None and self._worker_state == WorkerState.RUNNING:
            self._worker.pause()
            self.statusBar().showMessage("Tracking paused (mouse control suspended)")

    def resume_tracking(self) -> None:
        if self._worker is not None and self._worker_state == WorkerState.PAUSED:
            self._worker.resume()
            self.statusBar().showMessage("Tracking resumed")

    def stop_tracking(self) -> None:
        self.loading_spinner.stop()
        if self._worker is not None:
            self._worker.request_stop()
        if self._worker_thread is not None and self._worker_thread.isRunning():
            self._worker_thread.quit()
            self._worker_thread.wait(3000)
        self._sync_controls(WorkerState.STOPPED)
        self.video_preview.show_placeholder(
            "Camera Stopped\nClick Start to begin hand tracking"
        )
        self.statusBar().showMessage("Tracking stopped")

    def _on_thread_finished(self) -> None:
        self._worker = None
        self._worker_thread = None
        self.loading_spinner.stop()

    def _on_state_changed(self, state: WorkerState) -> None:
        self._worker_state = state
        self._sync_controls(state)
        self.loading_spinner.stop()

        color_map = {
            WorkerState.STOPPED: self._tokens.text_muted,
            WorkerState.RUNNING: self._tokens.success,
            WorkerState.PAUSED: self._tokens.warning,
            WorkerState.ERROR: self._tokens.danger,
        }
        color = color_map.get(state, self._tokens.text_muted)
        self.status_card.set_value(state.value, color, pulsing=(state == WorkerState.RUNNING))
        self.app_pill.set_status(state.value, color, pulsing=(state == WorkerState.RUNNING))
        self.hotkey_dashboard_card.set_running_status(
            state == WorkerState.RUNNING,
            state == WorkerState.PAUSED,
        )

        if state == WorkerState.RUNNING:
            self.cam_pill.set_status("Live", self._tokens.success, pulsing=True)
            self.mouse_pill.set_status("Active", self._tokens.success)
        elif state == WorkerState.PAUSED:
            self.cam_pill.set_status("Paused", self._tokens.warning)
            self.mouse_pill.set_status("Suspended", self._tokens.warning)
        elif state == WorkerState.ERROR:
            self.cam_pill.set_status("Error", self._tokens.danger)
            self.mouse_pill.set_status("Stopped", self._tokens.danger)
        else:
            self.cam_pill.set_status("Disconnected", self._tokens.text_muted)
            self.mouse_pill.set_status("Idle", self._tokens.text_muted)
            self.thumb_lock_card.set_value("Open — Cursor Active", self._tokens.text_muted)
            self.hand_card.set_value("Not Detected", self._tokens.text_muted)
            self.gesture_card.set_value("none")
            self.fps_card.set_value("0.0")
            self.mode_card.set_value("Idle")

    def _sync_controls(self, state: WorkerState) -> None:
        is_stopped = state in (WorkerState.STOPPED, WorkerState.ERROR)
        is_running = state == WorkerState.RUNNING
        is_paused = state == WorkerState.PAUSED

        self.start_btn.setEnabled(is_stopped)
        self.pause_btn.setEnabled(is_running)
        self.resume_btn.setEnabled(is_paused)
        self.stop_btn.setEnabled(not is_stopped)

        if self.tray_icon is not None:
            self.tray_start_action.setEnabled(is_stopped)
            self.tray_pause_action.setEnabled(is_running)
            self.tray_resume_action.setEnabled(is_paused)
            self.tray_stop_action.setEnabled(not is_stopped)

    def _on_telemetry(self, telemetry: FrameTelemetry) -> None:
        if telemetry.hand_detected:
            self.hand_card.set_value("Hand Detected", self._tokens.success, pulsing=True)
        else:
            self.hand_card.set_value("Not Detected", self._tokens.text_muted)

        gesture_text = telemetry.gesture.replace("_", " ").title() if telemetry.gesture != "none" else "none"
        if telemetry.action_label and telemetry.action_label != telemetry.gesture:
            gesture_text = f"{gesture_text} ({telemetry.action_label})"
        self.gesture_card.set_value(gesture_text)
        self.fps_card.set_value(f"{telemetry.fps:.1f}")

        if telemetry.state == WorkerState.PAUSED:
            self.mode_card.set_value("Paused", self._tokens.warning)
            self.mouse_pill.set_status("Suspended", self._tokens.warning)
        elif telemetry.is_dragging:
            self.mode_card.set_value("Dragging", self._tokens.accent)
            self.mouse_pill.set_status("Dragging", self._tokens.accent)
        elif telemetry.is_scrolling:
            self.mode_card.set_value("Scrolling", self._tokens.accent_text)
            self.mouse_pill.set_status("Scrolling", self._tokens.accent_text)
        elif telemetry.hand_detected:
            self.mode_card.set_value("Cursor Active", self._tokens.success)
            self.mouse_pill.set_status("Active", self._tokens.success)
        else:
            self.mode_card.set_value("Waiting for Hand", self._tokens.text_muted)
            self.mouse_pill.set_status("Waiting", self._tokens.text_muted)

        if telemetry.debug_info is not None:
            self.debug_panel.update_debug(telemetry.debug_info)
            if telemetry.debug_info.thumb_locked:
                self.thumb_lock_card.set_value(
                    "Locked — Thumb Folded", self._tokens.warning
                )
                self.mouse_pill.set_status("Locked", self._tokens.warning)
            else:
                self.thumb_lock_card.set_value(
                    "Open — Cursor Active", self._tokens.success
                )

    def _on_worker_error(self, message: str) -> None:
        self.loading_spinner.stop()
        self.video_preview.show_placeholder(f"Tracking Error\n{message}")
        self.statusBar().showMessage(f"Error: {message}")
        QMessageBox.critical(self, "Tracking Error", message)

    # ------------------------------------------------------------------
    # Settings & Mappings Updates
    # ------------------------------------------------------------------
    def _persist_config(self) -> None:
        if self._config_path is None:
            return
        try:
            self.config.to_json(self._config_path)
        except OSError as exc:
            self.statusBar().showMessage(f"Failed to save settings: {exc}", 5000)

    def _persist_mappings(self) -> None:
        if self._mappings_path is None:
            return
        try:
            self.mappings.to_json(self._mappings_path)
        except OSError as exc:
            self.statusBar().showMessage(f"Failed to save mappings: {exc}", 5000)

    def _on_mappings_applied(self, new_mappings: GestureMappingConfig) -> None:
        self.mappings = new_mappings
        if self._worker is not None:
            self._worker.update_mappings(new_mappings)
        self._persist_mappings()
        self.statusBar().showMessage("Gesture mappings updated", 3000)
        self.toast.show_message("Gesture mappings saved", self._tokens.success)

    def toggle_tracking_via_hotkey(self) -> None:
        """Start Virtual Mouse if stopped, or stop it if running/paused."""
        if self._worker_state in (WorkerState.STOPPED, WorkerState.ERROR):
            self.start_tracking()
            self.toast.show_message(
                f"Virtual Mouse started ({format_hotkey_display(self._hotkey)})",
                self._tokens.success,
            )
        else:
            self.stop_tracking()
            self.toast.show_message(
                f"Virtual Mouse stopped ({format_hotkey_display(self._hotkey)})",
                self._tokens.text_muted,
            )

    def _on_hotkey_changed(self, combo: str) -> None:
        try:
            canonical = self.hotkey_manager.set_hotkey(combo)
        except ValueError as exc:
            self.hotkey_page.show_listener_error(str(exc))
            return
        self._hotkey = canonical
        save_hotkey(canonical)
        self.hotkey_dashboard_card.set_hotkey(canonical)
        self.statusBar().showMessage(f"Global hotkey updated to {format_hotkey_display(canonical)}", 3000)
        self.toast.show_message(
            f"Hotkey saved: {format_hotkey_display(canonical)}",
            self._tokens.accent,
        )

    def _on_hotkey_listener_error(self, message: str) -> None:
        self.hotkey_page.show_listener_error(message)
        self.statusBar().showMessage(message, 5000)

    def _on_quick_toggles_changed(self) -> None:
        self.config.gesture.debug_mode = self.debug_mode_cb.isChecked()
        self.config.gesture.show_landmarks = self.landmarks_cb.isChecked()
        self.debug_panel.setVisible(self.config.gesture.debug_mode)
        self.settings_page.load_from_config(self.config)
        self.controls_page.load_from_config(self.config)
        if self._worker is not None:
            self._worker.update_config(self.config)
        self._persist_config()

    def _on_settings_applied(self, new_config: EngineConfig) -> None:
        self.config = new_config
        self.debug_mode_cb.blockSignals(True)
        self.landmarks_cb.blockSignals(True)
        self.debug_mode_cb.setChecked(new_config.gesture.debug_mode)
        self.landmarks_cb.setChecked(new_config.gesture.show_landmarks)
        self.debug_mode_cb.blockSignals(False)
        self.landmarks_cb.blockSignals(False)
        self.debug_panel.setVisible(new_config.gesture.debug_mode)

        # Keep Controls and Settings pages synchronized
        sender = self.sender()
        if sender is not self.settings_page:
            self.settings_page.load_from_config(new_config)
        if sender is not self.controls_page:
            self.controls_page.load_from_config(new_config)

        self._persist_config()
        if self._worker is not None:
            self._worker.update_config(new_config)
            msg = "Settings applied (camera/model changes take effect on next Start)"
            self.statusBar().showMessage(msg, 4000)
            self.toast.show_message("Settings applied live", self._tokens.success)
        else:
            self.statusBar().showMessage("Settings applied", 3000)
            self.toast.show_message("Settings saved", self._tokens.success)

    # ------------------------------------------------------------------
    # Shutdown & Cleanup
    # ------------------------------------------------------------------
    def quit_application(self) -> None:
        self._force_quit = True
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if (
            not self._force_quit
            and self.tray_icon is not None
            and self.close_to_tray_cb.isChecked()
        ):
            event.ignore()
            self._hide_to_tray()
            return

        self.hotkey_manager.stop()
        self.stop_tracking()
        if self.tray_icon is not None:
            self.tray_icon.hide()
        event.accept()
