@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

if not exist ".env" (
  if not exist ".env.example" (
    echo ERROR: .env.example is missing.
    exit /b 1
  )
  copy /y ".env.example" ".env" >nul
  if errorlevel 1 (
    echo ERROR: Could not create .env from .env.example.
    exit /b 1
  )
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$p='.env'; $text=[IO.File]::ReadAllText($p); $keys=@('MYSQL_ROOT_PASSWORD','AUTH_DB_PASSWORD','COURT_DB_PASSWORD','BOOKING_DB_PASSWORD','PAYMENT_DB_PASSWORD','JWT_SECRET_KEY','INTERNAL_TOKEN'); foreach($key in $keys){$pattern='(?m)^'+[regex]::Escape($key)+'=replace-with-[^\r\n]*$'; if([regex]::IsMatch($text,$pattern)){$rng=[Security.Cryptography.RandomNumberGenerator]::Create(); $bytes=New-Object byte[] 32; $rng.GetBytes($bytes); $secret=([BitConverter]::ToString($bytes)).Replace('-','').ToLowerInvariant(); $text=[regex]::Replace($text,$pattern,($key+'='+$secret)); $rng.Dispose()}}; [IO.File]::WriteAllText($p,$text,[Text.UTF8Encoding]::new($false))"
  if errorlevel 1 (
    echo ERROR: Local secrets could not be generated. .env was created; review it without sharing secret values.
    exit /b 1
  )
  echo Created .env and generated local secrets. Values were not displayed.
) else (
  echo Existing .env detected; it will not be modified.
)

for %%K in (MYSQL_ROOT_PASSWORD AUTH_DB_NAME AUTH_DB_USER AUTH_DB_PASSWORD COURT_DB_NAME COURT_DB_USER COURT_DB_PASSWORD BOOKING_DB_NAME BOOKING_DB_USER BOOKING_DB_PASSWORD PAYMENT_DB_NAME PAYMENT_DB_USER PAYMENT_DB_PASSWORD JWT_SECRET_KEY INTERNAL_TOKEN) do (
  findstr /r /c:"^%%K=replace-with-" /c:"^%%K=$" ".env" >nul
  if not errorlevel 1 (
    echo ERROR: Required local setting %%K is missing or still a template value. Existing .env was preserved; edit it and rerun setup.
    exit /b 1
  )
)

where docker >nul 2>nul || (echo ERROR: Docker CLI was not found. Install Docker Desktop with Compose v2.& exit /b 1)
docker compose version >nul 2>nul || (echo ERROR: Docker Compose v2 is unavailable.& exit /b 1)
docker info --format "{{.ServerVersion}}" >nul 2>nul || (echo ERROR: Docker Engine is not running or is unavailable.& exit /b 1)
docker compose config --quiet || (echo ERROR: Compose configuration is invalid. Review .env without sharing its contents.& exit /b 1)

echo.
echo Building and starting services. Existing volumes are preserved; missing project volumes may be created.
docker compose up -d --build
if errorlevel 1 (
  echo ERROR: Compose startup failed. Review service logs; setup did not remove or reset volumes.
  exit /b 1
)

call :waittask db-migrations || exit /b 1
call :waittask demo-seed || exit /b 1

call :waithealth || exit /b 1
echo All configured services are healthy.
echo Local demo accounts (development only):
echo Admin: admin@courtbook.com / password123
echo Owner 1: owner@courtbook.com / password123
echo Owner 2: owner2@courtbook.com / password123
echo Customer: customer@courtbook.com / password123
echo Customer: customer2@courtbook.com / password123
echo Customer: customer3@courtbook.com / password123
call :menu
exit /b 0

:waittask
set "TASK_SERVICE=%~1"
echo Waiting for %~1 to complete...
for /l %%I in (1,1,100) do (
  set "TASK_ID="
  for /f "delims=" %%C in ('docker compose ps --all --quiet !TASK_SERVICE! 2^>nul') do if not defined TASK_ID set "TASK_ID=%%C"
  if defined TASK_ID (
    set "TASK_STATE="
    set "TASK_CODE="
    for /f "delims=" %%V in ('docker inspect --format "{{.State.Status}}" !TASK_ID! 2^>nul') do set "TASK_STATE=%%V"
    for /f "delims=" %%V in ('docker inspect --format "{{.State.ExitCode}}" !TASK_ID! 2^>nul') do set "TASK_CODE=%%V"
    if "!TASK_STATE!"=="exited" (
      if not "!TASK_CODE!"=="0" (echo ERROR: !TASK_SERVICE! failed; inspect docker compose logs !TASK_SERVICE!.& exit /b 1)
      exit /b 0
    )
    if "!TASK_STATE!"=="dead" (echo ERROR: !TASK_SERVICE! stopped unexpectedly.& exit /b 1)
  )
  timeout /t 3 /nobreak >nul
)
echo ERROR: !TASK_SERVICE! did not complete within 5 minutes. Inspect its logs.
exit /b 1

