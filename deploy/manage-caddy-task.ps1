[CmdletBinding()]
param(
    [ValidateSet("Install", "Start", "Stop", "Status", "Uninstall")]
    [string]$Action = "Install"
)

$ErrorActionPreference = "Stop"
$TaskName = "BookHub Caddy"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Launcher = Join-Path $PSScriptRoot "start-caddy.ps1"
$LogFile = Join-Path $PSScriptRoot "logs\caddy-task.log"

function Assert-Administrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw "Hay mo PowerShell bang Run as Administrator de quan ly scheduled task."
    }
}

function Get-BookHubTask {
    return Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
}

switch ($Action) {
    "Status" {
        $task = Get-BookHubTask
        if (-not $task) {
            Write-Host "Task '$TaskName' chua duoc cai dat."
            return
        }
        $info = Get-ScheduledTaskInfo -TaskName $TaskName
        [pscustomobject]@{
            TaskName = $TaskName
            State = $task.State
            LastRunTime = $info.LastRunTime
            LastTaskResult = $info.LastTaskResult
            LogFile = $LogFile
        }
        return
    }

    "Install" {
        Assert-Administrator

        $caddyCommand = Get-Command caddy -CommandType Application -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if (-not $caddyCommand) {
            throw "Khong tim thay caddy.exe trong PATH cua PowerShell hien tai."
        }
        $caddyExecutable = (Resolve-Path -LiteralPath $caddyCommand.Source).Path

        # Validate the domain, built assets, and Caddyfile before registering anything.
        & $Launcher -ValidateOnly -CaddyPath $caddyExecutable

        $powerShellExe = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
        if (-not (Test-Path -LiteralPath $powerShellExe -PathType Leaf)) {
            throw "Khong tim thay Windows PowerShell: $powerShellExe"
        }

        $arguments = '-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -CaddyPath "{1}" -LogFile "{2}"' -f $Launcher, $caddyExecutable, $LogFile
        $taskAction = New-ScheduledTaskAction -Execute $powerShellExe -Argument $arguments -WorkingDirectory $ProjectRoot
        $trigger = New-ScheduledTaskTrigger -AtStartup -RandomDelay (New-TimeSpan -Seconds 30)
        $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
        $principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest

        Register-ScheduledTask -TaskName $TaskName -Action $taskAction -Trigger $trigger -Settings $settings -Principal $principal -Description "Starts the BookHub Caddy HTTPS reverse proxy at Windows startup." -Force | Out-Null

        Start-ScheduledTask -TaskName $TaskName
        Write-Host "Da cai scheduled task '$TaskName' va yeu cau khoi dong Caddy."
        Write-Host "Kiem tra: .\deploy\manage-caddy-task.ps1 -Action Status"
        Write-Host "Log: $LogFile"
        Write-Host "Task chay duoi tai khoan SYSTEM; hay giu repository va cac ban build o dia cuc bo ma SYSTEM doc duoc."
        return
    }

    "Start" {
        Assert-Administrator
        if (-not (Get-BookHubTask)) {
            throw "Task '$TaskName' chua duoc cai dat. Hay chay -Action Install truoc."
        }
        Start-ScheduledTask -TaskName $TaskName
        Write-Host "Da gui yeu cau start '$TaskName'."
        return
    }

    "Stop" {
        Assert-Administrator
        if (Get-BookHubTask) {
            Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
            Write-Host "Da gui yeu cau stop '$TaskName'."
        }
        else {
            Write-Host "Task '$TaskName' chua duoc cai dat."
        }
        return
    }

    "Uninstall" {
        Assert-Administrator
        if (Get-BookHubTask) {
            Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
            Write-Host "Da go bo scheduled task '$TaskName'."
        }
        else {
            Write-Host "Task '$TaskName' chua duoc cai dat."
        }
        return
    }
}
