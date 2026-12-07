@echo off
setlocal
rem Git Bash exports HOME, which makes native Windows Neomacs ignore APPDATA.
set "HOME="
set "LANG=en_US.UTF-8"
set "LC_ALL=en_US.UTF-8"
rem Do not depend on the parent process having refreshed its machine PATH.
if exist "%ProgramFiles%\Git\cmd\git.exe" set "PATH=%ProgramFiles%\Git\cmd;%PATH%"
set "NEOMACS="
if exist "%LOCALAPPDATA%\Programs\NEO Emacs\bin\neomacs.exe" set "NEOMACS=%LOCALAPPDATA%\Programs\NEO Emacs\bin\neomacs.exe"
if not defined NEOMACS for /f "delims=" %%I in ('where neomacs.exe 2^>nul') do if not defined NEOMACS set "NEOMACS=%%I"
if not exist "%NEOMACS%" (
    echo Neomacs not found. Run windows_setting\install_doom.ps1 after installing it. 1>&2
    exit /b 1
)
set "EMACS=%NEOMACS%"
set "EMACSDIR=%APPDATA%\.emacs.d"
set "DOOMCLI=%EMACSDIR%\bin\doom"
if not exist "%DOOMCLI%" (
    echo Doom CLI not found: %DOOMCLI% 1>&2
    exit /b 1
)
rem Upstream doom.ps1 loses Neomacs' exit status on the normal path. Call its Lisp
rem entry point directly and provide the same environment variables it sets.
set "__DOOMSH=ps1"
set "__DOOMPID=%RANDOM%"
set "__DOOMSTEP=0"
set "__DOOMGEOM=120x40"
"%NEOMACS%" -q --no-site-file --batch --eval "(setq warning-inhibit-types '((files missing-lexbind-cookie)))" --load "%DOOMCLI%" -- --no-color %*
exit /b %errorlevel%
