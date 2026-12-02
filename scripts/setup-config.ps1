param(
  [Parameter(Mandatory=$true)]
  [ValidateSet('gmail','mailpit','google','vnpay','cloudinary','checkin')]
  [string]$Option
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $root '.env'
if (-not (Test-Path -LiteralPath $envPath -PathType Leaf)) { throw '.env is missing. Run setup first.' }
$lines = [System.Collections.Generic.List[string]]::new()
[IO.File]::ReadAllLines($envPath) | ForEach-Object { $lines.Add($_) }
$current = @{}
foreach ($line in $lines) { if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { $current[$Matches[1]] = $Matches[2].Trim().Trim('"').Trim("'") } }

function Read-Value([string]$Label, [string]$Existing = '', [switch]$Required) {
  $hint = if ($Existing) { ' (blank keeps current)' } else { '' }
  $value = Read-Host "$Label$hint"
  if (-not $value) { $value = $Existing }
  if ($Required -and -not $value.Trim()) { throw "$Label is required; no changes were saved." }
  if ($value.Contains("`n") -or $value.Contains("`r")) { throw 'Newlines are not valid in .env values; no changes were saved.' }
  return $value
}
function Read-Secret([string]$Label, [string]$Existing = '') {
  $hint = if ($Existing) { ' (blank keeps current)' } else { '' }
  $secure = Read-Host "$Label$hint" -AsSecureString
  if ($secure.Length -eq 0) { return $Existing }
  $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
  try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
  finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
function Test-Url([string]$Label, [string]$Value, [string[]]$Schemes = @('https')) {
  $uri = $null
  if (-not [Uri]::TryCreate($Value, [UriKind]::Absolute, [ref]$uri) -or -not $uri.Host -or $Schemes -notcontains $uri.Scheme) { throw "$Label must be a valid $($Schemes -join '/') URL; no changes were saved." }
  return $Value
}
function Format-EnvValue([string]$Value) {
  if ($Value -match '^[A-Za-z0-9_./:@+-]*$') { return $Value }
  if ($Value.Contains("'") -or $Value.Contains("`n") -or $Value.Contains("`r")) { throw 'This value contains a character that cannot be safely represented in .env; no changes were saved.' }
  return "'$Value'"
}
function Save-Env([hashtable]$Changes) {
  $seen = @{}
  $output = [System.Collections.Generic.List[string]]::new()
  foreach ($line in $lines) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=') {
      $key = $Matches[1]
      if ($Changes.ContainsKey($key)) {
        if (-not $seen.ContainsKey($key)) { $output.Add("$key=$(Format-EnvValue ([string]$Changes[$key]))"); $seen[$key] = $true }
        continue
      }
    }
    $output.Add($line)
  }
  foreach ($key in $Changes.Keys) { if (-not $seen.ContainsKey($key)) { $output.Add("$key=$(Format-EnvValue ([string]$Changes[$key]))") } }
  $temp = Join-Path $root ('.env.setup.' + [Guid]::NewGuid().ToString('N'))
  try {
    [IO.File]::WriteAllLines($temp, $output, [Text.UTF8Encoding]::new($false))
    $acl = Get-Acl -LiteralPath $envPath
    Set-Acl -LiteralPath $temp -AclObject $acl
    Move-Item -LiteralPath $temp -Destination $envPath -Force
  } finally { if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force } }
}
function Apply-Service([string]$Service) {
  $answer = Read-Host "Recreate $Service now to apply the setting? [Y/n]"
  if ($answer -and $answer -notmatch '^(y|yes)$') {
    Write-Host "Configuration saved. Recreate later: docker compose up -d --no-deps --force-recreate $Service"
    return
  }
  Push-Location $root
  try {
    & docker compose -f (Join-Path $root 'docker-compose.yml') --env-file $envPath up -d --no-deps --force-recreate $Service
    if ($LASTEXITCODE -eq 0) { Write-Host "$Service was recreated successfully." }
    else { Write-Host "Configuration was saved, but $Service recreation failed (exit $LASTEXITCODE)." -ForegroundColor Red; exit 1 }
  } finally { Pop-Location }
}

