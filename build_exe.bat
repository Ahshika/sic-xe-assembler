@echo off
REM Builds dist\SIC Assembler.exe (GUI) and dist\sicasm-cli.exe (command line).
REM Requires the project virtual environment: python -m venv .venv  then
REM .venv\Scripts\python -m pip install -r requirements-dev.txt
setlocal
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe
if not exist %PY% (
    echo Virtual environment not found. Create it first ^(see README^).
    exit /b 1
)
%PY% -m pytest -q || exit /b 1
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name "SIC Assembler" ^
    --icon assets\icon.ico --add-data "examples;examples" --add-data "assets;assets" sic_assembler_gui.py || exit /b 1
%PY% -m PyInstaller --noconfirm --onefile --console --name "sicasm-cli" ^
    --icon assets\icon.ico sic_assembler_cli.py || exit /b 1
echo.
echo Built: dist\SIC Assembler.exe and dist\sicasm-cli.exe
