@echo off
cd /d "%~dp0"
echo ========================================================
echo   Building Goinfi Video Downloader Setup Installer .exe
echo ========================================================
echo.
python -m PyInstaller --noconfirm --onefile --windowed --icon="..\app\assets\app.ico" --name="Goinfi_Video_Downloader_Setup" --add-data "payload.zip;." installer.py
if %errorlevel% neq 0 (
    echo [ERROR] Build failed!
    exit /b %errorlevel%
)
echo.
echo ========================================================
echo  [SUCCESS] Setup installer created!
echo   Location: dist\Goinfi_Video_Downloader_Setup.exe
echo ========================================================
