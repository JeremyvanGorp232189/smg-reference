@echo off
rem Thin wrapper so CMD users can rotate by double-click or name.
powershell -ExecutionPolicy Bypass -File "%~dp0rotate-api-key.ps1" %*
