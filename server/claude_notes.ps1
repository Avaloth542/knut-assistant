# Passes on the notifications of the Claude app, and of no other program, as one line of JSON each. Ends with the server.
param([int]$Server)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$listener = [Windows.UI.Notifications.Management.UserNotificationListener, Windows.UI.Notifications.Management, ContentType = WindowsRuntime]::Current
$null = [Windows.UI.Notifications.UserNotification, Windows.UI.Notifications, ContentType = WindowsRuntime]
if ($listener.GetAccessStatus() -ne 'Allowed') { '{"access":"no"}'; exit }  # never asks for it by itself
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0].MakeGenericMethod([System.Collections.Generic.IReadOnlyList[Windows.UI.Notifications.UserNotification]])
$known = $null
while (Get-Process -Id $Server -ErrorAction SilentlyContinue) {
    $task = $asTask.Invoke($null, @($listener.GetNotificationsAsync(1)))
    if ($task.Wait(8000)) {
        $now = @{}
        foreach ($n in $task.Result) {
            $app = ''; try { $app = $n.AppInfo.AppUserModelId } catch { }
            if ($app -notmatch '^Claude_\w+!Claude$') { continue }
            $now[[string]$n.Id] = 1
            if ($null -ne $known -and -not $known.ContainsKey([string]$n.Id)) {
                $lines = @($n.Notification.Visual.GetBinding('ToastGeneric').GetTextElements() | ForEach-Object { $_.Text })
                ConvertTo-Json -Compress @{ id = [string]$n.Id; app = $app; lines = $lines }
            }
        }
        if ($null -ne $known) { foreach ($id in $known.Keys) { if (-not $now.ContainsKey($id)) { ConvertTo-Json -Compress @{ gone = $id } } } }
        $known = $now
    }
    Start-Sleep -Seconds 3
}
