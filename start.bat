@echo off
echo ========================================================
echo  Starting Thesis Services (FastAPI, Flask, PostgreSQL, pgAdmin)
echo ========================================================

docker compose up -d

echo.
echo Services status:
docker compose ps
echo.
echo Backend API (FastAPI):   http://localhost:8000/docs
echo CCTV Website (Flask):   http://localhost:5000
echo pgAdmin 4:              http://localhost:5050
echo PostgreSQL:             localhost:5432 (thesis_db)
echo.
pause

