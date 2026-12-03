param(
    [Parameter(Mandatory = $true)][int]$TargetPid,
    [string]$InvokeName,
    [string]$OutputPath
)
# Inspect only the explicitly owned native test window; never activate the desktop.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$condition = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ProcessIdProperty, $TargetPid)
$window = [System.Windows.Automation.AutomationElement]::RootElement.FindFirst(
    [System.Windows.Automation.TreeScope]::Children, $condition)
if ($null -eq $window) { throw 'Owned native window not available to UI Automation' }
$elements = $window.FindAll([System.Windows.Automation.TreeScope]::Subtree,
    [System.Windows.Automation.Condition]::TrueCondition)
$records = @()
$invoked = $false
foreach ($element in $elements) {
    $current = $element.Current
    $rect = $current.BoundingRectangle
    $records += [pscustomobject]@{
        name = $current.Name
        type = $current.ControlType.ProgrammaticName
        enabled = $current.IsEnabled
        offscreen = $current.IsOffscreen
        rect = @($rect.X, $rect.Y, $rect.Width, $rect.Height)
    }
    if ($InvokeName -and $current.Name -eq $InvokeName -and -not $invoked) {
        $pattern = $null
        if ($element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$pattern)) {
            $pattern.Invoke()
            $invoked = $true
        } elseif ($element.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern, [ref]$pattern)) {
            $pattern.Toggle()
            $invoked = $true
        } elseif ($element.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$pattern)) {
            $pattern.Select()
            $invoked = $true
        } else { throw 'The requested element exposes no supported background action pattern' }
    }
}
if ($InvokeName -and -not $invoked) { throw 'Requested accessible element not found' }
$report = [pscustomobject]@{ process_id = $TargetPid; invoked = $invoked; elements = $records }
$json = ConvertTo-Json -InputObject $report -Depth 6
if ($OutputPath) { Set-Content -LiteralPath $OutputPath -Value $json -Encoding utf8 }
$json
