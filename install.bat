@echo off
setlocal EnableExtensions
title nkGit v1.0.0 installer

set "SRC=%~dp0nkGit"
set "NUKE_DIR=%USERPROFILE%\.nuke"
set "DEST=%NUKE_DIR%\nkGit"
set "INIT=%NUKE_DIR%\init.py"
set "LINE=nuke.pluginAddPath('./nkGit')"
set "VERSION=1.0.0"

echo.
echo ===== nkGit v%VERSION% installer =====
echo.

if not exist "%SRC%\nkgit_core.py" (
    echo ERROR: Could not find the nkGit folder next to this installer.
    echo Extract the whole zip first, then run install.bat again.
    goto :fail
)

if not exist "%NUKE_DIR%" mkdir "%NUKE_DIR%"
if not exist "%NUKE_DIR%" (
    echo ERROR: Could not create %NUKE_DIR%
    goto :fail
)

echo [1/3] Copying plugin to %DEST%
if exist "%DEST%" rmdir /s /q "%DEST%"
xcopy "%SRC%" "%DEST%" /E /I /Y /Q >nul
if errorlevel 1 (
    echo ERROR: Copy failed.
    goto :fail
)

echo [2/3] Backing up init.py
set "STAMP="
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss" 2^>nul') do set "STAMP=%%i"
if not defined STAMP set "STAMP=backup"

if exist "%INIT%" (
    copy /Y "%INIT%" "%INIT%.bak_%STAMP%" >nul
    if errorlevel 1 (
        echo ERROR: Could not back up init.py. It was not modified.
        goto :fail
    )
    echo       Backup saved: %INIT%.bak_%STAMP%
) else (
    echo       No init.py found - a new one will be created.
)

echo [3/3] Updating init.py
set "HASLINE="
if exist "%INIT%" findstr /L /C:"%LINE%" "%INIT%" >nul 2>&1 && set "HASLINE=1"
if defined HASLINE (
    echo       init.py already contains the nkGit line - left unchanged.
    goto :done
)

set "HASIMPORT="
if exist "%INIT%" findstr /L /B /C:"import nuke" "%INIT%" >nul 2>&1 && set "HASIMPORT=1"
if exist "%INIT%" echo.>>"%INIT%"
if not defined HASIMPORT echo import nuke>>"%INIT%"
echo # nkGit>>"%INIT%"
echo nuke.pluginAddPath^('./nkGit'^)>>"%INIT%"
echo       Added the nkGit line to init.py

:done
echo.
echo Done. Restart Nuke - the nkGit menu will appear in the menu bar.
echo.
pause
exit /b 0

:fail
echo.
echo Installation did not complete.
echo.
pause
exit /b 1
