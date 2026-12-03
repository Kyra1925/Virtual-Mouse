@echo off
setlocal
cd /d "%~dp0"

set "PYTHON_EXE=python"
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else if exist "..\.venv\Scripts\python.exe" (
    set "PYTHON_EXE=..\.venv\Scripts\python.exe"
) else if exist "..\..\.venv\Scripts\python.exe" (
    set "PYTHON_EXE=..\..\.venv\Scripts\python.exe"
)

echo Cleaning previous build artifacts...
if exist "build\VirtualMouse" rmdir /s /q "build\VirtualMouse"
if exist "dist\VirtualMouse.exe" del /f /q "dist\VirtualMouse.exe"

echo Building standalone VirtualMouse.exe...
"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean VirtualMouse.spec
if errorlevel 1 (
    echo Build failed with errorlevel %errorlevel%.
    exit /b %errorlevel%
)

echo.
echo Build succeeded: "%~dp0dist\VirtualMouse.exe"
endlocal
