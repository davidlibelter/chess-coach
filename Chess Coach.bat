@echo off
setlocal
title Chess Coach
cd /d "%~dp0"

rem Use a local virtual environment if one exists; otherwise fall back to system python.
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"

:menu
cls
echo ==========================================
echo                CHESS COACH
echo ==========================================
echo.
echo   1.  Start LIVE time-coach (run while you play)
echo   2.  Review my latest game
echo   3.  Review my last N games (choose depth)
echo   4.  Test the coaching VOICE
echo   5.  Test live coach with a SIMULATED game
echo   6.  Run the test suite
echo   7.  Quit
echo.
set "choice="
set /p choice="Choose [1-7]: "

if "%choice%"=="1" goto coach
if "%choice%"=="2" goto review_latest
if "%choice%"=="3" goto review_n
if "%choice%"=="4" goto voice
if "%choice%"=="5" goto simulate
if "%choice%"=="6" goto tests
if "%choice%"=="7" goto end
goto menu

:coach
cls
echo Starting the live time-coach. Keep this window open while you play.
echo Press Ctrl+C to stop and return to the menu.
echo.
python -m backend.live_server
pause
goto menu

:review_latest
cls
python -m review.cli
echo.
pause
goto menu

:review_n
cls
set "n="
set /p n="How many recent games? "
if "%n%"=="" set "n=1"
set "d="
set /p d="Engine depth (blank = default): "
if "%d%"=="" (
  python -m review.cli --games %n%
) else (
  python -m review.cli --games %n% --depth %d%
)
echo.
pause
goto menu

:voice
cls
echo Playing all four urgency tiers (nudge -> warn -> urgent -> critical)...
python -m backend.audio
echo.
pause
goto menu

:simulate
cls
echo Launching the coach server in a new window, then simulating a stalling game...
start "Chess Coach - Live Server" cmd /k python -m backend.live_server
timeout /t 2 >nul
python tests\mock_client.py
echo.
echo (Close the "Live Server" window when you're done listening.)
pause
goto menu

:tests
cls
echo Running unit + integration tests...
echo.
python tests\test_coaching.py
echo.
python tests\test_messages.py
echo.
python tests\test_live_integration.py
echo.
echo Extension logic tests (needs Node):
node tests\test_extension.js
echo.
pause
goto menu

:end
endlocal
