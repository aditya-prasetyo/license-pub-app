@echo off
setlocal
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    python -m venv venv
    if errorlevel 1 goto :error
)

set "PYTHON_EXE=venv\Scripts\python.exe"
"%PYTHON_EXE%" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :error

"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name AccountingSoftLicenseIssuer ^
    --hidden-import tkinter ^
    issuer_app.py
if errorlevel 1 goto :error

echo.
echo Build berhasil: dist\AccountingSoftLicenseIssuer.exe
pause
exit /b 0

:error
echo.
echo ERROR: Build aplikasi penerbit lisensi gagal.
pause
exit /b 1
