param(
    [ValidateSet('Build', 'Ports', 'Upload', 'Monitor')]
    [string]$Action = 'Build',
    [ValidateSet('oled_debug', 'oled_normal', 'lab_debug', 'lab_normal')]
    [string]$Environment = 'oled_debug',
    [string]$Port
)
$ErrorActionPreference = 'Stop'
$pioCommand = Get-Command platformio, pio -ErrorAction SilentlyContinue | Select-Object -First 1
if ($pioCommand) {
    $pioExecutable = $pioCommand.Source
} else {
    $pioExecutable = Join-Path $env:USERPROFILE '.platformio/penv/Scripts/platformio.exe'
    if (-not (Test-Path -LiteralPath $pioExecutable)) {
        throw 'PlatformIO not found. Install PlatformIO Core or the VS Code PlatformIO extension.'
    }
}
if ($Action -eq 'Ports') {
    & $pioExecutable device list
} elseif ($Action -eq 'Monitor') {
    if (-not $Port) { throw 'Specify -Port with your board COM port.' }
    & $pioExecutable device monitor --port $Port --baud 115200 --rts 0 --dtr 0
} elseif ($Action -eq 'Upload') {
    if (-not $Port) { throw 'Specify -Port with your board COM port.' }
    & $pioExecutable run --project-dir $PSScriptRoot --environment $Environment --target upload --upload-port $Port
} else {
    & $pioExecutable run --project-dir $PSScriptRoot --environment $Environment
}
if ($LASTEXITCODE -ne 0) { throw "PlatformIO exited with code $LASTEXITCODE" }
