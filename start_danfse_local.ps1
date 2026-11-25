$ErrorActionPreference = "Stop"
$project = Join-Path $PSScriptRoot "calculadora-rtc-gerador-danfse"

if (-not (Get-Command go -ErrorAction SilentlyContinue)) {
    throw "Go não encontrado. Instale Go 1.27+ antes de iniciar o DANFSe."
}

Set-Location $project
$env:SERVER_HOST = "127.0.0.1"
$env:SERVER_PORT = "8081"
$env:SERVER_ALLOW_REMOTE = "false"
$env:LOG_LEVEL = "info"

Write-Host "DANFSe local: http://127.0.0.1:8081" -ForegroundColor Cyan
Write-Host "Acesso pela rede bloqueado por configuração local." -ForegroundColor Green
go run .\cmd\danfse
