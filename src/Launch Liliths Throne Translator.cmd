@echo off
setlocal
title Lilith's Throne Translator
"%~dp0resources\python\python.exe" -B "%~dp0resources\server.py"
if errorlevel 1 pause
