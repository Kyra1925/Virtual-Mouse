# Virtual Mouse — Live Hand Gesture Control

A real-time computer vision Virtual Mouse application built with **MediaPipe**, **OpenCV**, **PyAutoGUI**, **pynput**, and **PySide6**. Control your desktop cursor, clicks, scrolling, drag-and-drop, and screenshots using webcam hand gestures—complete with a modern desktop GUI, system tray integration, customizable gesture-to-action mappings, and a global hotkey toggle.

---

## Implemented Features

- **Real-Time Hand Tracking**: Uses MediaPipe Hands (`mediapipe.solutions.hands`) with OpenCV webcam capture for low-latency 21-landmark hand tracking.
- **Smooth Cursor Control**: Maps hand coordinates to screen space with configurable frame margin, jitter deadzone, edge padding, and a **One-Euro filter** (`smoothing_min_cutoff`, `smoothing_beta`, `smoothing_d_cutoff`) for responsive, low-jitter movement.
- **Thumb-Lock Mode**: Handedness-agnostic thumb-to-palm ratio detection freezes cursor movement when your thumb is tucked in, preventing cursor drift during clicks.
- **Gesture State Machine**: Dual-threshold angle/pinch hysteresis, frame debouncing, and per-action cooldowns for reliable gesture recognition.
- **Drag & Drop**: Hold a thumb-index pinch to initiate drag (`drag_start`), move while pinched (`drag_move`), and release to drop (`drag_end`).
- **2D Scrolling**: Peace-sign gesture enables smooth EMA-filtered vertical (and optional horizontal) scrolling with configurable deadzone, speed, and sensitivity.
- **Desktop GUI (`PySide6`)**:
  - **Dashboard**: Live camera preview with optional landmark overlay, tracking status pill, start/pause/stop controls, and hotkey status card.
  - **Hotkey Control**: Configure, validate, and persist a global keyboard shortcut to toggle tracking.
  - **Controls**: Live tuning for cursor sensitivity, smoothing, deadzone, Thumb-Lock, scroll settings, and drag-and-drop.
  - **Mappings**: Customize gesture-to-action bindings (mouse actions or keyboard shortcuts).
  - **Settings**: Camera selection, resolution/FPS, tracking confidence, dark/light theme toggle, reduced-motion preference, and system tray behavior.
- **System Tray & Single-Instance Lock**: Minimizes to the system tray and prevents accidental duplicate GUI instances (`--allow-multiple` overrides).
- **CLI & Legacy Modes**: Includes both a refactored CLI runner (`run_mouse.py`) and the original standalone script (`main.py`).
- **Standalone Windows Executable**: Includes `VirtualMouse.spec` and `build_exe.bat` for PyInstaller one-file packaging.

---

## Technologies Used

| Category | Technology |
| :--- | :--- |
| **Language** | Python 3.12 |
| **Hand Tracking** | MediaPipe (`0.10.21`) |
| **Video Capture & Overlay** | OpenCV (`opencv-python`, `opencv-contrib-python`) |
| **Numerical Processing** | NumPy (`1.26.4`) |
| **OS Mouse & Screen Control** | PyAutoGUI (`0.9.54`), pynput (`1.8.2`) |
| **Desktop GUI** | PySide6 (`>=6.7.0`) |
| **Testing** | pytest (`>=8.0.0`) |
| **Packaging** | PyInstaller (`VirtualMouse.spec`) |

---

## Installation

### Prerequisites

- **Python 3.12** (recommended; `mediapipe==0.10.21` is pinned for Python 3.12 compatibility with `mediapipe.solutions.hands`)
- A working **webcam**
- **Windows 10/11** (primary target for GUI, global hotkeys, and PyInstaller `.exe` build)

### Setup Instructions

1. **Clone the repository** and enter the project directory:
   ```powershell
   git clone <your-repo-url>
   cd live_mouse_control_using_hand_gestures
   ```

