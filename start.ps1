param(
    [ValidatePattern('^COM[0-9]+$')][string]$Port,
    [switch]$NodeRed, [switch]$SetupWifi, [switch]$Usb,
    [switch]$Simulate, [switch]$Stop, [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$runtime = Join-Path $PSScriptRoot '.runtime'
$python = Join-Path $runtime 'python\Scripts\python.exe'
$gateway = Join-Path $PSScriptRoot 'twin.py'
$red = Join-Path $runtime 'node_modules\node-red\red.js'
$profileDir = Join-Path $runtime 'node-red-user'
$bridgeUrl = 'http://127.0.0.1:8765'
$map = 'http://127.0.0.1:1880/streettwin'

function Get-StreetState {
    if (-not ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains 8765)) { return }
    try {
        $state = Invoke-RestMethod "$bridgeUrl/api/state" -TimeoutSec 2
        if ($null -ne $state.energy -and $null -ne $state.simulation) {return $state}
    } catch { return }
}
function Stop-StreetService([int]$ListenerPort, [string]$EntryPoint) {
    $listener = Get-NetTCPConnection -State Listen -LocalPort $ListenerPort -LocalAddress '127.0.0.1' -ErrorAction SilentlyContinue
    if (!$listener) { return }
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    if (!$owner -or !$owner.CommandLine.Contains('"' + $EntryPoint + '"')) {
        throw "Port $ListenerPort belongs to another session. Close that session first."
    }
    Stop-Process -Id $owner.ProcessId -ErrorAction Stop
    Wait-Process -Id $owner.ProcessId -Timeout 5 -ErrorAction SilentlyContinue
}
function Start-StreetService($Executable, $Arguments, $Name) {
    Start-Process -FilePath $Executable -ArgumentList $Arguments -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput "$runtime\$Name.log" -RedirectStandardError "$runtime\$Name-error.log"
}
function Start-StreetMap {
    if (!(Test-Path -LiteralPath $red)) {
        if (!(Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Node.js and npm are required for Node-RED.' }
        & npm.cmd install --prefix $runtime --no-audit --no-fund node-red@5.0.10 | Out-Host
        if ($LASTEXITCODE) {throw 'Node-RED installation failed.'}
    }
    $redRunning = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains 1880
    if (!$redRunning) {
        New-Item -ItemType Directory -Force -Path $profileDir | Out-Null
        Copy-Item -LiteralPath 'ui/node-red-flow.json' -Destination (Join-Path $profileDir 'flows.json') -Force
        $redArgs = '"{0}" --userDir "{1}" --settings "{2}\ui\settings.js"' -f $red,$profileDir,$PSScriptRoot
        $nodeProcess = Start-StreetService 'node.exe' $redArgs 'red'
    }
    for ($i=0; $i -lt 50; $i++) {
        if ($nodeProcess -and $nodeProcess.HasExited) {break}
        try {
            $response = Invoke-WebRequest $map -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -eq 200 -and $response.Content.Contains('StreetTwin')) {return $map}
        } catch {}
        Start-Sleep -Milliseconds 250
    }
    throw 'Check the Node-RED logs in .runtime or port 1880.'
}

New-Item -ItemType Directory -Force -Path $runtime | Out-Null
$running = Get-StreetState
if ($NodeRed -and $running) { $Simulate = $running.simulation }
$changeMode = $running -and ($running.simulation -ne $Simulate.IsPresent -or
    ($Usb -and $running.transport -ne 'USB serial') -or ($Port -and $running.port -ne $Port))
if ($Stop -or $changeMode -or $SetupWifi) {
    if ($running) {
        if ($running.connected -and $running.injected_lamp) {
            $restore = Invoke-RestMethod "$bridgeUrl/api/fault" -Method Post -Body '{"lamp":0}' -ContentType 'application/json' -TimeoutSec 6
            if (!$restore.ok) {throw 'Restore the lamp before switching sessions.'}
        }
        Stop-StreetService 8765 $gateway
        $running = $null
    }
    if ($Stop) {
        Stop-StreetService 1880 $red
        Write-Host 'StreetTwin stopped.'
        return
    }
}
if (!$running) {
    if ($Simulate) {
        $executable = & py -3 -c "import sys; print(sys.executable)"
        $arguments = '-B -u "{0}" --simulate' -f $gateway
    } else {
        if (!(Test-Path -LiteralPath $python)) {
            & py -3 -m venv "$runtime\python"
            if ($LASTEXITCODE) {throw 'Install Python 3.13 with the Windows py launcher.'}
        }
        & $python -c "import importlib.util as u,sys;sys.exit(int(any(u.find_spec(p) is None for p in ['serial','paho','amqtt'])))"
        if ($LASTEXITCODE) {
            & $python -m pip install -r requirements.txt
            if ($LASTEXITCODE) {throw 'Python dependency installation failed.'}
        }
        if ($SetupWifi) {
            $setupArgs = @('-B','wireless.py')
            if ($Port) {$setupArgs += @('--port',$Port)}
            & $python @setupArgs
            if ($LASTEXITCODE) {throw 'Check USB and the ESP32 firmware.'}
            return
        }
        $executable = $python
        $arguments = '-B -u "{0}"' -f $gateway
        if ($Usb -or $Port) { $arguments += ' --usb' }
        if ($Port) { $arguments += " --port $Port" }
        if (!$Usb -and !$Port) {
            & $python -B wireless.py --reconnect
            if ($LASTEXITCODE) { $arguments += ' --usb' }
        }
    }
    $service = Start-StreetService $executable $arguments 'gateway'
    for ($i=0; $i -lt 40 -and !$service.HasExited; $i++) {
        Start-Sleep -Milliseconds 250
        $running = Get-StreetState
        if ($running) {break}
    }
    if (!$running -or $running.simulation -ne $Simulate.IsPresent) {
        Get-Content "$runtime\gateway-error.log" -Tail 6
        throw 'StreetTwin startup failed. Check the board and port 8765.'
    }
}
$url = "$bridgeUrl/"
if (!$Simulate -or $NodeRed -or (Test-Path -LiteralPath $red)) {
    try { $url = Start-StreetMap } catch { Write-Warning $_.Exception.Message }
}
Write-Host "$($running.transport)  $url"
if (!$NoBrowser) { Start-Process $url }
