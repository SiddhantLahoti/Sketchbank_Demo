@echo off
echo Stopping PostgreSQL Server...
"D:\pgsql\bin\pg_ctl.exe" -D "D:\pgsql\data" stop
pause