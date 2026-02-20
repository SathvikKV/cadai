$PSScriptRoot
Write-Host "Verify Paths:"
$BackendRoot = Join-Path $PSScriptRoot ".."
$BackendRoot = $BackendRoot.TrimEnd('\')
Write-Host "BackendRoot: $BackendRoot"

$EnvPath = Join-Path $PSScriptRoot "..\.env"
Write-Host "EnvPath: $EnvPath"
Write-Host "Env Exists: $(Test-Path $EnvPath)"

if (Test-Path $EnvPath) {
    Get-Content $EnvPath | ForEach-Object {
        if ($_ -match "^\s*([^#=]+)=(.*)$") {
            $key = $matches[1].Trim()
            $val = $matches[2].Trim().Trim('"').Trim("'")
            Write-Host "Env var: $key = $val"
        }
    }
}
