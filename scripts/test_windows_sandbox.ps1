param([Parameter(Mandatory=$true)][string]$AppRoot,
      [Parameter(Mandatory=$true)][string]$Work)
$ErrorActionPreference = 'Stop'
if (Test-Path -LiteralPath $Work) { throw 'Choose a new Sandbox work directory' }
$workRoot = (New-Item -ItemType Directory -Path $Work).FullName
$sandbox = Get-Command WindowsSandbox.exe -ErrorAction SilentlyContinue
if (-not $sandbox) {
    @{status='blocked';reason='Windows Sandbox is not available; no clean test was run';
      clean_standard_user_offline_acceptance='not_performed';independent_human_review='not_performed'} |
      ConvertTo-Json | Set-Content (Join-Path $workRoot 'sandbox-status.json')
    exit 3
}
$inputRoot = (Resolve-Path -LiteralPath $AppRoot).Path
$harnessRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\delivery\windows')).Path
$outputRoot = (New-Item -ItemType Directory -Path (Join-Path $workRoot 'output')).FullName
$escape = { param($value) [Security.SecurityElement]::Escape($value) }
$config = @"
<Configuration>
 <Networking>Disable</Networking><ClipboardRedirection>Disable</ClipboardRedirection>
 <AudioInput>Disable</AudioInput><VideoInput>Disable</VideoInput><PrinterRedirection>Disable</PrinterRedirection>
 <MappedFolders>
  <MappedFolder><HostFolder>$(& $escape $inputRoot)</HostFolder><SandboxFolder>C:\IDSovInput</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
  <MappedFolder><HostFolder>$(& $escape $harnessRoot)</HostFolder><SandboxFolder>C:\IDSovHarness</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
  <MappedFolder><HostFolder>$(& $escape $outputRoot)</HostFolder><SandboxFolder>C:\IDSovOutput</SandboxFolder><ReadOnly>false</ReadOnly></MappedFolder>
 </MappedFolders>
 <LogonCommand><Command>powershell.exe -NoProfile -File C:\IDSovHarness\sandbox_bootstrap.ps1</Command></LogonCommand>
</Configuration>
"@
$configPath = Join-Path $workRoot 'clean-offline.wsb'
$config | Set-Content -LiteralPath $configPath -Encoding UTF8
$process = Start-Process -FilePath $sandbox.Source -ArgumentList ('"' + $configPath + '"') -WindowStyle Hidden -PassThru
if (-not $process.WaitForExit(900000)) { throw 'Sandbox timed out; no passing result established' }
$reportPath = Join-Path $outputRoot 'Results\clean-test-report.json'
if (-not (Test-Path -LiteralPath $reportPath)) { throw 'Sandbox returned no completed clean-user report' }
$report = Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
if ($report.status -ne 'passed') { throw 'Clean-user offline test failed; preserve guest output' }
@{status='passed';configuration_sha256=(Get-FileHash $configPath -Algorithm SHA256).Hash;
  app_manifest_sha256=(Get-FileHash (Join-Path $inputRoot 'app-manifest.json') -Algorithm SHA256).Hash;
  clean_standard_user_offline_acceptance='passed';independent_human_review='not_performed'} |
  ConvertTo-Json | Set-Content (Join-Path $workRoot 'sandbox-status.json')
