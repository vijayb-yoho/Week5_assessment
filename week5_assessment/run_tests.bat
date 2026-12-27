@echo off
call .venv\Scripts\activate
pytest -v --cov=app --cov-report=term-missing
pause