:waithealth
echo Waiting for service health checks (up to 5 minutes)...
for /l %%I in (1,1,100) do (
  set "ALL_READY=1"
  for %%S in (auth-db court-db booking-db payment-db auth-service court-service booking-service payment-service nginx-gateway mailpit) do (
    set "SERVICE_ID="
    for /f "delims=" %%C in ('docker compose ps --quiet %%S 2^>nul') do if not defined SERVICE_ID set "SERVICE_ID=%%C"
    if not defined SERVICE_ID set "ALL_READY=0"
    if defined SERVICE_ID (
      for /f "delims=" %%V in ('docker inspect --format "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}" !SERVICE_ID! 2^>nul') do set "SERVICE_HEALTH=%%V"
      if not "!SERVICE_HEALTH!"=="running|healthy" set "ALL_READY=0"
    )
  )
  if "!ALL_READY!"=="1" exit /b 0
  timeout /t 3 /nobreak >nul
)
docker compose ps
echo ERROR: Services did not become healthy within 5 minutes. Review logs; no volume was removed.
exit /b 1

:waitdbhealth
echo Waiting for database health checks (up to 5 minutes)...
for /l %%I in (1,1,100) do (
  set "ALL_READY=1"
  for %%S in (auth-db court-db booking-db payment-db) do (
    set "SERVICE_ID="
    for /f "delims=" %%C in ('docker compose ps --quiet %%S 2^>nul') do if not defined SERVICE_ID set "SERVICE_ID=%%C"
    if not defined SERVICE_ID set "ALL_READY=0"
    if defined SERVICE_ID (
      for /f "delims=" %%V in ('docker inspect --format "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}" !SERVICE_ID! 2^>nul') do set "SERVICE_HEALTH=%%V"
      if not "!SERVICE_HEALTH!"=="running|healthy" set "ALL_READY=0"
    )
  )
  if "!ALL_READY!"=="1" exit /b 0
  timeout /t 3 /nobreak >nul
)
docker compose ps --all
echo ERROR: One or more databases did not become healthy within 5 minutes.
exit /b 1

:menu
cls
echo === Sport Court Booking ===
echo 1. Open Management UI
echo 2. Open Customer UI
echo 3. Open API documentation
echo 4. Open Mailpit
echo 5. Show demo accounts
echo 6. Check service health
echo 7. View service logs
echo 8. Restart application services
echo 9. Stop services (keep volumes)
echo 10. Start services
echo 11. Configure real Gmail
echo 12. Configure Google Login
echo 13. Configure VNPay Sandbox
echo 14. Configure Cloudinary
echo 15. Enable/Disable Demo Check-in Mode
echo 16. Restore local Mailpit email
echo Q. Exit without stopping services
set "OPTION="
set /p "OPTION=Select an option: "
if not defined OPTION (echo No selection received.& goto exit_menu)
if /i "!OPTION!"=="1" goto open_management
if /i "!OPTION!"=="2" goto open_customer
if /i "!OPTION!"=="3" goto open_docs
if /i "!OPTION!"=="4" goto open_mailpit
if /i "!OPTION!"=="5" goto accounts
if /i "!OPTION!"=="6" goto health
if /i "!OPTION!"=="7" goto logs
if /i "!OPTION!"=="8" goto restart
if /i "!OPTION!"=="9" goto stop
if /i "!OPTION!"=="10" goto start
if "!OPTION!"=="11" (call :runconfig gmail& goto menu)
if "!OPTION!"=="12" (call :runconfig google& goto menu)
if "!OPTION!"=="13" (call :runconfig vnpay& goto menu)
if "!OPTION!"=="14" (call :runconfig cloudinary& goto menu)
if "!OPTION!"=="15" (call :runconfig checkin& goto menu)
if "!OPTION!"=="16" (call :runconfig mailpit& goto menu)
if /i "!OPTION!"=="Q" goto exit_menu
echo Choose one of the listed options.
pause
goto menu

:gateway_port
set "PORT_VALUE=%~3"
for /f "tokens=2 delims=:" %%P in ('docker compose port %~1 %~2 2^>nul') do set "PORT_VALUE=%%P"
exit /b 0