$changes = @{}
$service = ''
switch ($Option) {
  'checkin' {
    $isEnabled = $current['BOOKING_DEMO_CHECKIN_MODE'] -eq 'true'
    Write-Host "Demo Check-in Mode is currently $(if($isEnabled){'ENABLED'}else{'DISABLED'})."
    Write-Host 'Enabled mode bypasses only the QR time window; payment, booking state, QR validity, ownership, and one-time-use checks remain enabled.'
    $answer = Read-Host 'Enable Demo Check-in Mode? [y/N]'
    $changes['BOOKING_DEMO_CHECKIN_MODE'] = if ($answer -match '^(y|yes)$') { 'true' } else { 'false' }
    Write-Host "Demo Check-in Mode: $(if($changes['BOOKING_DEMO_CHECKIN_MODE'] -eq 'true'){'ENABLED'}else{'DISABLED'})"
    Write-Host 'A service recreate is required for this environment value to take effect.'
    $service = 'booking-service'
  }
  'gmail' {
    Write-Host 'Optional real Gmail delivery; Mailpit remains the local default. Use a Gmail App Password, never your normal account password.'
    $user = Read-Value 'Gmail address' $current['BOOKING_SMTP_USERNAME'] -Required
    if ($user -notmatch '^[^\s@]+@[^\s@]+\.[^\s@]+$') { throw 'Enter a valid Gmail address; no changes were saved.' }
    $pass = Read-Secret 'Gmail App Password' $current['BOOKING_SMTP_APP_PASSWORD']
    if (-not $pass) { throw 'Gmail App Password is required; no changes were saved.' }
    $changes = @{ BOOKING_SMTP_HOST='smtp.gmail.com'; BOOKING_SMTP_PORT='587'; BOOKING_SMTP_USERNAME=$user; BOOKING_SMTP_APP_PASSWORD=$pass; BOOKING_SMTP_FROM=(Read-Value 'From address' $current['BOOKING_SMTP_FROM']); BOOKING_SMTP_STARTTLS='true' }
    $service = 'booking-service'
  }
  'mailpit' {
    $changes = @{ BOOKING_SMTP_HOST='mailpit'; BOOKING_SMTP_PORT='1025'; BOOKING_SMTP_USERNAME=''; BOOKING_SMTP_APP_PASSWORD=''; BOOKING_SMTP_FROM='no-reply@sport-court.local'; BOOKING_SMTP_STARTTLS='false' }
    $service = 'booking-service'
  }
  'google' {
    Write-Host 'This implementation uses Google Identity Services with a browser Client ID; it has no client-secret or custom callback setting.'
    if ($current['GOOGLE_CLIENT_ID']) {
      $disable = Read-Host 'Disable Google Login? [y/N]'
      if ($disable -match '^(y|yes)$') { $id = '' } else { $id = Read-Value 'Google OAuth Client ID' $current['GOOGLE_CLIENT_ID'] -Required }
    } else { $id = Read-Value 'Google OAuth Client ID' '' }
    if ($id -and $id -notmatch '\.apps\.googleusercontent\.com$') { throw 'This does not look like a Google web Client ID; no changes were saved.' }
    $changes = @{ GOOGLE_CLIENT_ID=$id }
    $service = 'auth-service'
  }
  'vnpay' {
    Write-Host 'VNPay Sandbox is optional. Use publicly reachable Gateway callback URLs for local testing; MOCK remains available.'
    $tmn = Read-Value 'VNPay/TMN Code' $current['VNPAY_TMN_CODE'] -Required
    $secret = Read-Secret 'VNPay Hash Secret' $current['VNPAY_HASH_SECRET']
    if (-not $secret) { throw 'VNPay Hash Secret is required; no changes were saved.' }
    $payment = Read-Value 'Sandbox payment URL' $current['VNPAY_PAYMENT_URL'] -Required
    $return = Read-Value 'VNPay Return URL' $current['VNPAY_RETURN_URL'] -Required
    $ipn = Read-Value 'VNPay IPN URL' $current['VNPAY_IPN_URL'] -Required
    $frontend = Read-Value 'Frontend result URL' $current['VNPAY_FRONTEND_RETURN_URL'] -Required
    $changes = @{
      VNPAY_TMN_CODE=$tmn
      VNPAY_HASH_SECRET=$secret
      VNPAY_PAYMENT_URL=(Test-Url 'Sandbox payment URL' $payment)
      VNPAY_RETURN_URL=(Test-Url 'VNPay Return URL' $return)
      VNPAY_IPN_URL=(Test-Url 'VNPay IPN URL' $ipn)
      VNPAY_FRONTEND_RETURN_URL=(Test-Url 'Frontend result URL' $frontend @('http','https'))
    }
    $service = 'payment-service'
  }
  'cloudinary' {
    Write-Host 'Cloudinary API key must have upload/create permission. Credentials are stored only in the ignored root .env file.'
    $changes = @{
      CLOUDINARY_CLOUD_NAME=(Read-Value 'Cloud Name' $current['CLOUDINARY_CLOUD_NAME'] -Required)
      CLOUDINARY_API_KEY=(Read-Value 'API Key' $current['CLOUDINARY_API_KEY'] -Required)
      CLOUDINARY_API_SECRET=(Read-Secret 'API Secret' $current['CLOUDINARY_API_SECRET'])
    }
    if (-not $changes['CLOUDINARY_API_SECRET']) { throw 'API Secret is required; no changes were saved.' }
    $service = 'court-service'
  }
}
Save-Env $changes
if ($Option -ne 'checkin') { Write-Host 'Configuration saved. Secret values were not displayed.' }
Apply-Service $service
