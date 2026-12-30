@echo off
cd /d "%~dp0"
if exist "app\dist\Goinfi_Video_Downloader\Goinfi_Video_Downloader.exe" (
    start "" "app\dist\Goinfi_Video_Downloader\Goinfi_Video_Downloader.exe"
) else if exist "app\dist\Goinfi_Video_Downloader.exe" (
    start "" "app\dist\Goinfi_Video_Downloader.exe"
) else (
    start "" python "app\main.py"
)
