<#
.SYNOPSIS
  Builds the treasury-services image in ACR and rolls it out to every Container App, so all apps always share one tag.

.DESCRIPTION
  The registry has public access disabled. This script opens it only for the build and always restores it.
  Pass -SkipBuild with -Tag to roll an already-built image out to all apps.
  When deploying infrastructure with Bicep afterwards, pass the same value as imageTag.
#>
[CmdletBinding()]
param(
    [string]$Tag = (git rev-parse --short HEAD),
    [string]$Registry = "crtreasurypovicxcj5t6",
    [string]$ResourceGroup = "rg-treasury-control-pov-swc",
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$image = "$Registry.azurecr.io/treasury-services:$Tag"
$srcDir = Join-Path (Split-Path $PSScriptRoot -Parent) "src"

if (-not $SkipBuild) {
    Write-Host "Opening registry for the build"
    az acr update -n $Registry --public-network-enabled true --default-action Allow -o none
    Start-Sleep 30
    try {
        Push-Location $srcDir
        # --no-logs avoids a Windows log-streaming encoding crash; status is polled instead
        $runId = az acr build --registry $Registry --image "treasury-services:$Tag" --file services\Dockerfile . --no-logs --query runId -o tsv
        Write-Host "ACR run $runId"
        $status = ""
        for ($i = 0; $i -lt 60; $i++) {
            Start-Sleep 10
            $status = az acr task show-run -r $Registry --run-id $runId --query status -o tsv
            if ($status -in "Succeeded", "Failed", "Error", "Canceled") { break }
        }
        if ($status -ne "Succeeded") { throw "Image build ended with status '$status'. Nothing was deployed." }
    }
    finally {
        Pop-Location
        az acr update -n $Registry --public-network-enabled false -o none
        Write-Host "Registry public access: $(az acr show -n $Registry --query publicNetworkAccess -o tsv)"
    }
}

foreach ($app in (az containerapp list -g $ResourceGroup --query "[].name" -o tsv)) {
    Write-Host "Updating $app"
    az containerapp update -n $app -g $ResourceGroup --image $image -o none
}

Start-Sleep 45
az containerapp list -g $ResourceGroup --query "[].{app:name,image:properties.template.containers[0].image}" -o table
Write-Host "Done. Use imageTag=$Tag for any Bicep deployment of infra\apps.bicep."
