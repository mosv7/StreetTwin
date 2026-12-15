param([string]$Port, [switch]$NodeRed, [switch]$SetupWifi, [switch]$Usb)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$bridgeUrl = 'http://127.0.0.1:8765'
function Test-StreetTwin {
    try {
        $state = Invoke-RestMethod "$bridgeUrl/api/state" -TimeoutSec 2
        return $null -ne $state.energy -and $null -ne $state.port
    } catch { return $false }
}
if ($NodeRed) {
    if (!(Test-StreetTwin)) { throw 'Start StreetTwin first, then open the Node-RED launcher.' }
    $map = 'http://127.0.0.1:1880/streettwin'
    try { $existing = Invoke-WebRequest $map -UseBasicParsing -TimeoutSec 2 } catch { $existing = $null }
    if ($existing -and $existing.Content.Contains('StreetTwin')) {
        Start-Process $map
        return
    }
    $red = Join-Path $PSScriptRoot '.runtime/node_modules/node-red/red.js'
    if (!(Test-Path -LiteralPath $red)) {
        if (!(Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Install Node.js with npm to use Node-RED.' }
        & npm.cmd install --prefix .runtime --no-audit --no-fund node-red@5.0.10
        if ($LASTEXITCODE) { throw 'Node-RED installation failed.' }
    }
    $profileDir = Join-Path $PSScriptRoot '.runtime/node-red-user'
    New-Item -ItemType Directory -Force $profileDir | Out-Null
    Copy-Item -LiteralPath 'ui/node-red-flow.json' -Destination (Join-Path $profileDir 'flows.json') -Force
    Write-Host "Opening the Node-RED map at $map. Keep this window open."
    $process = Start-Process node -ArgumentList @("`"$red`"",'--userDir',"`"$profileDir`"",'--settings',"`"$PSScriptRoot/ui/settings.js`"") -NoNewWindow -PassThru
    try {
        for ($i = 0; $i -lt 30 -and !$process.HasExited; $i++) {
            try { $response = Invoke-WebRequest $map -UseBasicParsing -TimeoutSec 1 } catch { $response = $null }
            if ($response -and $response.StatusCode -eq 200) { Start-Process $map; break }
            Start-Sleep -Milliseconds 500
        }
        $process.WaitForExit()
    } finally { if (!$process.HasExited) { $process.Kill() } }
    return
}
if (!$SetupWifi -and (Test-StreetTwin)) {
    $running = Invoke-RestMethod "$bridgeUrl/api/state" -TimeoutSec 2
    if ($running.simulation -eq $true) { throw 'A simulation session is running. Close Start-Simulation first, then start the real ESP32 session.' }
    Start-Process "$bridgeUrl/"
    return
}
$python = Join-Path $PSScriptRoot '.runtime/python/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) {
    & py -3 -m venv .runtime/python
    if ($LASTEXITCODE) { throw 'Python 3.13 with py launcher is required.' }
}
& $python -c "import importlib.util as u,sys;sys.exit(int(any(u.find_spec(p) is None for p in ['serial','paho','amqtt'])))"
if ($LASTEXITCODE) {
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE) { throw 'Python dependency installation failed.' }
}
$arguments = @('-B', 'twin.py')
if ($SetupWifi) {
    $argsForSetup = @('-B', 'wireless.py')
    if ($Port) { $argsForSetup += @('--port', $Port) }
    & $python @argsForSetup
    if ($LASTEXITCODE) { throw 'Wi-Fi setup did not complete.' }
    return
}
if ($Usb) { $arguments += '--usb' }
if ($Port) { $arguments += @('--port', $Port) }
Write-Host "Opening $bridgeUrl/. Keep this window open while using the board."
$process = Start-Process $python -ArgumentList $arguments -NoNewWindow -PassThru
try {
    for ($i = 0; $i -lt 30 -and !$process.HasExited; $i++) {
        if (Test-StreetTwin) { Start-Process "$bridgeUrl/"; break }
        Start-Sleep -Milliseconds 500
    }
    $process.WaitForExit()
    if ($process.ExitCode) { throw "StreetTwin exited with code $($process.ExitCode)." }
} finally { if (!$process.HasExited) { $process.Kill() } }
