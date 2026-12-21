@echo off
setlocal
"%SystemRoot%\System32\where.exe" py.exe >nul 2>nul
if errorlevel 1 (
    python.exe -X utf8 -I -S -B "%~dp0install.py" %*
) else (
    py.exe -3 -X utf8 -I -S -B "%~dp0install.py" %*
)
set "rc=%errorlevel%"
if not "%rc%"=="0" echo Setup failed. Verify Windows and 64-bit Python 3.11 or newer.
if "%~1"=="" pause
exit /b %rc%
