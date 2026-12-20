@echo off
setlocal
cd /d "%~dp0"
set "editorPython=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%editorPython%" set "editorPython=python.exe"
if "%~1"=="" (
  "%editorPython%" -B -X utf8 scripts\viewer.py serve --demo --open
) else (
  "%editorPython%" -B -X utf8 scripts\viewer.py serve --root "%~f1" --open
)
if errorlevel 1 pause

