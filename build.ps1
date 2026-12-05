# Builds OCEAN.exe (fast-start onedir build) and puts a shortcut on the Desktop.
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$py   = "$env:USERPROFILE\.ocean-venv\Scripts\python.exe"
$work = "$env:USERPROFILE\.ocean-build"          # outside OneDrive = much faster
$assets = "$root\ocean\assets"
New-Item -ItemType Directory -Force $assets, $work | Out-Null

foreach ($k in "hand","face") {
  $f = "$assets\${k}_landmarker.task"
  if (-not (Test-Path $f)) {
    Invoke-WebRequest "https://storage.googleapis.com/mediapipe-models/${k}_landmarker/${k}_landmarker/float16/latest/${k}_landmarker.task" -OutFile $f
  }
}

$ErrorActionPreference = "Continue"   # PyInstaller logs to stderr; judge by exit code instead
& $py -m PyInstaller --log-level WARN --noconfirm --clean --windowed --name OCEAN `
  --icon "$root\ocean\ui\ocean.ico" `
  --add-data "$root\ocean\ui;ui" --add-data "$assets;assets" `
  --collect-data mediapipe --collect-binaries mediapipe --collect-all vosk --collect-all browser_use --exclude-module torch --exclude-module ultralytics --collect-data gradio_client `
  --hidden-import comtypes.stream --hidden-import pycaw.pycaw --collect-submodules comtypes.gen --collect-all onnxruntime --collect-data pptx --collect-data docx --hidden-import openpyxl --hidden-import pypdf --hidden-import websockets.sync.client --collect-all yt_dlp --hidden-import mcp.client.stdio --hidden-import mcp.client.streamable_http --hidden-import mcp.shared._httpx_utils --collect-submodules mcp_types --collect-submodules httpx2 --hidden-import edge_tts `
  --distpath "$work\dist" --workpath "$work\build" --specpath $work `
  "$root\run_ocean.py"

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }
$ErrorActionPreference = "Stop"
$exe = "$work\dist\OCEAN\OCEAN.exe"
$app = "$env:USERPROFILE\OCEAN-App"
# OCEAN Browser panel: close it like clicking X first, so the owner's logins (cookies) are saved - a force-kill lost them
Get-Process OCEAN -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -eq 'OCEAN Browser' } | ForEach-Object { [void]$_.CloseMainWindow() }
for ($i = 0; $i -lt 40 -and (Get-Process OCEAN -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -eq 'OCEAN Browser' }); $i++) { Start-Sleep -Milliseconds 250 }
Get-Process OCEAN -ErrorAction SilentlyContinue | Stop-Process -Force
for ($i = 0; $i -lt 40 -and (Get-Process OCEAN -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Milliseconds 250 }
for ($try = 0; $try -lt 6; $try++) {
  try { if (Test-Path $app) { Remove-Item $app -Recurse -Force -ErrorAction Stop }; break }
  catch { Start-Sleep 2 }
}
New-Item -ItemType Directory -Force $app | Out-Null; Copy-Item "$work\dist\OCEAN\*" $app -Recurse -Force
$ws = New-Object -ComObject WScript.Shell
$desk = [Environment]::GetFolderPath("Desktop")
$lnk = $ws.CreateShortcut("$desk\OCEAN.lnk")
$lnk.TargetPath = "$app\OCEAN.exe"; $lnk.WorkingDirectory = $app; $lnk.IconLocation = "$app\OCEAN.exe,0"
$lnk.Save()
Write-Output "Built: $app\OCEAN.exe  (shortcut on Desktop)"
