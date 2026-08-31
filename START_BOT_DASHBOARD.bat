@echo off
title CoinDCX Futures Algo Bot - Quantum Terminal
echo ========================================================
echo   Starting CoinDCX Futures Algo Bot & Web Dashboard...
echo ========================================================

:: Open Dashboard in default browser after 2 seconds
start "" "http://localhost:5000"

:: Run Python Bot & Server
python main.py

pause
