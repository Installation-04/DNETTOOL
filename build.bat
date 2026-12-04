@echo off
REM Construit l'application Windows: dist\DNET_Tool\ (PyInstaller), dist\DNET_Tool_Setup_vX.exe (installateur
REM Inno Setup) et dist\DNET_Tool_Portable_vX.zip. Prerequis: Python 3.11+ (avec tkinter) dans le PATH.
REM Inno Setup 6 est installe automatiquement par choco si disponible; sinon l'installateur est saute.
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

powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_windows.ps1 || exit /b 1
echo.
echo Termine. Voir le dossier dist\
endlocal
