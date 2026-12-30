@echo off
title Building Goinfi Video Downloader Executable
echo ========================================================
echo     Goinfi Video Downloader - Standalone Builder
echo ========================================================
echo.

echo Packaging Windows Desktop Application...
python -m PyInstaller --noconfirm --onedir --windowed --icon="assets\app.ico" --name="Goinfi_Video_Downloader" --collect-all customtkinter --add-data "assets\app.ico;assets" main.py

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Build failed!
    pause
    exit /b %errorlevel%
)

echo.
echo ========================================================
echo  [SUCCESS] Goinfi Video Downloader created successfully!
echo   Location: dist\Goinfi_Video_Downloader\Goinfi_Video_Downloader.exe
echo ========================================================
pause
