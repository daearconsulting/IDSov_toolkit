param([Parameter(Mandatory=$true)][string]$AppRoot,
      [Parameter(Mandatory=$true)][string]$ResultRoot)
$ErrorActionPreference = 'Stop'
# Run only in an externally provisioned disposable clean Windows test guest.
# This script does not create accounts or change host network/security settings.
if (Test-Path -LiteralPath $ResultRoot) { throw 'Use a new result directory' }
New-Item -ItemType Directory -Path $ResultRoot | Out-Null
$report = [ordered]@{schema_version='idsov-clean-windows-test-v1'; status='failed';
  independent_human_review='not_performed'; clean_standard_user_offline_acceptance='not_passed'}
try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    if (@($identity.Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' }).Count) {
        throw 'A standard user is required; filtered administrator tokens are insufficient'
    }
    $up = @([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() |
      Where-Object { $_.NetworkInterfaceType -ne 'Loopback' -and $_.OperationalStatus -eq 'Up' })
    if ($up.Count) { throw 'External network interfaces must be disabled by the test environment' }
    $installed = @('HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
      'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
      'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*') |
      ForEach-Object { Get-ItemProperty $_ -ErrorAction SilentlyContinue } |
      Where-Object { $_.DisplayName -match 'Python|Anaconda|Miniconda|ArcGIS|^Git ' }
    if (@($installed).Count) { throw 'Clean guest contains external development/GIS software' }
    foreach ($name in @('python.exe','py.exe','conda.exe','git.exe')) {
        $found = Get-Command $name -ErrorAction SilentlyContinue
        if ($found -and $found.Source -notlike '*\Microsoft\WindowsApps\*') {
            throw "External runtime/tool found: $name"
        }
    }
    $env:PATH = "$env:SystemRoot\System32"
    $env:PYTHONHOME = Join-Path $ResultRoot 'missing-python'
    $env:PYTHONPATH = Join-Path $ResultRoot 'missing-site-packages'
    $env:IDSOV_CONFIG = Join-Path $ResultRoot 'not-a-working-nation.yaml'
    $records = @()
    foreach ($number in 1,2) {
        $label = 'Application copy ' + $number + ' ' + [char]0x00e9 + [char]0x57ce
        $copy = Join-Path $ResultRoot $label
        Copy-Item -LiteralPath $AppRoot -Destination $copy -Recurse
        $exe = Join-Path $copy 'idsov-engine.exe'
        function Invoke-Engine([string[]]$EngineArgs, [string]$Tag) {
            $outFile = Join-Path $ResultRoot ($Tag + '-stdout.json')
            $errFile = Join-Path $ResultRoot ($Tag + '-stderr.log')
            $quoted = ($EngineArgs | ForEach-Object { '"' + $_ + '"' }) -join ' '
            $child = Start-Process -FilePath $exe -ArgumentList $quoted -WindowStyle Hidden `
              -RedirectStandardOutput $outFile -RedirectStandardError $errFile -PassThru
            if (-not $child.WaitForExit(300000)) { throw 'Engine timed out; preserve evidence' }
            $child.Refresh()
            return @{ExitCode=$child.ExitCode; Text=(Get-Content -LiteralPath $outFile -Raw)}
        }
        $watch = [Diagnostics.Stopwatch]::StartNew()
        $info = Invoke-Engine @('runtime-info') "runtime-$number"
        if ($info.ExitCode) { throw 'Packaged runtime could not start' }
        $runtime = $info.Text | ConvertFrom-Json
        if (-not $runtime.frozen -or -not $runtime.token.standard_user -or $runtime.python -ne '3.12.12') {
            throw 'Bundled runtime or standard-user evidence failed'
        }
        $cold = $watch.Elapsed.TotalSeconds
        $workspace = Join-Path $ResultRoot "exercise-$number"
        $output = Invoke-Engine @('proof','--workspace',$workspace,'--simulate') "proof-$number"
        if ($output.ExitCode) { throw 'Synthetic proof failed in clean guest' }
        $proof = $output.Text | ConvertFrom-Json
        if ($proof.status -ne 'passed' -or $proof.independent_human_review -ne 'not_performed') {
            throw 'Invalid proof result'
        }
        $denied = Join-Path $ResultRoot "without-consent-$number"
        $guard = Invoke-Engine @('guided-demo','--workspace',$denied) "denied-$number"
        if ($guard.ExitCode -eq 0 -or (Test-Path -LiteralPath $denied)) { throw 'Simulation guard failed' }
        $records += @{runtime=$runtime; cold_start_seconds=$cold; proof=$proof}
    }
    $fixture = Join-Path $copy 'demo\examples\data\synthetic_pdsi.csv'
    [IO.File]::AppendAllText($fixture, 'changed')
    $tamper = Join-Path $ResultRoot 'tamper-denied'
    $altered = Invoke-Engine @('proof','--workspace',$tamper,'--simulate') 'tamper'
    if ($altered.ExitCode -eq 0 -or (Test-Path -LiteralPath $tamper)) { throw 'Tampered assets accepted' }
    $report.status = 'passed'
    $report.clean_standard_user_offline_acceptance = 'passed'
    $report.standard_user = $true
    $report.active_external_interfaces = 0
    $report.external_runtime_or_GIS_detected = $false
    $report.windows = [Environment]::OSVersion.Version.ToString()
    $report.locations = $records
} catch {
    $report.error = $_.Exception.Message
} finally {
    $report | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath (Join-Path $ResultRoot 'clean-test-report.json') -Encoding UTF8
}
if ($report.status -ne 'passed') { exit 1 }
