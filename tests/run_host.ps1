param([Parameter(Mandatory=$true)][ValidateSet('maya','max')]$HostName,
      [Parameter(Mandatory=$true)][string]$Executable,
      [ValidateSet('regression','interactive','movie','jade')][string]$Mode='regression')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$env:TOPOLINE_RUN = $root
$env:TOPOLINE_HOST = $HostName
$env:TOPOLINE_MODE = $Mode
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:MAYA_APP_DIR = Join-Path $root 'build\topoline_maya'
$env:MAYA_DISABLE_CIP = '1'
$env:MAYA_DISABLE_CER = '1'
$env:MAYA_UI_LANGUAGE = 'en_US'
$dir = Join-Path $root 'build'
if ($Mode -ne 'regression') {
    $env:MAYA_APP_DIR = Join-Path $dir ('topoline_'+$Mode)
}
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$report = Join-Path $dir ($HostName+'.txt')
Set-Content -LiteralPath $report -Value '' -Encoding ASCII
if ($HostName -eq 'maya') {
    $options = '-noAutoloadPlugins -script "' + (Join-Path $PSScriptRoot 'launch.mel') + '"'
} else {
    $options = '-q -silent -U MAXScript "' + (Join-Path $PSScriptRoot 'launch.ms') + '"'
}
$style = if ($Mode -eq 'interactive') {'Normal'} else {'Hidden'}
$proc = Start-Process -FilePath $Executable -ArgumentList $options -WorkingDirectory $dir -WindowStyle $style -PassThru
Write-Output "Test PID $($proc.Id)"
