@echo off
rem primnox: the terminal client for Primnox (backend\primnox2\cli.py).
rem -I keeps the current directory and PYTHONPATH off sys.path, so a stray
rem json.py wherever you run this cannot be imported in place of the real one.
"%~dp0venv\Scripts\python.exe" -I -c "import sys; sys.path.insert(0, r'%~dp0.'); from primnox2.cli import main; sys.exit(main())" %*
