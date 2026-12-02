@echo off
REM Construit dist\DNET_Diag.exe (PyInstaller --onefile --windowed).
REM Prerequis: Python 3.11+ (avec tkinter, inclus dans l'installateur python.org) dans le PATH.
REM Utiliser un venv neuf: l'exe reste petit parce qu'il n'embarque que les dependances de app\requirements.txt.
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python introuvable dans le PATH.
  exit /b 1
)

if not exist .venv\Scripts\python.exe (
  python -m venv .venv || exit /b 1
)
call .venv\Scripts\activate.bat || exit /b 1
python -m pip install --upgrade pip >nul
pip install -r requirements-dev.txt || exit /b 1

if not "%SKIP_TESTS%"=="1" (
  echo === Tests ===
  python -m pytest -q || (echo Tests en echec. Corriger ou lancer avec SKIP_TESTS=1 & exit /b 1)
)

echo === PyInstaller ===
pyinstaller --noconfirm --clean --onefile --windowed ^
  --name DNET_Diag ^
  --paths app ^
  --add-data "app\codes_fr.json;." ^
  --collect-data customtkinter ^
  --exclude-module pytest --exclude-module matplotlib --exclude-module numpy --exclude-module pandas ^
  app\run_dnet_diag.py || exit /b 1

echo.
for %%F in (dist\DNET_Diag.exe) do echo Termine: %%~fF  (%%~zF octets)
echo Les reglages des clients sont memorises automatiquement par l'application (aucun fichier a copier).
endlocal
