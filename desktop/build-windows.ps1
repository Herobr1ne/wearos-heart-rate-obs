# Builds desktop\dist\HR_Bridge-windows-x64.exe (a single .exe, no installer)
# and verifies it with a smoke test afterwards.
#
# Needs nothing preinstalled: uv is downloaded and fetches Python by itself.
# Tools are kept in %ProgramData%\hr-bridge-ci and reused between runs.
# Deliberately NOT in %LOCALAPPDATA%: when a CI runner runs as SYSTEM, that
# path points into system32.
#
# Locally: powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # makes Invoke-WebRequest many times faster

$here  = Split-Path -Parent $MyInvocation.MyCommand.Path
$tools = Join-Path $env:ProgramData "hr-bridge-ci"
$venv  = Join-Path $here ".venv-win"
$dist  = Join-Path $here "dist"
$work  = Join-Path $here "build-win"
$name  = "HR_Bridge-windows-x64"

function Check($what) {
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" }
}

New-Item -ItemType Directory -Force -Path $tools | Out-Null
$env:UV_CACHE_DIR          = Join-Path $tools "uv-cache"
$env:UV_PYTHON_INSTALL_DIR = Join-Path $tools "python"

# ------------------------------------------------------------------ uv
$uv = Join-Path $tools "uv.exe"
if (-not (Test-Path $uv)) {
    Write-Host "==> downloading uv"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $zip = Join-Path $tools "uv.zip"
    Invoke-WebRequest -UseBasicParsing -OutFile $zip `
        -Uri "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"
    Expand-Archive -Force $zip $tools
    Remove-Item $zip
}
& $uv --version; Check "uv"

# ------------------------------------------------------------------ Python + packages
Write-Host "==> Python environment"
if (Test-Path $venv) { Remove-Item -Recurse -Force $venv }
& $uv venv --python 3.13 $venv; Check "uv venv"
$py = Join-Path $venv "Scripts\python.exe"
& $uv pip install --python $py pyside6-essentials pyinstaller; Check "uv pip install"

# ------------------------------------------------------------------ PyInstaller
Write-Host "==> PyInstaller"
foreach ($d in @($dist, $work)) { if (Test-Path $d) { Remove-Item -Recurse -Force $d } }
& $py -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name $name `
    --icon (Join-Path $here "hr-bridge.ico") `
    --add-data "$(Join-Path $here 'overlay.html');." `
    --add-data "$(Join-Path $here 'hr-bridge.png');." `
    --distpath $dist --workpath $work --specpath $work `
    --exclude-module tkinter `
    (Join-Path $here "hr_bridge_app.py")
Check "PyInstaller"

$exe = Join-Path $dist "$name.exe"
if (-not (Test-Path $exe)) { throw "$exe was not created" }
"{0}  {1:N1} MB" -f (Split-Path $exe -Leaf), ((Get-Item $exe).Length / 1MB) | Write-Host

# ------------------------------------------------------------------ Smoke test
# Starts the .exe headless, sends a value like the watch does and reads it
# back through the OBS endpoint and the text file.
Write-Host "==> smoke test"
$env:QT_QPA_PLATFORM = "offscreen"
$env:APPDATA = Join-Path $work "appdata"
New-Item -ItemType Directory -Force -Path $env:APPDATA | Out-Null
$proc = Start-Process -FilePath $exe -PassThru
try {
    $ok = $false
    for ($i = 0; $i -lt 30 -and -not $ok; $i++) {
        Start-Sleep -Seconds 1
        $udp = New-Object System.Net.Sockets.UdpClient
        $bytes = [Text.Encoding]::UTF8.GetBytes('{"bpm":77,"acc":3,"seq":1,"age":0.1}')
        [void]$udp.Send($bytes, $bytes.Length, "127.0.0.1", 5555)
        $udp.Close()
        try {
            $r = Invoke-RestMethod -UseBasicParsing -TimeoutSec 2 -Uri "http://127.0.0.1:8765/hr"
            if ($r.live -and $r.bpm -eq 77) { $ok = $true }
        } catch { }
    }
    if (-not $ok) { throw "smoke test: app did not return the test value" }
    Start-Sleep -Milliseconds 800   # the app writes the file every 250 ms
    $txt = (Get-Content (Join-Path $env:APPDATA "hr-bridge\heartrate.txt") -Raw).Trim()
    if ($txt -ne "77") { throw "smoke test: heartrate.txt contains '$txt' instead of 77" }

    # "phone" mode: one JSON line over TCP
    $tcp = New-Object System.Net.Sockets.TcpClient("127.0.0.1", 5555)
    $line = [Text.Encoding]::UTF8.GetBytes('{"bpm":88,"acc":3,"seq":2,"age":0.1,"via":"phone"}' + "`n")
    $tcp.GetStream().Write($line, 0, $line.Length)
    Start-Sleep -Milliseconds 800
    $r = Invoke-RestMethod -UseBasicParsing -TimeoutSec 2 -Uri "http://127.0.0.1:8765/hr"
    $tcp.Close()
    if (-not ($r.live -and $r.bpm -eq 88 -and $r.transport -eq "TCP")) {
        throw "smoke test TCP: expected bpm 88 via TCP, got: $($r | ConvertTo-Json -Compress)"
    }
    Write-Host "smoke test TCP ok: bpm 88, transport TCP"
    Write-Host "smoke test UDP ok: /hr live, bpm 77, heartrate.txt = $txt"
} finally {
    # --onefile starts a bootloader and the actual app below it, both with the
    # same name. Killing only the started process would leave the app running
    # with its ports still in use.
    Get-Process -Name $name -ErrorAction SilentlyContinue | Stop-Process -Force
    Remove-Item Env:QT_QPA_PLATFORM
}

# Stop-Process returns before Windows releases the .exe. Without this wait an
# upload right afterwards fails with "file is in use".
Get-Process -Name $name -ErrorAction SilentlyContinue | Wait-Process -Timeout 30 -ErrorAction SilentlyContinue
for ($i = 0; $i -lt 30; $i++) {
    try { [IO.File]::Open($exe, 'Open', 'Read', 'None').Close(); break }
    catch { Start-Sleep -Seconds 1 }
}
