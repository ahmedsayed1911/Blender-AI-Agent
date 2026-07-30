<#
.SYNOPSIS
    Start the Blender-AI-Agent web backend with the supported model roles.

.DESCRIPTION
    The per-role model variables and the Blender bridge timeout default to
    values that fail for video jobs (every critique routes to the slow 32B
    model, and render_video exceeds the 120s per-call socket timeout). This
    script sets the stabilized development configuration explicitly so the
    Web Studio demo does not depend on remembering hidden variables.

    Backward-compatible defaults in core/config.py are intentionally left
    unchanged; this script overrides them for local development only.
#>
[CmdletBinding()]
param(
    [string]$BindHost = "127.0.0.1",
    [int]$Port = 8000,
    [string]$PlannerModel = "qwen3-coder-next:latest",
    [string]$CriticModel = "qwen3-vl:8b",
    [string]$ComparatorModel = "qwen3-vl:8b",
    [string]$FinalAuditModel = "qwen3-vl:32b",
    [int]$BlenderTimeoutSeconds = 900
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

# Planner: structure and repair planning only, never geometry code.
$env:BAA_PLANNING_MODEL = $PlannerModel

# Vision roles: fast critique/comparison, 32B reserved for explicit audits.
$env:BAA_VISION_CRITIC_MODEL = $CriticModel
$env:BAA_VISION_COMPARATOR_MODEL = $ComparatorModel
$env:BAA_VISION_FINAL_AUDIT_MODEL = $FinalAuditModel

# render_video renders every frame inside one bridge call.
$env:BAA_BLENDER_TIMEOUT = "$BlenderTimeoutSeconds"

Write-Host "Blender-AI-Agent development backend" -ForegroundColor Cyan
Write-Host "  planner    : $env:BAA_PLANNING_MODEL"
Write-Host "  critic     : $env:BAA_VISION_CRITIC_MODEL"
Write-Host "  comparator : $env:BAA_VISION_COMPARATOR_MODEL"
Write-Host "  final audit: $env:BAA_VISION_FINAL_AUDIT_MODEL"
Write-Host "  bridge timeout: $env:BAA_BLENDER_TIMEOUT s"
Write-Host "  listening  : http://${BindHost}:${Port}"
Write-Host ""
Write-Host "The Blender bridge must be running separately on 127.0.0.1:8765" -ForegroundColor Yellow
Write-Host "  see tests/blender/run_bridge_runtime.py" -ForegroundColor Yellow
Write-Host ""

python -m uvicorn web_backend.app:create_app --factory --host $BindHost --port $Port
