@echo off
setlocal DisableDelayedExpansion
set "PATH=%SystemRoot%\System32;%PATH%"
set "probe=import sys;sys.exit(0 if sys.version_info[:2]>=(3,11) and sys.maxsize>2**32 else 1)"
where.exe py.exe >nul 2>nul
if not errorlevel 1 (
    for %%V in (-3 -3.14 -3.13 -3.12 -3.11) do (
        py.exe %%V -I -S -B -c "%probe%" >nul 2>nul
        if not errorlevel 1 (
            py.exe %%V -X utf8 -I -S -B "%~dp0install.py" %*
            goto done
        )
    )
)
for /f "delims=" %%P in ('where.exe python.exe 2^>nul ^| findstr.exe /i /v /l "WindowsApps"') do (
    "%%P" -I -S -B -c "%probe%" >nul 2>nul
    if not errorlevel 1 (
        "%%P" -X utf8 -I -S -B "%~dp0install.py" %*
        goto done
    )
)
echo Python 3.11+ x64 required. Run install.py with your Python interpreter.
exit /b 1
:done
exit /b %errorlevel%