:open_management
call :gateway_port nginx-gateway 8080 8080
start "" "http://localhost:!PORT_VALUE!/management/index.html"
goto menu
:open_customer
call :gateway_port nginx-gateway 8080 8080
start "" "http://localhost:!PORT_VALUE!/customer/sign-in.html"
goto menu
:open_docs
call :gateway_port auth-service 8001 8001
start "" "http://localhost:!PORT_VALUE!/docs"
call :gateway_port court-service 8002 8002
start "" "http://localhost:!PORT_VALUE!/docs"
call :gateway_port booking-service 8003 8003
start "" "http://localhost:!PORT_VALUE!/docs"
call :gateway_port payment-service 8004 8004
start "" "http://localhost:!PORT_VALUE!/docs"
goto menu
:open_mailpit
call :gateway_port mailpit 8025 8025
start "" "http://localhost:!PORT_VALUE!/"
goto menu
:accounts
echo Local demo accounts - development only; never use in production:
echo Admin:    admin@courtbook.com / password123
echo Owner 1:  owner@courtbook.com / password123
echo Owner 2:  owner2@courtbook.com / password123
echo Customer: customer@courtbook.com / password123
echo            customer2@courtbook.com / password123
echo            customer3@courtbook.com / password123
pause
goto menu
:health
docker compose ps
pause
goto menu
:logs
set "LOG_SERVICE="
set /p "LOG_SERVICE=Service name (auth-service, court-service, booking-service, payment-service, nginx-gateway, mailpit, auth-db, court-db, booking-db, payment-db, db-migrations, demo-seed): "
for %%S in (auth-service court-service booking-service payment-service nginx-gateway mailpit auth-db court-db booking-db payment-db db-migrations demo-seed) do if /i "!LOG_SERVICE!"=="%%S" set "LOG_SERVICE=%%S"
if not "!LOG_SERVICE!"=="auth-service" if not "!LOG_SERVICE!"=="court-service" if not "!LOG_SERVICE!"=="booking-service" if not "!LOG_SERVICE!"=="payment-service" if not "!LOG_SERVICE!"=="nginx-gateway" if not "!LOG_SERVICE!"=="mailpit" if not "!LOG_SERVICE!"=="auth-db" if not "!LOG_SERVICE!"=="court-db" if not "!LOG_SERVICE!"=="booking-db" if not "!LOG_SERVICE!"=="payment-db" if not "!LOG_SERVICE!"=="db-migrations" if not "!LOG_SERVICE!"=="demo-seed" (echo Unknown service.& pause& goto menu)
docker compose logs --tail 100 "!LOG_SERVICE!"
goto menu
:restart
docker compose restart auth-service court-service booking-service payment-service nginx-gateway mailpit
if errorlevel 1 (echo ERROR: Application service restart failed.& pause& goto menu)
call :waithealth
if errorlevel 1 (pause& goto menu)
echo Application services restarted and healthy.
pause
goto menu
:stop
set "ANSWER=N"
set /p "ANSWER=Stop project services now? Named volumes will be retained. [y/N]: "
if /i "!ANSWER!"=="Y" (
  docker compose stop
  if errorlevel 1 (echo ERROR: Could not stop all project services. Check service status.& docker compose ps --all& pause) else (
    set "RUNNING_SERVICES="
    for /f "delims=" %%C in ('docker compose ps --quiet 2^>nul') do set "RUNNING_SERVICES=1"
    if defined RUNNING_SERVICES (echo ERROR: Stop returned success but some services are still running.& docker compose ps& pause) else echo Project services stopped; named volumes were retained.
  )
)
goto menu
:start
docker compose start auth-db court-db booking-db payment-db mailpit
if errorlevel 1 (echo ERROR: Database start failed. Check service status and logs.& pause& goto menu)
call :waitdbhealth
if errorlevel 1 (pause& goto menu)
docker compose start auth-service court-service booking-service payment-service nginx-gateway
if errorlevel 1 (echo ERROR: Application service start failed. Check service status and logs.& pause& goto menu)
call :waithealth
if errorlevel 1 (pause& goto menu)
echo Services started and healthy; Compose also ran the configured migration and seed dependencies.
pause
goto menu
:exit_menu
docker compose ps --quiet >nul 2>nul
if errorlevel 1 (echo Exiting; service state could not be verified.& exit /b 0)
set "RUNNING_SERVICES="
for /f "delims=" %%C in ('docker compose ps --quiet 2^>nul') do set "RUNNING_SERVICES=1"
if defined RUNNING_SERVICES (echo Exiting; one or more project services remain running.) else echo Exiting; no project services are currently running.
exit /b 0
:runconfig
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup-config.ps1" %~1
if errorlevel 1 echo Configuration was not fully applied. Check the message above; secret values were not displayed.
pause
exit /b 0
