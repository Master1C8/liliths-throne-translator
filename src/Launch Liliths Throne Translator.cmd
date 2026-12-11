@echo off
setlocal
start "" "%~dp0resources\python\pythonw.exe" -B "%~dp0resources\server.py" %*
