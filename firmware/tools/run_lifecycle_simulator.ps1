$firmwareRoot = Split-Path -Parent $PSScriptRoot
$compiler = 'C:\msys64\ucrt64\bin\g++.exe'
$compilerDir = Split-Path -Parent $compiler
$includeDir = Join-Path $firmwareRoot 'lib\Lifecycle\src'
$lifecycleSource = Join-Path $includeDir 'Lifecycle.cpp'
$simulatorSource = Join-Path $PSScriptRoot 'lifecycle_simulator.cpp'
$outputDir = Join-Path $firmwareRoot '.pio\simulator'
$simulatorExe = Join-Path $outputDir 'lifecycle_simulator.exe'

if (-not (Test-Path -LiteralPath $compiler)) {
	Write-Error "C++ compiler not found: $compiler"
	exit 1
}

$env:Path = "$compilerDir;$env:Path"
New-Item -ItemType Directory -Path $outputDir -Force | Out-Null

& $compiler -std=c++17 -Wall -Wextra "-I$includeDir" `
	$lifecycleSource $simulatorSource -o $simulatorExe

if ($LASTEXITCODE -ne 0) {
	exit $LASTEXITCODE
}

& $simulatorExe
