$ErrorActionPreference = 'Stop'
# This script is launched ONLY inside the newly created disposable Sandbox.
# Refuse accidental invocation on the maintainer's host.
if ($env:USERNAME -ne 'WDAGUtilityAccount' -or -not (Test-Path 'C:\IDSovInput\app-manifest.json')) {
    throw 'Expected the disposable Windows Sandbox guest and read-only candidate mapping'
}
try {
    New-Item -ItemType Directory 'C:\IDSovW1' | Out-Null
    Copy-Item -LiteralPath 'C:\IDSovInput' -Destination 'C:\IDSovW1\Candidate' -Recurse
    Copy-Item -LiteralPath 'C:\IDSovHarness\test_clean_windows.ps1' -Destination 'C:\IDSovW1\test.ps1'
    $password = [guid]::NewGuid().ToString('N') + 'aA!7'
    $secure = ConvertTo-SecureString $password -AsPlainText -Force
    $user = New-LocalUser -Name 'IDSovPilot' -Password $secure -AccountNeverExpires
    $usersGroup = Get-LocalGroup -SID 'S-1-5-32-545'
    Add-LocalGroupMember -Group $usersGroup -Member $user
    New-Item -ItemType Directory 'C:\IDSovW1\UserWork' | Out-Null
    & icacls.exe 'C:\IDSovW1\UserWork' /grant 'IDSovPilot:(OI)(CI)M' | Out-Null
    if ($LASTEXITCODE) { throw 'Guest test-folder provisioning failed' }
    $credential = [PSCredential]::new('.\IDSovPilot', $secure)
    $process = Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
      -Credential $credential -LoadUserProfile -WindowStyle Hidden -Wait -PassThru `
      -ArgumentList '-NoProfile','-File','C:\IDSovW1\test.ps1','-AppRoot','C:\IDSovW1\Candidate','-ResultRoot','C:\IDSovW1\UserWork\Results'
    Copy-Item -LiteralPath 'C:\IDSovW1\UserWork\Results' -Destination 'C:\IDSovOutput\Results' -Recurse
    @{exit_code=$process.ExitCode} | ConvertTo-Json | Set-Content 'C:\IDSovOutput\guest-exit.json'
} catch {
    @{status='failed';error=$_.Exception.Message;independent_human_review='not_performed'} |
      ConvertTo-Json | Set-Content 'C:\IDSovOutput\guest-failure.json'
} finally {
    # Only the disposable guest is shut down; no host adapters/accounts are changed.
    & "$env:SystemRoot\System32\shutdown.exe" /s /t 0
}
