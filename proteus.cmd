@echo off
setlocal
if defined PROTEUS_PYTHON (
  "%PROTEUS_PYTHON%" "%~dp0proteus_cli.py" %*
) else (
  python "%~dp0proteus_cli.py" %*
)
exit /b %errorlevel%
