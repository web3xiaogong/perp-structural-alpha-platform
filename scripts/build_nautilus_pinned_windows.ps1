param(
    [string]$Reference = "%USERPROFILE%\Documents\ChatGPT\_references\nautilus_trader",
    [string]$OutputRoot = "E:\CryptoResearchDataLake\_work\nautilus-pinned-windows-build",
    [string]$Python = "py -3.14"
)

$ErrorActionPreference = "Stop"
$expectedCommit = "2114cf6f761429e0adb5ca9596fcd7b895b16011"
$pythonSource = Join-Path $Reference "python"
$logPath = Join-Path $OutputRoot "build.log"
$wheelhouse = Join-Path $OutputRoot "wheelhouse"
$pipCache = Join-Path $OutputRoot "pip-cache"
$tempRoot = Join-Path $OutputRoot "tmp"

New-Item -ItemType Directory -Force -Path $wheelhouse, $pipCache, $tempRoot | Out-Null
if (-not (Test-Path (Join-Path $Reference ".git"))) {
    throw "pinned reference is not a git checkout: $Reference"
}
$actualCommit = (& git -C $Reference rev-parse HEAD).Trim()
if ($actualCommit -ne $expectedCommit) {
    throw "pinned commit mismatch: expected $expectedCommit, got $actualCommit"
}

$env:PIP_CACHE_DIR = $pipCache
$env:TEMP = $tempRoot
$env:TMP = $tempRoot
$pythonParts = $Python -split "\s+"
& $pythonParts[0] $pythonParts[1..($pythonParts.Length - 1)] -m pip wheel --no-deps --no-build-isolation --wheel-dir $wheelhouse $pythonSource *> $logPath
$exitCode = $LASTEXITCODE
$metadata = [ordered]@{
    schema = "perp-alpha-nautilus-pinned-windows-build-v1"
    expected_commit = $expectedCommit
    actual_commit = $actualCommit
    reference = $Reference
    python_source = $pythonSource
    output_root = $OutputRoot
    log_path = $logPath
    wheelhouse = $wheelhouse
    exit_code = $exitCode
    link_executable = [bool](Get-Command link.exe -ErrorAction SilentlyContinue)
    completed_at_utc = [DateTime]::UtcNow.ToString("o")
}
$metadata | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $OutputRoot "build-metadata.json") -Encoding UTF8
Get-Content $logPath -Tail 120
if ($exitCode -ne 0) { exit $exitCode }
