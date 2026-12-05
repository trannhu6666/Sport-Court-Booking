@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "ENV_CREATED=0"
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
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$p='.env'; $text=[IO.File]::ReadAllText($p); $keys=@('MYSQL_ROOT_PASSWORD','AUTH_DB_PASSWORD','COURT_DB_PASSWORD','BOOKING_DB_PASSWORD','PAYMENT_DB_PASSWORD','JWT_SECRET_KEY','INTERNAL_TOKEN'); foreach($key in $keys){$pattern='(?m)^' + [regex]::Escape($key) + '=replace-with-[^\r\n]*$'; if([regex]::IsMatch($text,$pattern)){$rng=[Security.Cryptography.RandomNumberGenerator]::Create(); $bytes=New-Object byte[] 32; $rng.GetBytes($bytes); $secret=([BitConverter]::ToString($bytes)).Replace('-','').ToLowerInvariant(); $text=[regex]::Replace($text,$pattern,($key+'='+$secret)); $rng.Dispose()}}; [IO.File]::WriteAllText($p,$text,[Text.UTF8Encoding]::new($false))"
  if errorlevel 1 (
    echo ERROR: Local secrets could not be generated. .env was created; review it without sharing secret values.
    exit /b 1
  )
  set "ENV_CREATED=1"
  echo Created .env and generated local secrets. Values were not displayed.
) else (
  echo Existing .env detected; it will not be modified.
)

if "!ENV_CREATED!"=="0" (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$keys=@('MYSQL_ROOT_PASSWORD','AUTH_DB_NAME','AUTH_DB_USER','AUTH_DB_PASSWORD','COURT_DB_NAME','COURT_DB_USER','COURT_DB_PASSWORD','BOOKING_DB_NAME','BOOKING_DB_USER','BOOKING_DB_PASSWORD','PAYMENT_DB_NAME','PAYMENT_DB_USER','PAYMENT_DB_PASSWORD','JWT_SECRET_KEY','INTERNAL_TOKEN'); $lines=[IO.File]::ReadAllLines('.env'); foreach($key in $keys){$pattern='^' + [regex]::Escape($key) + '=.+$'; $foundLines=@($lines | Where-Object { $_ -cmatch $pattern }); $bad='^' + [regex]::Escape($key) + '=(replace-with-|change-me|changeme)'; $badLines=@($foundLines | Where-Object { $_ -cmatch $bad }); if($foundLines.Count -eq 0 -or $badLines.Count -gt 0){[Console]::Error.WriteLine('ERROR: Required local setting '+$key+' is missing or still a template value. Existing .env was preserved; edit it and rerun setup.'); exit 1}}"
  if errorlevel 1 exit /b 1
)

where docker >nul 2>nul || (echo ERROR: Docker CLI was not found. Install Docker Desktop or Docker Engine with Compose v2.& exit /b 1)
docker compose version >nul 2>nul || (echo ERROR: Docker Compose v2 is unavailable.& exit /b 1)
docker info --format "{{.ServerVersion}}" >nul 2>nul || (echo ERROR: Docker Engine is not running or is unavailable to this user.& exit /b 1)
docker compose config --quiet || (echo ERROR: Compose configuration is invalid. Review .env and docker-compose.yml without sharing secret values.& exit /b 1)

echo.
echo Building images and starting services. Existing volumes are preserved; missing project volumes may be created.
docker compose up -d --build
if errorlevel 1 (
  echo ERROR: Compose startup failed. Inspect service logs; no volume is removed by setup.
  exit /b 1
)

call :waittask db-migrations || exit /b 1
call :waittask demo-seed || exit /b 1
call :waithealth || exit /b 1

echo All configured services are healthy. Starting the interactive menu.
echo Local demo accounts (development only; do not use in production):
echo Admin:    admin@courtbook.com / password123
echo Owner 1:  owner@courtbook.com / password123
echo Owner 2:  owner2@courtbook.com / password123
echo Customer: customer@courtbook.com / password123
echo           customer2@courtbook.com / password123
echo           customer3@courtbook.com / password123
call :menu
exit /b 0

