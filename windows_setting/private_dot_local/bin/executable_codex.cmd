@echo off
setlocal
set "CODEX_EXT_ROOT=%USERPROFILE%\.vscode-oss\extensions"
if not exist "%CODEX_EXT_ROOT%" set "CODEX_EXT_ROOT=%USERPROFILE%\.vscode\extensions"
set "CODEX_EXE="
for /f "delims=" %%D in ('dir /b /ad /o-d "%CODEX_EXT_ROOT%\openai.chatgpt-*" 2^>nul') do (
    if exist "%CODEX_EXT_ROOT%\%%D\bin\windows-x86_64\codex.exe" (
        set "CODEX_EXE=%CODEX_EXT_ROOT%\%%D\bin\windows-x86_64\codex.exe"
        goto run
    )
)
echo Codex CLI not found under the VS Code or VSCodium ChatGPT extension directories. 1>&2
exit /b 1
:run
"%CODEX_EXE%" %*
exit /b %errorlevel%
