@echo off
cd /d "%~dp0"
echo ============================================================
echo   PRIME PULSE STUDIO - AUTO-REBRAND (ISHOWSPEED)
echo ============================================================
echo.
python fresh_start_rebrand.py --channel speed --all --keep-shared-logs
echo.
pause
