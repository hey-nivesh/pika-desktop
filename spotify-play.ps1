# Invoke only a collection playback control on the exact Spotify tab.
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient
$ae=[Windows.Automation.AutomationElement]
$all=[Windows.Automation.Condition]::TrueCondition
$type=$ae::ControlTypeProperty
$buttons=[Windows.Automation.PropertyCondition]::new($type,[Windows.Automation.ControlType]::Button)
$docs=[Windows.Automation.PropertyCondition]::new($type,[Windows.Automation.ControlType]::Document)
$address=[Windows.Automation.PropertyCondition]::new($ae::NameProperty,'Address and search bar')
$deadline=[DateTime]::UtcNow.AddSeconds(15)
do {
    foreach($window in $ae::RootElement.FindAll(2,$all)){
        if($window.Current.Name -notlike '*Brave*'){continue}
        if((Get-Process -Id $window.Current.ProcessId -ErrorAction SilentlyContinue).ProcessName -ne 'brave'){continue}
        $bar=$window.FindFirst(4,$address)
        if(!$bar){continue}
        $url=$bar.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
        if($url -notmatch '^(https://)?open\.spotify\.com/collection/tracks/?([?#].*)?$'){continue}
        $doc=$window.FindFirst(4,$docs)
        if(!$doc){continue}
        $controls=@($doc.FindAll(4,$buttons) | Where-Object {$_.Current.IsEnabled -and !$_.Current.IsOffscreen})
        if($controls | Where-Object {$_.Current.Name -match '^Pause (Liked Songs|playlist Liked Songs)$'}){
            'Your Liked Songs are playing.';exit 0
        }
        $play=@($controls | Where-Object {$_.Current.Name -match '^Play (Liked Songs|playlist Liked Songs)$'})
        if($play.Count -eq 1){
            $play[0].GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
            'Requested playback for your Liked Songs.';exit 0
        }
    }
    Start-Sleep -Milliseconds 450
}while([DateTime]::UtcNow -lt $deadline)
'Liked Songs opened in Brave. Sign in or press Play in Spotify.'
