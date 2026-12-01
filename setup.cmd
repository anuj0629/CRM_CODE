@echo off
rem One-command setup (portable runtimes, dependencies, database, demo import). Safe to re-run.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup.ps1" %*
