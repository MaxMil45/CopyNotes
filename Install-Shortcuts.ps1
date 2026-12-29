# Install for the signed-in user without requiring administrator access.
$ErrorActionPreference = 'Stop'
$python = (Get-Command pythonw.exe).Source
$app = Join-Path $PSScriptRoot 'copynotes.pyw'
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in 'Desktop', 'Startup') {
    $path = Join-Path ([Environment]::GetFolderPath($folder)) 'CopyNotes.lnk'
    $link = $shell.CreateShortcut($path)
    if ((Test-Path -LiteralPath $path) -and !$link.Arguments.Contains($app)) {
        throw "A different shortcut already exists at $path"
    }
    $link.TargetPath = $python
    $link.WorkingDirectory = $PSScriptRoot
    $link.Arguments = '"' + $app + '"'
    $link.Description = 'Open CopyNotes clipboard history'
    $link.WindowStyle = 1
    if ($folder -eq 'Startup') {
        $link.Arguments += ' --minimised'
        $link.WindowStyle = 7
        $link.Description = 'Start CopyNotes minimised at sign-in'
    }
    $link.IconLocation = "$env:SystemRoot\System32\notepad.exe,0"
    $link.Save()
    Write-Output $path
}
