$ErrorActionPreference = 'Stop'
$python = (& py -c "import sys;print(sys.executable)").Trim()
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
if (!(Test-Path -LiteralPath $pythonw)) {throw 'Windows Python GUI runtime missing'}
& $python -c "import pystray, PIL" 2>$null
if ($LASTEXITCODE -ne 0) {
    & $python -m pip install -r (Join-Path $PSScriptRoot 'requirements-buddy.txt')
    if ($LASTEXITCODE -ne 0) {throw 'Could not install desktop dependencies'}
}
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in 'Programs','Startup') {
    $location=[Environment]::GetFolderPath($folder)
    $legacy=Join-Path $location 'Agent Buddy.lnk'
    $link = $shell.CreateShortcut((Join-Path $location 'Pika.lnk'))
    $link.TargetPath = $pythonw
    $link.Arguments = '"' + (Join-Path $PSScriptRoot 'buddy.pyw') + '"'
    if ($folder -eq 'Programs') {$link.Arguments += ' --show'}
    $link.WorkingDirectory = $PSScriptRoot
    $link.Description = 'Floating local video assistant'
    $link.IconLocation = (Join-Path $PSScriptRoot 'assets/pika.ico') + ',0'
    $link.Save()
    if ((Test-Path -LiteralPath $legacy) -and $shell.CreateShortcut($legacy).Arguments.Contains((Join-Path $PSScriptRoot 'buddy.pyw'))) {
        Remove-Item -LiteralPath $legacy
    }
}
Start-Process -FilePath $pythonw -ArgumentList ('"' + (Join-Path $PSScriptRoot 'buddy.pyw') + '"') -WorkingDirectory $PSScriptRoot


