param(
    [Parameter(Mandatory)][string] $Python,
    [Parameter(Mandatory)][string] $Jdk,
    [Parameter(Mandatory)][string] $Go,
    [string] $OutputDirectory = (Join-Path $PSScriptRoot 'dist')
)

$ErrorActionPreference = 'Stop'
$project = $PSScriptRoot
$pythonExe = (Resolve-Path -LiteralPath $Python).ProviderPath
$env:JAVA_HOME = (Resolve-Path -LiteralPath $Jdk).ProviderPath
$goExe = (Resolve-Path -LiteralPath $Go).ProviderPath
$OutputDirectory = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)

function Confirm-Exit([string] $Step) {
    if ($LASTEXITCODE -ne 0) { throw "$Step falhou (código $LASTEXITCODE)." }
}

& $pythonExe -c "import struct, tkinter, simplejson, PyInstaller; assert struct.calcsize('P') == 8; assert PyInstaller.__version__ == '6.22.3'; t=tkinter.Tcl(); t.eval('info patchlevel')"
Confirm-Exit 'Verificação do Python x64, Tkinter e dependências'
& (Join-Path $env:JAVA_HOME 'bin\java.exe') -version
Confirm-Exit 'Verificação do JDK'
& $goExe version
Confirm-Exit 'Verificação do Go'

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$job = Join-Path $OutputDirectory ("CalculadoraFiscal-" + $stamp + '-' + [guid]::NewGuid().ToString('N').Substring(0, 6))
New-Item -ItemType Directory -Path $job -Force | Out-Null
$build = Join-Path $job 'build'
$runtime = Join-Path $build 'runtime'
$databaseRoot = Join-Path $runtime 'calculadora\db'
New-Item -ItemType Directory -Path $databaseRoot -Force | Out-Null
$licenseRoot = Join-Path $runtime 'licencas'
New-Item -ItemType Directory -Path $licenseRoot -Force | Out-Null

foreach ($entry in @(
    @{ Name='calculadora-rtc-regime-regular'; Jar='api-regime-geral.jar' },
    @{ Name='calculadora-rtc-simples-nacional'; Jar='api-simples-nacional.jar' }
)) {
    $src = Join-Path $project $entry.Name
    $copy = Join-Path $build $entry.Name
    Copy-Item -LiteralPath $src -Destination $copy -Recurse
    Copy-Item -LiteralPath (Join-Path $src 'LICENSE') -Destination (Join-Path $licenseRoot ($entry.Name + '.txt'))
    Push-Location $copy
    try {
        if ($entry.Jar -eq 'api-regime-geral.jar') {
            New-Item -ItemType Directory -Path '.\calculadora\db' -Force | Out-Null
            & .\mvnw.cmd '-Dflyway.configFiles=flyway/flyway-pro.conf' -B flyway:migrate
            Confirm-Exit 'Geração da base fiscal SQLite'
            Copy-Item -LiteralPath '.\calculadora\db\calculadora-pro.db' -Destination $databaseRoot
        }
        & .\mvnw.cmd -B -DskipTests clean package
        Confirm-Exit "Empacotamento de $($entry.Name)"
        Copy-Item -LiteralPath (Join-Path 'target' $entry.Jar) -Destination $runtime
    } finally {
        Pop-Location
    }
}

$danfse = Join-Path $project 'calculadora-rtc-gerador-danfse'
Copy-Item -LiteralPath (Join-Path $danfse 'LICENSE') -Destination (Join-Path $licenseRoot 'calculadora-rtc-gerador-danfse.txt')
Push-Location $danfse
try {
    & $goExe build -trimpath -o (Join-Path $runtime 'danfse.exe') ./cmd/danfse-desktop
    Confirm-Exit 'Compilação do DANFSe'
} finally {
    Pop-Location
}

$javaRuntime = Join-Path $runtime 'java'
New-Item -ItemType Directory -Path $javaRuntime | Out-Null
foreach ($entry in @('bin', 'conf', 'legal', 'lib', 'release')) {
    Copy-Item -LiteralPath (Join-Path $env:JAVA_HOME $entry) -Destination $javaRuntime -Recurse
}

& $pythonExe (Join-Path $project 'check_runtime.py') $runtime
Confirm-Exit 'Verificação de integração dos motores'

$packOptions = @('--onedir', '--windowed', '--noupx', '--name', 'CalculadoraFiscal',
    '--distpath', $job, '--workpath', (Join-Path $build 'pyinstaller'), '--specpath', $build,
    '--copy-metadata', 'simplejson',
    '--add-data', "$runtime;runtime", (Join-Path $project 'app.py'))
& $pythonExe -m PyInstaller @packOptions
Confirm-Exit 'Empacotamento da interface'
$release = Join-Path $job 'CalculadoraFiscal'
Write-Host "Pasta candidata: $release"
Write-Host 'Teste a instalação em um Windows limpo e assine o pacote antes de distribuir.'
