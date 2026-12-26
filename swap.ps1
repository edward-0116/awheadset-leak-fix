# Usage: swap.ps1 patched | original
param([ValidateSet('patched','original')][string]$Which = 'original')
$dir = $PSScriptRoot
$target = 'C:\Windows\System32\AWHeadsetService.exe'
$log = "$dir\swap.log"
function Write-Log($m) { "{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $m | Tee-Object -FilePath $log -Append }
function Get-Copies { Get-CimInstance Win32_Process -Filter "Name='AWHeadsetService.exe'" | Where-Object { -not $_.ExecutablePath -or $_.ExecutablePath -eq $target } }
function Get-ServicePid { (Get-CimInstance Win32_Service -Filter "Name='AWHeadsetService'").ProcessId }
function Install-Exe($src) {
    Stop-Service AWHeadsetService -Force -ErrorAction Stop
    # On stop the service can leave many copies of itself running, which lock the file.
    $copied = $false
    for ($i = 0; $i -lt 180 -and -not $copied; $i++) {
        Start-Sleep 1
        $left = @(Get-Copies)
        if ($i -ge 5 -and $left.Count) {
            Write-Log "Ending $($left.Count) leftover copies"
            $left | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
            Start-Sleep 2
        }
        try { Copy-Item $src $target -Force -ErrorAction Stop; $copied = $true } catch { }
    }
    if (-not $copied) { throw 'The file stayed locked.' }
    Start-Service AWHeadsetService -ErrorAction Stop
}
function Test-Stable {
    Start-Sleep 3
    $first = Get-ServicePid
    Start-Sleep 30
    return ($first -and $first -eq (Get-ServicePid))
}
try {
    if (-not (Test-Path "$dir\AWHeadsetService.original.exe")) { throw 'Backup of the original is missing.' }
    Write-Log "Installing $Which"
    Install-Exe "$dir\AWHeadsetService.$Which.exe"
    if (-not (Test-Stable)) { throw 'Service did not stay running.' }
    Write-Log "OK: $Which version is running"
} catch {
    Write-Log "FAILED: $_"
    if ($Which -ne 'original') {
        try { Install-Exe "$dir\AWHeadsetService.original.exe"; Write-Log 'Rolled back to original' }
        catch { Write-Log "ROLLBACK FAILED: $_" }
    }
}
