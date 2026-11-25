$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $project

$candidate = Get-ChildItem -LiteralPath ".\dist" -Directory -ErrorAction SilentlyContinue |
    Sort-Object Name -Descending |
    ForEach-Object { Join-Path $_.FullName "CalculadoraFiscal\CalculadoraFiscal.exe" } |
    Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
    Select-Object -First 1
if ($candidate) {
    Start-Process -FilePath $candidate
    exit 0
}

if (Test-Path -LiteralPath ".\.venv\Scripts\python.exe" -PathType Leaf) {
    & .\.venv\Scripts\python.exe .\app.py
    exit $LASTEXITCODE
}

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    Write-Host "Python não encontrado. Instale Python 3.11+ com Tkinter." -ForegroundColor Yellow
    exit 1
}

Write-Host "Abrindo Calculadora Fiscal..." -ForegroundColor Cyan
py -3 .\app.py
exit $LASTEXITCODE
