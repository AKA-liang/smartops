# Milvus Sync Watchdog - check every 30min, restart if dead
$logFile = "C:\liangtao\opencode\Yewu\langgraph-service\sync_log_4.txt"
$workDir = "C:\liangtao\opencode\Yewu\langgraph-service"
$python = "$workDir\.venv\Scripts\python.exe"
$script = "scripts/sync_online.py 20"

while ($true) {
    Start-Sleep -Seconds 1800  # 30 min
    
    # Check if log has been updated in last 5 min
    if (Test-Path $logFile) {
        $lastWrite = (Get-Item $logFile).LastWriteTime
        $age = (Get-Date) - $lastWrite
        if ($age.TotalMinutes -lt 5) {
            Write-Host "$(Get-Date) - OK, last update $age minutes ago"
            continue
        }
    }
    
    # Check for running sync process
    $syncProcs = Get-Process python* | Where-Object { $_.Id -ne (Get-Content "$workDir\server_pid.txt" -ErrorAction SilentlyContinue) }
    # Filter by checking command line
    $running = $false
    foreach ($p in $syncProcs) {
        try { $cmd = (Get-WmiObject Win32_Process -Filter "ProcessId=$($p.Id)").CommandLine; if ($cmd -like "*sync_online*") { $running = $true } } catch {}
    }
    
    if (-not $running) {
        Write-Host "$(Get-Date) - DEAD, restarting..."
        $ts = Get-Date -Format "yyyyMMdd_HHmmss"
        Start-Process -WindowStyle Hidden -FilePath $python -ArgumentList $script `
            -RedirectStandardOutput "sync_log_$ts.txt" -RedirectStandardError "sync_err_$ts.txt" `
            -WorkingDirectory $workDir
    }
}
