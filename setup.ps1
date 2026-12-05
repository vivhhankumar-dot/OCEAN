# OCEAN one-time setup (run from the repo folder in PowerShell):
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1          # run from source
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1 -Build   # also build OCEAN.exe + Desktop shortcut
param([switch]$Build, [switch]$WithFFmpeg)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$venv = "$env:USERPROFILE\.ocean-venv"

function Step($t) { Write-Host "`n==> $t" -ForegroundColor Cyan }

Step "Checking Python 3.12"
$py = $null
try { $py = (& py -3.12 -c "import sys;print(sys.executable)") 2>$null } catch {}
if (-not $py) {
  Write-Host "Python 3.12 not found. Installing it with winget (one time)..." -ForegroundColor Yellow
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  $py = (& py -3.12 -c "import sys;print(sys.executable)")
}
Write-Host "Python: $py"

Step "Creating the virtual environment in $venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) { & $py -m venv $venv }
$vpy = "$venv\Scripts\python.exe"
& $vpy -m pip install --upgrade pip --quiet

Step "Installing OCEAN's libraries (5-10 min the first time)"
$req = if ($Build) { "$root\requirements-build.txt" } else { "$root\requirements.txt" }
& $vpy -m pip install -r $req
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

Step "Downloading the free on-device vision models (MediaPipe)"
$assets = "$root\ocean\assets"; New-Item -ItemType Directory -Force $assets | Out-Null
foreach ($k in "hand", "face") {
  $f = "$assets\${k}_landmarker.task"
  if (-not (Test-Path $f)) {
    Invoke-WebRequest "https://storage.googleapis.com/mediapipe-models/${k}_landmarker/${k}_landmarker/float16/latest/${k}_landmarker.task" -OutFile $f
  }
}

if ($WithFFmpeg) {
  Step "Installing FFmpeg (video studio, screen recording)"
  winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
}

if ($Build) {
  Step "Building OCEAN.exe (5-10 min)"
  & "$root\build.ps1"
} else {
  Write-Host "`nDone. Start OCEAN with:" -ForegroundColor Green
  Write-Host "  $vpy `"$root\run_ocean.py`""
}
Write-Host "On first start OCEAN asks for your free Gemini API key (https://aistudio.google.com/apikey)." -ForegroundColor Green
