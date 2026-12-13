param(
    [switch]$Check
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$commonPath = Join-Path $PSScriptRoot 'Local.Common.ps1'
. $commonPath
$pythonPath = Get-SokratPythonPath -ProjectRoot $projectRoot
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Project Python environment is missing; run scripts/Bootstrap.ps1 first.'
}

Push-Location $projectRoot
try {
    $validator = @'
import json
from pathlib import Path
from openapi_spec_validator import validate

contract = json.loads(Path("contracts/openapi.yaml").read_text(encoding="utf-8"))
validate(contract)
print(f"OpenAPI {contract['openapi']} valid; {len(contract['paths'])} paths")
'@
    & $pythonPath -c $validator
    if ($LASTEXITCODE -ne 0) {
        throw 'OpenAPI validation failed.'
    }

    if ($Check) {
        $schemaPath = Join-SokratPath -Base $projectRoot -Segments @('apps', 'web', 'lib', 'api', 'schema.ts')
        if (-not (Test-Path -LiteralPath $schemaPath -PathType Leaf)) {
            throw 'Generated TypeScript API schema is missing; run Export-OpenApi.ps1 to create it.'
        }

        $temporaryDirectory = Join-SokratPath -Base $projectRoot -Segments @('.private', 'tmp')
        New-Item -ItemType Directory -Path $temporaryDirectory -Force | Out-Null
        $temporarySchema = Join-Path $temporaryDirectory "openapi-schema-$([guid]::NewGuid().ToString('N')).ts"
        try {
            npm exec -- openapi-typescript contracts/openapi.yaml -o $temporarySchema
            if ($LASTEXITCODE -ne 0) {
                throw 'Could not regenerate the TypeScript API schema for consistency checking.'
            }

            $committedSchema = [System.IO.File]::ReadAllText($schemaPath).Replace("`r`n", "`n")
            $generatedSchema = [System.IO.File]::ReadAllText($temporarySchema).Replace("`r`n", "`n")
            if (-not [string]::Equals($committedSchema, $generatedSchema, [StringComparison]::Ordinal)) {
                throw 'Generated TypeScript API schema is stale; run Export-OpenApi.ps1 without -Check.'
            }
            Write-Output 'Generated TypeScript API schema matches the validated OpenAPI contract.'
        }
        finally {
            if (Test-Path -LiteralPath $temporarySchema -PathType Leaf) {
                Remove-Item -LiteralPath $temporarySchema -Force
            }
        }
    }
    else {
        npm run openapi:types
        if ($LASTEXITCODE -ne 0) {
            throw 'TypeScript OpenAPI generation failed.'
        }
    }
}
finally {
    Pop-Location
}
