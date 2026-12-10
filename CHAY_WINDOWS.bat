@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    py -m venv .venv
    if errorlevel 1 goto :error
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto :error
if not exist .env (
    copy .env.example .env >nul
    echo First run: edit .env and import the demo database following database\README.md.
    echo The launcher will never import or reset your database automatically.
    pause
    exit /b 1
)
.venv\Scripts\python.exe -c "from hotel.models.database import engine; from sqlalchemy import inspect; import sys; sys.exit(0 if inspect(engine).has_table('rooms') else 2)"
if errorlevel 2 (
    echo No rooms table found, or database check failed.
    echo For demo installation, follow database\README.md before launching.
    echo For an intentional empty installation, run main.py manually after configuring MySQL.
    pause
    exit /b 1
)
if errorlevel 1 goto :error
.venv\Scripts\python.exe main.py
if errorlevel 1 goto :error
exit /b 0
:error
echo Startup failed. Check MySQL, .env and README.md. No database reset was performed.
pause
exit /b 1