2. **Create and activate a virtual environment**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```

---

## Usage Guide

### 1. Desktop GUI (Recommended)

Launch the PySide6 desktop application:
```powershell
python run_gui.py
```

Optional CLI flags for `run_gui.py`:
- `--autostart` — Start webcam tracking immediately on launch.
- `--config <path>` — Load a custom `EngineConfig` JSON file.
- `--mappings <path>` — Load a custom `GestureMappingConfig` JSON file.
- `--allow-multiple` — Allow multiple concurrent GUI instances.

On first launch, user configuration and mappings are automatically initialized in `%APPDATA%\VirtualMouse\` (`config.json` and `mappings.json` on Windows, or `~/.config/VirtualMouse/` on Linux/macOS) from `assets/default_config.json` and `assets/default_mappings.json`.

### 2. Refactored CLI Runner

Run the engine directly without the desktop GUI:
```powershell
python run_mouse.py
```

Optional CLI flags for `run_mouse.py`:
- `--headless` — Run without opening the OpenCV preview window.
- `--config <path>` — Path to a JSON `EngineConfig` file.
- `--mappings <path>` — Path to a JSON `GestureMappingConfig` file.

### 3. Original Standalone Script

The original prototype script is preserved untouched:
```powershell
python main.py
```

---

## Gesture Controls

| Gesture | Hand Pose | Default Action |
| :--- | :--- | :--- |
| **Move Cursor** | Open hand (all fingers extended) or 1-finger index point (index up, others folded) with thumb open | `move_cursor` |
| **Thumb-Lock** | Tuck thumb across palm (`thumb_palm_ratio <= 0.95`) | Freezes cursor movement to stabilize clicks |
| **Left Click** | Index folded, middle extended | `left_click` |
| **Right Click** | Index extended, middle folded (with Thumb-Lock active, or ring/pinky extended) | `right_click` |
| **Double Click** | Closed fist (index, middle, ring, pinky folded) | `double_click` |
| **Scroll** | Peace sign (index and middle extended, ring and pinky folded) | `scroll` (vertical & horizontal) |
| **Drag & Drop** | Pinch thumb & index tip and hold for `0.45s`, move to drag, release to drop | `drag_start` / `drag_move` / `drag_end` |
| **Screenshot** | Pinky out / Shaka (index, middle, ring folded; pinky extended) | `screenshot` (saved to `screenshots/`) |

---

## Hotkey Functionality

The desktop GUI includes a global keyboard hotkey listener powered by `pynput` (`virtual_mouse/gui/hotkey.py`):

- **Default Hotkey**: `Ctrl+Alt+M`
- **Function**: Toggles webcam tracking **Pause / Resume** (or starts tracking if stopped) globally, even when the Virtual Mouse window is minimized or in the system tray.
- **Customization**: Open the **Hotkey Control** tab in the GUI to record a new key combination. Reserved OS shortcuts (`Ctrl+Alt+Delete`, `Alt+Tab`, `Alt+F4`, `Win+L`) are blocked automatically. The chosen hotkey is persisted via `QSettings`.

---

## Project Architecture

```text
live_mouse_control_using_hand_gestures/
├── assets/
│   ├── default_config.json       # Default engine, camera, gesture, and mouse settings
│   ├── default_mappings.json     # Default gesture-to-action bindings
│   ├── virtual_mouse.ico         # Windows application icon
│   └── virtual_mouse.png         # Application icon PNG
├── virtual_mouse/
│   ├── __init__.py
│   ├── actions.py                # ActionRegistry & GestureMappingConfig
│   ├── camera.py                 # OpenCV webcam capture wrapper
│   ├── config.py                 # EngineConfig, CameraConfig, GestureConfig, MouseConfig
│   ├── engine.py                 # Main VirtualMouseEngine loop & CLI preview
│   ├── geometry.py               # Angles, distances, palm scale, One-Euro filter
│   ├── gesture_detector.py       # GestureDetector state machine & Thumb-Lock
│   ├── hand_tracker.py           # MediaPipe Hands landmark tracker
│   ├── mouse_controller.py       # Screen mapping, smoothing, PyAutoGUI execution
│   ├── paths.py                  # Resource & per-user config path resolution
│   ├── single_instance.py        # Single-instance lock for the GUI
│   └── gui/
│       ├── __init__.py
│       ├── hotkey.py             # Global hotkey parsing, persistence, pynput listener
│       ├── icons.py              # Vector line icons
│       ├── main_window.py        # MainWindow, navigation, tray icon, lifecycle
│       ├── motion.py             # Animations, toggle switches, toast notifications
│       ├── theme.py              # Dark/Light theme tokens & QSS stylesheet
│       ├── widgets.py            # Dashboard, Controls, Mappings, Hotkey, Settings views
│       └── worker.py             # QThread TrackingWorker & FrameTelemetry
├── tests/                        # Pytest unit & integration test suite
├── main.py                       # Original standalone script (preserved)
├── util.py                       # Original geometry helper module (preserved)
├── run_gui.py                    # Desktop GUI entrypoint
├── run_mouse.py                  # Refactored CLI entrypoint
├── build_exe.bat                 # Windows PyInstaller build script
├── VirtualMouse.spec             # PyInstaller one-file spec
├── gesture_profile.json          # Default gesture motion profile metrics
├── pytest.ini                    # Pytest configuration
└── requirements.txt              # Python dependencies
```

---

## Executable Build Instructions (Windows)

To build a standalone one-file `VirtualMouse.exe`:

1. Install PyInstaller in your active virtual environment:
   ```powershell
   pip install pyinstaller
   ```
2. Run the build script:
   ```powershell
   .\build_exe.bat
   ```
   Or invoke PyInstaller directly:
   ```powershell
   python -m PyInstaller --noconfirm --clean VirtualMouse.spec
   ```
3. The compiled executable will be generated at `dist\VirtualMouse.exe`.

---

## Troubleshooting

- **Webcam not opening / black preview**:
  - Close other apps using the camera (Zoom, Teams, Discord, OBS).
  - Change `camera.device_index` in **Settings** (e.g., `0`, `1`, `2`).
- **MediaPipe import error on Python 3.13+**:
  - Use **Python 3.12** with `mediapipe==0.10.21` as pinned in `requirements.txt`.
- **Cursor jitter or unintended clicks**:
  - Increase `jitter_deadzone_px` or adjust `smoothing_min_cutoff` in the **Controls** tab.
  - Enable **Thumb-Lock** so tucking your thumb freezes the cursor while clicking.
- **Global hotkey not responding**:
  - Ensure another application has not claimed the same shortcut, or rebind it in **Hotkey Control**.
  - On Windows, if controlling elevated (Administrator) windows, run Virtual Mouse with matching privileges.
- **"Virtual Mouse is already running" dialog**:
  - Check the Windows system tray to restore the existing window, or pass `--allow-multiple` to `run_gui.py`.

---

## Screenshots

> Screenshots are not included in the repository by default. Add your own captures under `docs/` or `assets/` and link them below.

- *Dashboard & Live Hand Tracking Preview* — `[Placeholder: Dashboard Screenshot]`
- *Gesture Controls & Tuning* — `[Placeholder: Controls Screenshot]`
- *Hotkey Control & Mappings* — `[Placeholder: Mappings Screenshot]`
