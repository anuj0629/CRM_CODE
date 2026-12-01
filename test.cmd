@echo off
rem Runs all linters and test suites. Add -E2E for the Playwright end-to-end tests.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\test.ps1" %*
