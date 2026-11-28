# Corre, en orden, las suites del proyecto y al final imprime un resumen con los totales.
#
#   .\scripts\ejecutar_pruebas.ps1                 todas las suites
#   .\scripts\ejecutar_pruebas.ps1 -SinDocker      sin la integración (no necesita Docker)
#
# 1. Unitarias con cobertura de ramas y reporte HTML (htmlcov/index.html)
# 2. Integración contra PostgreSQL y Mailpit (necesita: docker compose up -d)
# 3. Playwright (necesita: playwright install chromium)
# 4. Pylint sobre app y sobre tests
#
# Newman va aparte, porque necesita la aplicación corriendo: el comando está en el README.
param([switch]$SinDocker)

$python = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
$pylintTests = "missing-function-docstring,redefined-outer-name,too-many-arguments,too-many-positional-arguments"
$resumen = [ordered]@{}

function Ejecutar-Suite($titulo, [string[]]$argumentos) {
    Write-Host ""
    Write-Host "=== $titulo ===" -ForegroundColor Cyan
    $salida = & $python @argumentos 2>&1 | ForEach-Object { Write-Host $_; "$_" }
    return @{ Salida = $salida; Codigo = $LASTEXITCODE }
}

function Linea-De($salida, $patron) {
    $linea = $salida | Where-Object { $_ -match $patron } | Select-Object -Last 1
    if ($linea) { return ($linea -replace '=', '').Trim() }
    return "sin resultado"
}

function Nota-De($salida) {
    $linea = $salida | Where-Object { $_ -match 'rated at (\S+)' } | Select-Object -Last 1
    if ($linea -and $linea -match 'rated at (\S+)') { return $Matches[1] }
    return "sin resultado"
}

$u = Ejecutar-Suite "1. Unitarias con cobertura de ramas" @(
    "-m", "pytest", "--cov", "--cov-report=term-missing", "--cov-report=html")
$resumen["Unitarias"] = Linea-De $u.Salida 'passed|failed|error'
$resumen["Cobertura sin Docker"] = ((Linea-De $u.Salida '^TOTAL') -split '\s+')[-1]
$servicios = $u.Salida | Where-Object { $_ -match 'app[\\/]servicios' }
$incompletos = $servicios | Where-Object { $_ -notmatch '\s100%' }
$resumen["Ramas en app/servicios"] = if ($servicios -and -not $incompletos) {
    "100 % en los $($servicios.Count) archivos" } else { "revisar: $($incompletos -join '; ')" }

if ($SinDocker) {
    $resumen["Integración"] = "no se corrió (-SinDocker)"
} else {
    $i = Ejecutar-Suite "2. Integración (PostgreSQL y Mailpit)" @(
        "-m", "pytest", "-m", "integracion", "tests/integracion")
    $resumen["Integración"] = Linea-De $i.Salida 'passed|failed|error'
    $c = Ejecutar-Suite "2b. Cobertura combinada (unitarias e integración)" @(
        "-m", "pytest", "-m", "not funcional", "--cov", "-q")
    $resumen["Cobertura combinada"] = ((Linea-De $c.Salida '^TOTAL') -split '\s+')[-1]
}

$p = Ejecutar-Suite "3. Playwright" @("-m", "pytest", "-m", "funcional", "tests/funcionales")
$resumen["Playwright"] = Linea-De $p.Salida 'passed|failed|error'

$la = Ejecutar-Suite "4. Pylint (app)" @("-m", "pylint", "app")
$resumen["Pylint app"] = Nota-De $la.Salida
$lt = Ejecutar-Suite "4b. Pylint (tests)" @("-m", "pylint", "tests", "--disable=$pylintTests")
$resumen["Pylint tests"] = Nota-De $lt.Salida

Write-Host ""
Write-Host "=== RESUMEN ($(Get-Date -Format 'dd/MM/yyyy HH:mm')) ===" -ForegroundColor Green
foreach ($suite in $resumen.Keys) { Write-Host ("{0,-24} {1}" -f $suite, $resumen[$suite]) }
Write-Host "Reporte HTML de cobertura: htmlcov\index.html"
Write-Host "Newman va aparte, con la aplicación corriendo (ver README, sección Comandos)."

$fallas = @($u, $p, $la, $lt) + $(if ($SinDocker) { @() } else { @($i, $c) }) |
    Where-Object { $_.Codigo -ne 0 }
exit $(if ($fallas) { 1 } else { 0 })
