# Smoke Test for Prompt2CAD Backend
# Verifies FreeCAD integration and API health

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendRoot = Split-Path -Parent $ScriptDir
$EnvPath = Join-Path $BackendRoot ".env"

# Load environment variables from .env
if (Test-Path $EnvPath) {
    Get-Content $EnvPath | ForEach-Object {
        if ($_ -match "=(.*)") {
            $key = $_.Split("=")[0].Trim()
            $val = $_.Split("=")[1].Trim().Trim('"').Trim("'")
            [Environment]::SetEnvironmentVariable($key, $val, "Process")
        }
    }
}

$FreeCADPath = $env:FREECADCMD_PATH
if (-not $FreeCADPath -or -not (Test-Path $FreeCADPath)) {
    Write-Error "FreeCAD not found at '$FreeCADPath'. Check .env"
}

$ScriptPath = Join-Path $BackendRoot "cad\freecad_build.py"

# Helper function to run a case
function Run-Test($Name, $PlanContent) {
    Write-Host "--- Test: $Name ---" -ForegroundColor Cyan
    $JobId = "smoke_$Name"
    $JobDir = Join-Path $BackendRoot "outputs\$JobId"
    if (-not (Test-Path $JobDir)) { New-Item -ItemType Directory -Force -Path $JobDir | Out-Null }
    
    $TestPlanPath = Join-Path $JobDir "plan.json"
    $TestPlanContent = $PlanContent | ConvertTo-Json -Depth 10
    Set-Content -Path $TestPlanPath -Value $TestPlanContent
    
    $TestResultPath = Join-Path $JobDir "result.json"
    $TestStlPath = Join-Path $JobDir "model.stl"
    $TestStepPath = Join-Path $JobDir "model.step"
    $TestMetaPath = Join-Path $JobDir "meta.json"
    
    # Env vars
    $env:PROMPT2CAD_PLAN_JSON = $TestPlanPath
    $env:PROMPT2CAD_RESULT_JSON = $TestResultPath
    $env:PROMPT2CAD_OUT_STL = $TestStlPath
    $env:PROMPT2CAD_OUT_STEP = $TestStepPath
    $env:PROMPT2CAD_OUT_META = $TestMetaPath
    
    $start = Get-Date
    $Proc = Start-Process -FilePath $FreeCADPath -ArgumentList "`"$ScriptPath`"" -PassThru -Wait -NoNewWindow -RedirectStandardOutput "$JobDir\stdout.log" -RedirectStandardError "$JobDir\stderr.log"
    $duration = (Get-Date) - $start
    
    if ($Proc.ExitCode -ne 0) {
        Write-Error "$Name failed with exit code $($Proc.ExitCode). See $JobDir\stderr.log"
    }
    
    if (-not (Test-Path $TestStlPath)) { Write-Error "$Name MISSING STL" }
    if (-not (Test-Path $TestResultPath)) { Write-Error "$Name MISSING Result JSON" }
    else {
        $res = Get-Content $TestResultPath -Raw | ConvertFrom-Json
        if (-not $res.ok) { Write-Error "$Name Result Error: $($res.error)" }
        else { Write-Host "$Name PASSED ($($duration.TotalSeconds)s)" -ForegroundColor Green }
    }
}

# 1. Plate
$PlatePlan = @{
    "model_name" = "plate"
    "units"      = "mm"
    "operations" = @(
        @{ "op" = "create_box"; "length" = 100; "width" = 100; "height" = 10 },
        @{ "op" = "cut_hole_4_corners"; "target" = "body"; "diameter" = 6; "corner_offset" = 10 }
    )
}
Run-Test "Plate" $PlatePlan

# 2. Piston
$PistonPlan = @{
    "model_name" = "piston"
    "units"      = "mm"
    "operations" = @(
        @{ "op" = "create_cylinder"; "name" = "body"; "radius" = 30; "height" = 70 },
        @{ "op" = "cut_cylinder_hole"; "target" = "body"; "diameter" = 18; "length" = 70; "axis" = "X"; "center" = @(0, 0, 35) },
        @{ "op" = "cut_grooves_circular"; "target" = "body"; "groove_width" = 2; "groove_depth" = 1.5; "axis" = "Z"; "z_positions" = @(60, 55) }
    )
}
Run-Test "Piston" $PistonPlan

# 3. Case
$CasePlan = @{
    "model_name" = "case"
    "units"      = "mm"
    "operations" = @(
        @{ "op" = "create_rounded_box"; "name" = "body"; "length" = 60; "width" = 60; "height" = 20; "radius" = 5 },
        @{ "op" = "shell"; "target" = "body"; "thickness" = 2; "open_face" = "top" },
        @{ "op" = "cut_cylinder_hole"; "target" = "body"; "diameter" = 3; "length" = 90; "axis" = "Y"; "center" = @(0, 30, 10) }
    )
}
Run-Test "Case" $CasePlan

# 4. Pokeball
$PokePlan = @{
    "model_name" = "pokeball"
    "units"      = "mm"
    "operations" = @(
        @{ "op" = "create_sphere"; "name" = "body"; "radius" = 30; "center" = @(0, 0, 0) },
        @{ "op" = "cut_equator_groove"; "target" = "body"; "groove_width" = 6; "groove_depth" = 3; "axis" = "Z" },
        @{ "op" = "cut_circular_recess"; "target" = "body"; "axis" = "Y"; "center" = @(0, 30, 0); "outer_diameter" = 14; "depth" = 1 },
        @{ "op" = "add_cylinder_boss"; "target" = "body"; "name" = "button"; "axis" = "Y"; "center" = @(0, 30.5, 0); "diameter" = 10; "height" = 3 },
        @{ "op" = "split_by_plane"; "target" = "body"; "plane" = "XY"; "keep" = "both"; "output_names" = @("top", "bottom") }
    )
}
Run-Test "Pokeball" $PokePlan

Write-Host "ALL TESTS COMPLETED"
