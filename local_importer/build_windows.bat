@echo off
setlocal
cd /d %~dp0
py -m pip install --upgrade pyinstaller
py -m PyInstaller --noconfirm --clean --onefile --windowed --name KonoAssetBulkImporter main.py
if errorlevel 1 pause
mkdir portable 2>nul
copy dist\KonoAssetBulkImporter.exe portable\KonoAssetBulkImporter.exe
copy README_LOCAL_IMPORTER.md portable\README_LOCAL_IMPORTER.md
endlocal
