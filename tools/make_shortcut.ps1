# Builds bin\KeyboardHitboxFixer.exe, then makes "Keyboard Hitbox Fixer" shortcuts on the Desktop and in the Start Menu.
# Rerun after upgrading Python.
$root = Split-Path -Parent $PSScriptRoot
$py = (Get-Command python.exe -ErrorAction Stop).Source
& $py (Join-Path $root 'tools\build_exe.py')
$exe = Join-Path $root 'bin\KeyboardHitboxFixer.exe'
if (-not (Test-Path $exe)) { $exe = (Get-Command pythonw.exe -ErrorAction Stop).Source }
$ws = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
    $lnk = $ws.CreateShortcut((Join-Path $dir 'Keyboard Hitbox Fixer.lnk'))
    $lnk.TargetPath = $exe
    $lnk.Arguments = '"' + (Join-Path $root 'Keyboard Hitbox Fixer.pyw') + '"'
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation = "$exe,0"
    $lnk.Description = 'Keyboard Hitbox Fixer'
    $lnk.Save()
    Write-Output "Shortcut: $($lnk.FullName)"
}
