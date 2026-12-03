# Contributing to Virtual Mouse

Thank you for your interest in contributing to **Virtual Mouse**! This guide outlines how to set up your local environment, run tests, and submit changes.

## Getting Started

1. **Fork & Clone** the repository locally.
2. **Create a Python 3.12 virtual environment** and install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. **Run the test suite** to verify your environment:
   ```powershell
   pytest
   ```

## Project Structure Guidelines

- `virtual_mouse/` — Core computer vision, gesture state machine, mouse controller, and PySide6 GUI.
- `tests/` — Pytest unit and integration tests.
- `assets/` — Default configuration templates and application icons.
- `main.py` and `util.py` — Original legacy script entrypoint preserved for reference.

## Making Changes

1. Create a feature or bugfix branch from `main`:
   ```bash
   git checkout -b feat/your-feature-name
   ```
2. Keep changes focused and modular. Avoid duplicating logic across modules.
3. Add or update unit tests in `tests/` for any new behavior or bug fixes.
4. Ensure all tests pass before committing:
   ```powershell
   pytest -v
   ```
5. Verify the GUI launches cleanly:
   ```powershell
   python run_gui.py
   ```

## Code Style

- Follow PEP 8 conventions and use type annotations on new functions and classes.
- Write concise docstrings for public classes and functions.
- Do not commit secrets, local virtual environments, caches, or build artifacts (`build/`, `dist/`).

## Pull Requests

- Provide a clear summary of what changed and why.
- Include test results (`pytest`) and note any platform-specific behavior (e.g., Windows webcam or hotkey behavior).
