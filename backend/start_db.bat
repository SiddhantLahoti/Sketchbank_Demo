@echo off
echo Starting Portable PostgreSQL Server...
"D:\pgsql\bin\pg_ctl.exe" -D "D:\pgsql\data" start
echo.
echo Database server is ready!
pause