@echo off
setlocal
rem Keep native Windows Neomacs on its APPDATA-based Doom installation.
set "HOME="
set "LANG=en_US.UTF-8"
set "LC_ALL=en_US.UTF-8"
if exist "%ProgramFiles%\Git\cmd\git.exe" set "PATH=%ProgramFiles%\Git\cmd;%PATH%"
set "NEOMACS="
if exist "%LOCALAPPDATA%\Programs\NEO Emacs\bin\neomacs.exe" set "NEOMACS=%LOCALAPPDATA%\Programs\NEO Emacs\bin\neomacs.exe"
if not defined NEOMACS for /f "delims=" %%I in ('where neomacs.exe 2^>nul') do if not defined NEOMACS set "NEOMACS=%%I"
if not exist "%NEOMACS%" (
    echo Neomacs not found. Run windows_setting\install_doom.ps1 after installing it. 1>&2
    exit /b 1
)
"%NEOMACS%" -nw --load "%APPDATA%\.emacs.d\early-init.el" %*
