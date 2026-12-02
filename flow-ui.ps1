param([string]$Action='Inspect', [string]$Label)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient
$root=[Windows.Automation.AutomationElement]::RootElement
$all=[Windows.Automation.Condition]::TrueCondition
function Get-Page {
    $windows=@($root.FindAll(2,$all) | Where-Object {$_.Current.Name -like 'Google Flow*Google Chrome'})
    $pages=@($(foreach($window in $windows) {
        $profile=$window.FindAll(4,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::ClassNameProperty,'BrowserRootView')) | Where-Object {$_.Current.Name -like '* (Your Chrome)'}
        if($profile) {
            $window.FindFirst(4,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::ControlTypeProperty,[Windows.Automation.ControlType]::Document))
        }
    }) | Where-Object {$_})
    if($pages.Count -ne 1){ throw 'Expected one visible Google Flow page in Your Chrome' }
    $pages[0]
}
function Get-Control($name) {
    $page=Get-Page
    $matches=@($page.FindAll(4,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,$name)) | Where-Object {$_.Current.IsEnabled -and !$_.Current.IsOffscreen -and $_.Current.ControlType.ProgrammaticName -match 'Button|Hyperlink|RadioButton|ListItem|MenuItem|TabItem'})
    if($matches.Count -ne 1){throw "Expected one enabled visible control named '$name', found $($matches.Count)"}
    $matches[0]
}
if($Action -eq 'Inspect'){
    (Get-Page).FindAll(4,$all) | Where-Object {$_.Current.Name -and !$_.Current.IsOffscreen} | ForEach-Object {$_.Current.ControlType.ProgrammaticName+' '+$_.Current.Name}
} elseif($Action -eq 'Select'){
    $control=Get-Control $Label
    if($control.Current.ControlType -eq [Windows.Automation.ControlType]::RadioButton){
        $selection=$control.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern)
        $selection.Select()
        $limit=[DateTime]::UtcNow.AddSeconds(5)
        while(!((Get-Control $Label).GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected)){
            if([DateTime]::UtcNow -gt $limit){throw "Selection was not applied: $Label"}
        }
    }else{$control.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()}
}



elseif($Action -eq 'Project'){
    $page=Get-Page
    $walker=[Windows.Automation.TreeWalker]::ControlViewWalker
    $node=$page
    while($node -and $node.Current.ClassName -ne 'BrowserRootView'){$node=$walker.GetParent($node)}
    if(!$node){throw 'Cannot identify active Chrome address'}
    $address=$node.FindFirst(4,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,'Address and search bar'))
    $address.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
}
elseif($Action -eq 'Fill'){
    $page=Get-Page
    $editor=$page.FindFirst(4,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,'What do you want to create?'))
    $value=$editor.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern)
    if($value.Current.Value.Trim()){throw 'Composer already contains a draft'}
    $prompt=[IO.File]::ReadAllText($Label)
    $value.SetValue($prompt)
    if($value.Current.Value.Trim() -ne $prompt.Trim()){throw 'Prompt text readback failed'}
}
elseif($Action -in 'Cards','More'){
    $page=Get-Page
    $cards=@($page.FindAll(4,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,'Generated video')) | Where-Object {$_.Current.ControlType -eq [Windows.Automation.ControlType]::Group})
    $walker=[Windows.Automation.TreeWalker]::ControlViewWalker
    $items=@(foreach($card in $cards){
        $parent=$walker.GetParent($card)
        if(!$parent.Current.Name){throw 'Generated video lacks a named media tile'}
        [pscustomobject]@{Title=$parent.Current.Name;Tile=$parent}
    })
    if($Action -eq 'Cards'){ConvertTo-Json -Compress -InputObject @($items | ForEach-Object {$_.Title})}
    else{
        $selected=@($items | Where-Object Title -ceq $Label)
        if($selected.Count -ne 1){throw 'Cannot uniquely identify the generated tile'}
        $tile=$selected[0].Tile
        $scroll=$null
        if($tile.TryGetCurrentPattern([Windows.Automation.ScrollItemPattern]::Pattern,[ref]$scroll)){$scroll.ScrollIntoView()}
        Add-Type -AssemblyName System.Windows.Forms
        $rect=$tile.Current.BoundingRectangle
        [Windows.Forms.Cursor]::Position=[Drawing.Point]::new([int]($rect.X+$rect.Width/2),[int]($rect.Y+$rect.Height/2))
        $until=[DateTime]::UtcNow.AddSeconds(4)
        do {
            $buttons=@($tile.FindAll(4,$all) | Where-Object {$_.Current.Name -in 'More','More options' -and $_.Current.ControlType -eq [Windows.Automation.ControlType]::Button -and !$_.Current.IsOffscreen})
            if($buttons.Count -eq 1){$buttons[0].GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke();return}
        }while([DateTime]::UtcNow -lt $until)
        throw 'More was not found on the selected tile'
    }
}

