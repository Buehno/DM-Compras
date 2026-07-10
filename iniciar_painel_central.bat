@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat (
    start "DM-Compras - Painel Central" cmd /k ".venv\Scripts\activate && python -m painel_central.app"
) else (
    start "DM-Compras - Painel Central" cmd /k "python -m painel_central.app"
)
timeout /t 2 >nul
start http://localhost:5000
