@echo off
rem Starts backend (second window) and frontend; then open http://localhost:5173
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
