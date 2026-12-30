@echo off
setlocal enabledelayedexpansion

echo ========================================================
echo   [0/4] Cleaning Previous Build & Permissions...
echo ========================================================
powershell -NoProfile -Command "if (Test-Path 'D:\Goinfi All Files\Main Files\goinfi-video-downloader\app\dist\Goinfi_Video_Downloader') { Get-ChildItem -Path 'D:\Goinfi All Files\Main Files\goinfi-video-downloader\app\dist\Goinfi_Video_Downloader' -Recurse -Force | ForEach-Object { $_.Attributes = 'Normal' }; Remove-Item -Path 'D:\Goinfi All Files\Main Files\goinfi-video-downloader\app\dist\Goinfi_Video_Downloader' -Recurse -Force -ErrorAction SilentlyContinue }"

echo ========================================================
echo   [1/4] Rebuilding Desktop Application with MP4 Fix...
echo ========================================================
cd /d "D:\Goinfi All Files\Main Files\goinfi-video-downloader\app"
python -m PyInstaller --noconfirm --onedir --windowed --icon="assets\app.ico" --name="Goinfi_Video_Downloader" --collect-all customtkinter --exclude-module numpy --exclude-module scipy --exclude-module pandas --exclude-module matplotlib --add-data "assets\app.ico;assets" main.py
if %errorlevel% neq 0 (
    echo [ERROR] App build failed!
    exit /b 1
)

echo.
echo ========================================================
echo   [2/4] Deploying FFmpeg Binaries to App Dist...
echo ========================================================
copy /y "C:\Users\SOCIAL MEDIA\AppData\Local\GoinfiDownloader\bin\ffmpeg.exe" "dist\Goinfi_Video_Downloader\"
copy /y "C:\Users\SOCIAL MEDIA\AppData\Local\GoinfiDownloader\bin\ffprobe.exe" "dist\Goinfi_Video_Downloader\"
copy /y "C:\Users\SOCIAL MEDIA\AppData\Local\GoinfiDownloader\bin\*.dll" "dist\Goinfi_Video_Downloader\"

echo.
echo ========================================================
echo   [3/4] Packaging New Payload ZIP for Installer...
echo ========================================================
cd /d "D:\Goinfi All Files\Main Files\goinfi-video-downloader"
powershell -NoProfile -Command "Compress-Archive -Path 'app\dist\Goinfi_Video_Downloader' -DestinationPath 'installer\payload.zip' -Force"
if %errorlevel% neq 0 (
    echo [ERROR] Zip creation failed!
    exit /b 1
)

echo.
echo ========================================================
echo   [4/4] Building Setup Installer .exe...
echo ========================================================
cd /d "D:\Goinfi All Files\Main Files\goinfi-video-downloader\installer"
python -m PyInstaller --noconfirm --onefile --windowed --icon="..\app\assets\app.ico" --name="Goinfi_Video_Downloader_Setup" --add-data "payload.zip;." installer.py
if %errorlevel% neq 0 (
    echo [ERROR] Installer build failed!
    exit /b 1
)

copy /y "dist\Goinfi_Video_Downloader_Setup.exe" "..\website\Goinfi_Video_Downloader_Setup.exe"

echo.
echo ========================================================
echo   [COMPLETE] Goinfi Video Downloader Setup updated!
echo   Target: website\Goinfi_Video_Downloader_Setup.exe
echo ========================================================
