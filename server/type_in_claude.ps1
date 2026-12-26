# Opens a chat in the Claude app and, if there is text, writes it into the chat's text field and sends it.
# Reads one JSON object: link, title, text, send. Prints "ok" or the reason why not (see chats.py).
# It only ever uses the text field: Enter is pressed when that field has the focus and holds exactly this text.
$ErrorActionPreference = 'Stop'
$job = [Console]::In.ReadToEnd() | ConvertFrom-Json
if ($job.link -notmatch '^claude://(claude\.ai/epitaxy/local_[0-9a-f-]{36}$|code/new$)') { 'bad link'; exit }
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms
Add-Type -Namespace Desk -Name Win -MemberDefinition '[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow(); [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h); [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n); [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);'
$AE = [Windows.Automation.AutomationElement]
if (Get-Process LogonUI -ErrorAction SilentlyContinue) { 'locked'; exit }

function Get-App { Get-Process claude -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -match 'Claude$' } | Select-Object -First 1 }
function Get-Field($window) {
    $edit = New-Object Windows.Automation.PropertyCondition($AE::ControlTypeProperty, [Windows.Automation.ControlType]::Edit)
    foreach ($e in $window.FindAll('Descendants', $edit)) { if ($e.Current.ClassName -match 'ProseMirror' -and $e.Current.IsEnabled) { return $e } }
}
function Get-Text($field) { ($field.GetCurrentPattern([Windows.Automation.TextPattern]::Pattern).DocumentRange.GetText(-1) -replace '[\s\u200b\ufeff\ufffc]+', ' ').Trim() }
function Wait-For($seconds, [scriptblock]$test) {
    $end = (Get-Date).AddSeconds($seconds)
    do { $r = & $test; if ($r) { return $r }; Start-Sleep -Milliseconds 250 } while ((Get-Date) -lt $end)
}

Start-Process $job.link
$app = Wait-For 15 { Get-App }
if (-not $app) { 'no window'; exit }
if ($job.title) { if (-not (Wait-For 10 { (Get-App).MainWindowTitle -match ("^" + [regex]::Escape($job.title) + " [-\u2013\u2014] Claude$") })) { 'other chat'; exit } }
else { if (-not (Wait-For 10 { (Get-App).MainWindowTitle -eq 'Claude' })) { 'other chat'; exit } }
$h = (Get-App).MainWindowHandle
if ([Desk.Win]::IsIconic($h)) { [void][Desk.Win]::ShowWindow($h, 9) }
[void][Desk.Win]::SetForegroundWindow($h)
if (-not $job.text) { 'ok'; exit }

$window = $AE::FromHandle($h)
$field = Wait-For 8 { Get-Field $window }
if (-not $field) { 'no field'; exit }
Start-Sleep -Milliseconds 400
$hint = $field.Current.HelpText
$there = Get-Text $field
if ($env:DESK_DEBUG) { [Console]::Error.WriteLine("field: '$there' hint: '$hint'") }
if ($there -and $true) { 'draft'; exit }

$want = ($job.text -replace '\s+', ' ').Trim()
$old = [Windows.Forms.Clipboard]::GetDataObject()
$keep = New-Object Windows.Forms.DataObject
foreach ($f in $old.GetFormats($false)) { try { $keep.SetData($f, $old.GetData($f, $false)) } catch { } }
function Test-Focus { $f = $AE::FocusedElement; [Desk.Win]::GetForegroundWindow() -eq $h -and $f -and [Windows.Automation.Automation]::Compare($f, $field) }
try {
    $field.SetFocus()
    if (-not (Wait-For 3 { Test-Focus })) { 'focus'; exit }
    [Windows.Forms.Clipboard]::SetText($job.text)
    [Windows.Forms.SendKeys]::SendWait('^v')
    if (-not (Wait-For 4 { (Get-Text $field) -eq $want })) { 'not typed'; exit }
} finally { Start-Sleep -Milliseconds 200; if ($old.GetFormats($false).Count) { [Windows.Forms.Clipboard]::SetDataObject($keep, $true) } else { [Windows.Forms.Clipboard]::Clear() } }
if (-not $job.send) { 'ok'; exit }
if (-not (Test-Focus)) { 'not sent'; exit }
[Windows.Forms.SendKeys]::SendWait('{ENTER}')
if (Wait-For 6 { $f = Get-Field $window; -not $f -or (Get-Text $f) -ne $want }) { 'ok' } else { 'not sent' }
