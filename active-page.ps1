param([long]$Window)
$ErrorActionPreference="Stop"
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient
$root=[Windows.Automation.AutomationElement]::FromHandle([IntPtr]$Window)
$process=Get-Process -Id $root.Current.ProcessId -ErrorAction Stop
if ($process.Name -notin 'chrome','msedge','brave','firefox'){throw 'Select a supported browser window first.'}
$type=[Windows.Automation.AutomationElement]::ControlTypeProperty
$doc=$root.FindAll(4,[Windows.Automation.PropertyCondition]::new($type,[Windows.Automation.ControlType]::Document)) | Where-Object {!$_.Current.IsOffscreen} | Select-Object -First 1
if(!$doc){throw 'The active page has no accessible document.'}
$texts=[Collections.Generic.List[string]]::new()
$length=0
foreach($el in $doc.FindAll(4,[Windows.Automation.PropertyCondition]::new($type,[Windows.Automation.ControlType]::Text))){
    if($el.Current.IsOffscreen -or $el.Current.IsPassword){continue}
    $t=$el.Current.Name.Trim()
    if(!$t){continue}
    $parent=$el
    $private=$false
    while($parent -and $parent.Current.ControlType -ne [Windows.Automation.ControlType]::Document){
        if($parent.Current.IsPassword -or $parent.Current.ControlType -eq [Windows.Automation.ControlType]::Edit){$private=$true;break}
        $parent=[Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($parent)
    }
    if(!$private){$texts.Add($t);$length+=$t.Length}
    if($length -gt 9000){break}
}
@{title=$doc.Current.Name;text=($texts -join " ")} | ConvertTo-Json -Compress
