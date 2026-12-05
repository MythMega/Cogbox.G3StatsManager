@echo off
REM Construit l'executable dans dist\GOW3_Stats_Editor\ avec PyInstaller.
setlocal

cd /d "%~dp0"
if errorlevel 1 (
    echo Impossible d'ouvrir le dossier du projet.
    exit /b 1
)

if not exist "src\gow3_stats_gui.py" (
    echo Fichier introuvable : src\gow3_stats_gui.py
    exit /b 1
)

where python >nul 2>nul
if errorlevel 1 (
    echo Python est introuvable dans PATH.
    exit /b 1
)

python -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
    echo PyInstaller manque : lance "python -m pip install pyinstaller".
    exit /b 1
)

echo Construction de dist\GOW3_Stats_Editor\GOW3_Stats_Editor.exe ...
python -m PyInstaller --noconfirm --clean --onedir --windowed --noupx --name "GOW3_Stats_Editor" --paths src --distpath dist --workpath "%TEMP%\gow3_build" --specpath "%TEMP%\gow3_build" src\gow3_stats_gui.py
if errorlevel 1 (
    echo Echec de la construction.
    pause
    exit /b 1
)

echo.
echo Construit : dist\GOW3_Stats_Editor\GOW3_Stats_Editor.exe
pause
endlocal