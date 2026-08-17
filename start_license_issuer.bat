@echo off
REM Menjalankan dashboard lokal secara interaktif; log tampil pada terminal ini.
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    python -m venv venv
    if errorlevel 1 goto :error
    venv\Scripts\python.exe -m pip install -r requirements.txt
    if errorlevel 1 goto :error
)

echo.
echo License Soft berjalan secara interaktif.
echo Browser akan membuka http://127.0.0.1:5100
echo Tekan Ctrl+C untuk menghentikan server.
echo.
venv\Scripts\python.exe issuer_server.py
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo Server berhenti dengan kode %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%

:error
echo ERROR: Python atau dependency Flask tidak dapat disiapkan.
pause
exit /b 1
