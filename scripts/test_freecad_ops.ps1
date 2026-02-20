$env:FREECADCMD_PATH = "C:/Program Files/FreeCAD 1.0/bin/freecadcmd.exe"
$planPath = Resolve-Path "$PSScriptRoot/../backend/test_plan.json" -ErrorAction SilentlyContinue

# Create Plan if missing
if (-not $planPath) {
    $plan = @{
        schema_version = "v1"
        model_name     = "test_box"
        units          = "mm"
        operations     = @(
            @{ op = "create_box"; name = "body"; length = 50; width = 50; height = 10 }
        )
    }
    $plan | ConvertTo-Json -Depth 5 | Set-Content "$PSScriptRoot/../backend/test_plan.json"
    $planPath = Resolve-Path "$PSScriptRoot/../backend/test_plan.json"
}

$env:PROMPT2CAD_PLAN_JSON = $planPath.Path
$env:PROMPT2CAD_RESULT_JSON = "$PSScriptRoot/../backend/test_result.json"
$env:PROMPT2CAD_OUT_STL = "$PSScriptRoot/../backend/test_model.stl"
$env:PROMPT2CAD_OUT_STEP = "$PSScriptRoot/../backend/test_model.step"
$env:PROMPT2CAD_OUT_META = "$PSScriptRoot/../backend/test_meta.json"

$scriptPath = Resolve-Path "$PSScriptRoot/../backend/cad/freecad_build.py"
$scriptPath = $scriptPath.Path.Replace("/", "\")

Write-Host "Running FreeCAD..."
Write-Host "CMD: $env:FREECADCMD_PATH $scriptPath"

# Invoke and capture output to host
& $env:FREECADCMD_PATH $scriptPath 2>&1 | Out-String | Write-Host

if ($LASTEXITCODE -eq 0) {
    Write-Host "Exit Code 0 (Success)"
    if (Test-Path $env:PROMPT2CAD_RESULT_JSON) {
        Write-Host "Result JSON Content:"
        Get-Content $env:PROMPT2CAD_RESULT_JSON
    }
    else {
        Write-Host "Result JSON missing!"
    }
}
else {
    Write-Host "Failed with exit code $LASTEXITCODE"
}
