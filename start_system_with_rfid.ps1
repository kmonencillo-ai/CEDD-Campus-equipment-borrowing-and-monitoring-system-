param(
    [string]$RfidPort = "",
    [int]$RfidBaud = 9600,
    [int]$DjangoPort = 8000,
    [string]$RfidMode = "transaction",
    [switch]$NoRfid
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonPath = Join-Path $projectRoot "..\..\venv\Scripts\python.exe"
$logDir = Join-Path $projectRoot "logs"
$rfidLog = Join-Path $logDir "rfid-listener.log"

if (-not (Test-Path -LiteralPath $pythonPath)) {
    $pythonPath = "python"
}

if (-not (Test-Path -LiteralPath $logDir)) {
    New-Item -ItemType Directory -Path $logDir | Out-Null
}

function Get-ArduinoSerialPort {
    param([string]$PythonPath)

    $detectScript = @"
from serial.tools import list_ports

for port in list_ports.comports():
    text = f"{port.device} {port.description} {port.hwid}".upper()
    if "BLUETOOTH" in text or "BTHENUM" in text:
        continue
    if any(marker in text for marker in ("ARDUINO", "USB", "CH340", "CH341", "CP210", "USB-SERIAL")):
        print(port.device)
        break
"@

    try {
        $detectedPort = & $PythonPath -c $detectScript 2>$null
        $detectedPort = ($detectedPort | Where-Object { $_ } | Select-Object -First 1).Trim()
        if ($detectedPort) {
            return $detectedPort
        }
    } catch {
        return ""
    }

    return ""
}

$portInUse = Get-NetTCPConnection -LocalPort $DjangoPort -State Listen -ErrorAction SilentlyContinue
if ($portInUse) {
    Write-Host ""
    Write-Host "Port $DjangoPort is already in use. Close the running Django server first." -ForegroundColor Yellow
    Write-Host ""
    exit 1
}

Set-Location -LiteralPath $projectRoot

if (-not $RfidPort -and -not $NoRfid) {
    try {
        $savedPort = & $pythonPath manage.py shell -c "from core.models import SystemSettings; settings = SystemSettings.load(); print(settings.rfid_reader_port or '')" 2>$null
        $savedPort = ($savedPort | Where-Object { $_ -and -not $_.StartsWith('[settings]') } | Select-Object -Last 1).Trim()
        if ($savedPort) {
            $RfidPort = $savedPort
            Write-Host "Using saved RFID port from System Settings: $RfidPort" -ForegroundColor Cyan
        }
    } catch {
        Write-Host "Could not read saved RFID port. You can still pass -RfidPort COM3." -ForegroundColor Yellow
    }
}

if (-not $NoRfid) {
    $availablePorts = @([System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object)
    if ($RfidPort -and ($availablePorts -notcontains $RfidPort)) {
        Write-Host "Saved RFID port $RfidPort is not connected right now." -ForegroundColor Yellow
        $RfidPort = ""
    }

    if (-not $RfidPort) {
        $RfidPort = Get-ArduinoSerialPort -PythonPath $pythonPath
    }

    if ($RfidPort) {
        Write-Host "Auto-detected RFID port: $RfidPort" -ForegroundColor Cyan
        try {
            & $pythonPath manage.py shell -c "from core.models import SystemSettings; settings = SystemSettings.load(); settings.rfid_reader_port = '$RfidPort'; settings.rfid_reader_baud = $RfidBaud; settings.save(); print(settings.rfid_reader_port)" | Out-Null
        } catch {
            Write-Host "Could not save the auto-detected RFID port. The listener will still try $RfidPort." -ForegroundColor Yellow
        }
    }
}

if ($RfidPort -and -not $NoRfid) {
    $listenerArgs = @(
        "manage.py",
        "rfid_serial_listener",
        "--port",
        $RfidPort,
        "--baud",
        "$RfidBaud",
        "--mode",
        $RfidMode
    )
    $listenerCommand = "& `"$pythonPath`" " + ($listenerArgs -join " ") + " *> `"$rfidLog`""
    Start-Process -WindowStyle Hidden -FilePath "powershell.exe" -ArgumentList @(
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        "Set-Location -LiteralPath `"$projectRoot`"; $listenerCommand"
    )
    Write-Host "RFID listener started on $RfidPort. Log: $rfidLog" -ForegroundColor Green
} else {
    Write-Host "RFID listener was not started. Connect the Arduino/RFID reader or pass -RfidPort COM3." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Campus Equipment System:"
Write-Host "  http://127.0.0.1:$DjangoPort/"
Write-Host "  RFID page: http://127.0.0.1:$DjangoPort/rfid/"
Write-Host ""
Write-Host "Keep this window open while testing."
Write-Host ""

& $pythonPath manage.py runserver "127.0.0.1:$DjangoPort"