:waittask
set "TASK_SERVICE=%~1"
echo Waiting for %TASK_SERVICE% to complete...
for /l %%I in (1,1,100) do (
  set "TASK_ID="
  for /f "delims=" %%C in ('docker compose ps --all --quiet !TASK_SERVICE! 2^>nul') do if not defined TASK_ID set "TASK_ID=%%C"
  if defined TASK_ID (
    set "TASK_STATE="
    set "TASK_CODE="
    for /f "delims=" %%V in ('docker inspect --format "{{.State.Status}}" !TASK_ID! 2^>nul') do set "TASK_STATE=%%V"
    for /f "delims=" %%V in ('docker inspect --format "{{.State.ExitCode}}" !TASK_ID! 2^>nul') do set "TASK_CODE=%%V"
    if "!TASK_STATE!"=="exited" (
      if not "!TASK_CODE!"=="0" (echo ERROR: !TASK_SERVICE! failed with exit code !TASK_CODE!. Inspect docker compose logs !TASK_SERVICE!.& exit /b 1)
      exit /b 0
    )
    if "!TASK_STATE!"=="dead" (echo ERROR: !TASK_SERVICE! stopped unexpectedly. Inspect docker compose logs !TASK_SERVICE!.& exit /b 1)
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
      set "SERVICE_HEALTH="
      for /f "delims=" %%V in ('docker inspect --format "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}" !SERVICE_ID! 2^>nul') do set "SERVICE_HEALTH=%%V"
      if not "!SERVICE_HEALTH!"=="running|healthy" set "ALL_READY=0"
    )
  )
  if "!ALL_READY!"=="1" exit /b 0
  timeout /t 3 /nobreak >nul
)
docker compose ps
echo ERROR: One or more services did not become healthy within 5 minutes. Review logs; no volume was removed.
exit /b 1

:menu
cls
echo === Sport Court Booking Setup ===
echo 1. Open Management UI (sign-in appears when no session exists)
echo 2. Open Customer sign-in
echo 3. Open Mailpit inbox
echo 4. Display demo accounts
echo 5. Configure Gmail (Mailpit / Real SMTP)
echo 6. Configure Google Login / Disable Google Login
echo 7. Configure VNPay Sandbox
echo 8. Configure Cloudinary
echo 9. Enable / Disable Demo Check-in Mode
echo 10. Stop Services (keep volumes)
echo 0. Exit without stopping services
set "OPTION="
set /p "OPTION=Select an option: "
if not defined OPTION (echo No selection received.& goto exit_menu)
if /i "!OPTION!"=="1" goto open_management
if /i "!OPTION!"=="2" goto open_customer
if /i "!OPTION!"=="3" goto open_mailpit
if /i "!OPTION!"=="4" goto accounts
if "!OPTION!"=="5" goto configure_email
if "!OPTION!"=="6" (call :runconfig google& goto menu)
if "!OPTION!"=="7" (call :runconfig vnpay& goto menu)
if "!OPTION!"=="8" (call :runconfig cloudinary& goto menu)
if "!OPTION!"=="9" (call :runconfig checkin& goto menu)
if "!OPTION!"=="10" goto stop
if "!OPTION!"=="0" goto exit_menu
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

:open_mailpit
call :gateway_port mailpit 8025 8025
start "" "http://localhost:!PORT_VALUE!/"
goto menu

:configure_email
echo Configure Booking email delivery:
echo 1. Use local Mailpit (default)
echo 2. Configure real Gmail SMTP
echo 0. Cancel
set "EMAIL_OPTION="
set /p "EMAIL_OPTION=Select an option: "
if "!EMAIL_OPTION!"=="1" (call :runconfig mailpit& goto menu)
if "!EMAIL_OPTION!"=="2" (call :runconfig gmail& goto menu)
goto menu

:accounts
echo Local demo accounts - development only; never use in production:
echo Admin:    admin@courtbook.com / password123
echo Owner 1:  owner@courtbook.com / password123
echo Owner 2:  owner2@courtbook.com / password123
echo Customer: customer@courtbook.com / password123
echo           customer2@courtbook.com / password123
echo           customer3@courtbook.com / password123
pause
goto menu

:stop
set "ANSWER=N"
set /p "ANSWER=Stop project services now? Named volumes will be retained. [y/N]: "
if /i "!ANSWER!"=="Y" (
  docker compose stop
  if errorlevel 1 (
    echo ERROR: Could not stop all project services. Check service status.
    docker compose ps --all
    pause
  ) else (
    set "RUNNING_SERVICES="
    for /f "delims=" %%C in ('docker compose ps --quiet 2^>nul') do set "RUNNING_SERVICES=1"
    if defined RUNNING_SERVICES (
      echo ERROR: Stop returned success but some services are still running.
      docker compose ps
      pause
    ) else (
      echo Project services stopped; named volumes were retained.
      pause
    )
  )
)
goto menu

:exit_menu
docker compose ps --quiet >nul 2>nul
if errorlevel 1 (
  echo Exiting; service state could not be verified.
  exit /b 0
)
set "RUNNING_SERVICES="
for /f "delims=" %%C in ('docker compose ps --quiet 2^>nul') do set "RUNNING_SERVICES=1"
if defined RUNNING_SERVICES (echo Exiting; one or more project services remain running.) else echo Exiting; no project services are currently running.
exit /b 0

:runconfig
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup-config.ps1" %~1
set "CONFIG_EXIT=%ERRORLEVEL%"
if not "%CONFIG_EXIT%"=="0" echo Configuration was not fully applied. Check the message above; secret values were not displayed.
pause
exit /b %CONFIG_EXIT%
