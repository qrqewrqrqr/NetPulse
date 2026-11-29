@echo off
python -m uvicorn server.app:app --host 127.0.0.1 --port 8080
pause
