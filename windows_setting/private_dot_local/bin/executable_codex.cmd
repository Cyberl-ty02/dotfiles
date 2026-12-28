@echo off
setlocal
set "CODEX_EXE="
for %%R in ("%USERPROFILE%\.rscode\extensions" "%USERPROFILE%\.vscode-oss\extensions" "%USERPROFILE%\.vscode\extensions") do (
    if not defined CODEX_EXE if exist "%%~R" (
        for /f "delims=" %%D in ('dir /b /ad /o-d "%%~R\openai.chatgpt-*" 2^>nul') do (
            if not defined CODEX_EXE if exist "%%~R\%%D\bin\windows-x86_64\codex.exe" (
                set "CODEX_EXE=%%~R\%%D\bin\windows-x86_64\codex.exe"
            )
        )
    )
)
if not defined CODEX_EXE (
    echo Codex CLI not found under the RSCode, VSCodium, or VS Code ChatGPT extension directories. 1>&2
    exit /b 1
)
:run
"%CODEX_EXE%" %*
exit /b %errorlevel%
