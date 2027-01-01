@echo off
rem Python with Primnox's document tools, for a Code session (coding/own_python.py).
setlocal
set "PYTHONPATH=%PRIMNOX_PYTHON_PATH%"
set "PYTHONUTF8=1"
"%PRIMNOX_PYTHON%" %*
