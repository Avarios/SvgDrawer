$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

if (-not (Test-Path '.\.venv\Scripts\python.exe')) {
    Write-Host 'Erstelle Python-Umgebung ...'
    & python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python-Umgebung konnte nicht erstellt werden. Python 3.10 oder neuer muss installiert sein.' }
}

& .\.venv\Scripts\python.exe -c 'import PIL, ezdxf, vtracer, PyInstaller' 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installiere Projektabhaengigkeiten und PyInstaller ...'
    & .\.venv\Scripts\python.exe -m pip install -e . pyinstaller
    if ($LASTEXITCODE -ne 0) { throw 'Abhaengigkeiten konnten nicht installiert werden.' }
}

Write-Host 'Erstelle Windows-Programm ...'
New-Item -ItemType Directory -Force -Path '.\.build' | Out-Null
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onedir --name SvgDrawer --workpath .build --specpath .build --collect-all ezdxf --collect-all vtracer gui_launcher.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }

# ODA is optional. Its files stay in a separate directory next to the executable.
if (Test-Path .\.oda\ODAFileConverter.exe) {
    $target = Join-Path $PSScriptRoot 'dist\SvgDrawer\.oda'
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Get-ChildItem .\.oda -Force | Where-Object { $_.Extension -ne '.msi' } | Copy-Item -Destination $target -Recurse -Force
}
Write-Host 'Pruefe das erstellte Programm ...'
$exe = Join-Path $PSScriptRoot 'dist\SvgDrawer\SvgDrawer.exe'
$check = Start-Process -FilePath $exe -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru
if ($check.ExitCode -ne 0) { throw "EXE-Selbsttest fehlgeschlagen (Exitcode $($check.ExitCode))." }
Write-Host 'Fertig: dist\SvgDrawer\SvgDrawer.exe'
