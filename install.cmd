@echo off
setlocal DisableDelayedExpansion
set "PATH=%SystemRoot%\System32;%PATH%"
"%SystemRoot%\System32\where.exe" py.exe >nul 2>nul
if errorlevel 1 (
    for /f "delims=" %%P in ('where.exe python.exe 2^>nul ^| findstr.exe /i /v /l "WindowsApps"') do (
        "%%P" -X utf8 -I -S -B "%~dp0install.py" %*
        goto done
    )
    echo Python 3.11+ x64 required. Run install.py with your Python interpreter.
    exit /b 1
) else (
    py.exe -3 -X utf8 -I -S -B "%~dp0install.py" %*
)
:done
set "rc=%errorlevel%"
if not "%rc%"=="0" echo Setup failed. Verify Windows and 64-bit Python 3.11 or newer.
exit /b %rc%
