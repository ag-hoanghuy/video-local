# video-local: cài một lần trên máy Windows có card NVIDIA. Chạy qua setup.bat.
#   setup.bat            cài phần mềm + model mặc định (~35 GB)
#   setup.bat full       thêm Wan 2.2 14B cho video đẹp hơn Qwen 35B và Qwen Image Edit (~85 GB nữa)
#   setup.bat edit       chỉ thêm Qwen Image Edit để giữ đúng sản phẩm, nhân vật (~30 GB)
#   setup.bat nomodels   chỉ cài phần mềm, không tải model
# Chạy lại bao nhiêu lần cũng được: cái gì có rồi thì bỏ qua, file tải dở thì tải tiếp.

param([string]$Mode = "")

$ErrorActionPreference = "Continue"   # native tools write warnings to stderr; failures are checked with $LASTEXITCODE
$ProgressPreference = "SilentlyContinue"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$ComfyTag = "v0.49.0"
$TorchIndex = "https://download.pytorch.org/whl/cu130"
$Log = Join-Path $Root "setup.log"
Start-Transcript -Path $Log -Append | Out-Null

function Say($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }
function Ok($text) { Write-Host "    OK  $text" -ForegroundColor Green }
function Warn($text) { Write-Host "    !   $text" -ForegroundColor Yellow }
function Fail($text) {
    Write-Host ""; Write-Host "LỖI: $text" -ForegroundColor Red
    Write-Host "Xem chi tiết trong setup.log rồi chạy lại setup.bat." -ForegroundColor Red
    Stop-Transcript | Out-Null
    exit 1
}
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User") + ";" + (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links")
}
function Has($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Run($exe, [string[]]$argList, $what) {
    & $exe @argList
    if ($LASTEXITCODE -ne 0) { Fail "$what (mã lỗi $LASTEXITCODE)" }
}
function Winget-Install($id, $name) {
    if (-not (Has "winget")) { Fail "Máy chưa có winget (App Installer). Cài $name bằng tay rồi chạy lại." }
    Write-Host "    cài $name ($id) bằng winget..."
    & winget install --id $id -e --source winget --silent --accept-package-agreements --accept-source-agreements
    Refresh-Path
}

Write-Host ""
Write-Host "video-local setup: rea-video + capsule-cinema + ComfyUI + Ollama (chạy hết trên máy, không cần API key)" -ForegroundColor White
Write-Host "Sẽ cài nếu máy chưa có: Git, Python 3.12, FFmpeg, Ollama (qua winget, đồng ý điều khoản của các gói này)."
if ($Mode -ne "nomodels") { Write-Host "Sẽ tải model: Qwen3-VL 8B (~6 GB), FLUX.2 klein 4B + Wan 2.2 5B (~35 GB)$(if ($Mode -eq 'full') { ' + Wan 2.2 14B (~31 GB) + Qwen3.6 35B (~23 GB) + Qwen Image Edit (~30 GB)' } elseif ($Mode -eq 'edit') { ' + Qwen Image Edit (~30 GB)' })." }
Write-Host "Nhấn Enter để bắt đầu, hoặc đóng cửa sổ để huỷ."
[void][Console]::ReadLine()

# ------------------------------------------------------------------ 1. card đồ hoạ
Say "1/8 Kiểm tra card NVIDIA"
if (-not (Has "nvidia-smi")) { Fail "Không thấy driver NVIDIA (nvidia-smi). Cài driver mới nhất từ nvidia.com rồi chạy lại." }
$gpu = (& nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader,nounits | Select-Object -First 1).Split(",") | ForEach-Object { $_.Trim() }
$vramGB = [math]::Round([double]$gpu[1] / 1024, 1)
Ok "$($gpu[0]), $vramGB GB VRAM, driver $($gpu[2])"
if ([double]$gpu[1] -lt 11000) { Warn "Card dưới 12 GB: ảnh vẫn chạy được, video Wan sẽ rất chậm hoặc thiếu bộ nhớ." }
if ([double]($gpu[2].Split(".")[0]) -lt 580) { Warn "Driver cũ (cần 580 trở lên cho CUDA 13). Cập nhật driver NVIDIA nếu ComfyUI báo lỗi CUDA." }

# ------------------------------------------------------------------ 2. phần mềm
Say "2/8 Cài phần mềm còn thiếu"
Refresh-Path
if (-not (Has "git")) { Winget-Install "Git.Git" "Git" }
if (Has "git") { Ok "Git" } else { Fail "Chưa cài được Git" }

function Find-Python312 {
    if (Has "py") {
        $p = & py -3.12 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $p) { return $p.Trim() }
    }
    $cand = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
    if (Test-Path $cand) { return $cand }
    $cand = "C:\Program Files\Python312\python.exe"
    if (Test-Path $cand) { return $cand }
    return $null
}
$Py = Find-Python312
if (-not $Py) { Winget-Install "Python.Python.3.12" "Python 3.12"; $Py = Find-Python312 }
if (-not $Py) { Fail "Chưa cài được Python 3.12" }
Ok "Python 3.12: $Py"

if (-not (Has "ffmpeg")) { Winget-Install "Gyan.FFmpeg" "FFmpeg" }
if (Has "ffmpeg") { Ok "FFmpeg" } else { Fail "Chưa cài được FFmpeg" }

if (-not (Has "ollama")) {
    Winget-Install "Ollama.Ollama" "Ollama"
    $ol = Join-Path $env:LOCALAPPDATA "Programs\Ollama"
    if (Test-Path $ol) { $env:Path += ";$ol" }
}
if (Has "ollama") { Ok "Ollama" } else { Fail "Chưa cài được Ollama" }

$free = (Get-PSDrive -Name (Split-Path -Qualifier $Root).TrimEnd(":")).Free / 1GB
$need = 45; if ($Mode -eq "full") { $need = 135 }; if ($Mode -eq "edit") { $need = 35 }; if ($Mode -eq "nomodels") { $need = 15 }
if ($free -lt $need) { Warn ("Ổ đĩa còn {0:N0} GB, nên có ít nhất {1} GB." -f $free, $need) } else { Ok ("Ổ đĩa còn {0:N0} GB" -f $free) }

# ------------------------------------------------------------------ 3. ComfyUI
Say "3/8 ComfyUI ($ComfyTag)"
$Comfy = Join-Path $Root "ComfyUI"
if (-not (Test-Path (Join-Path $Comfy "main.py"))) {
    Run "git" @("clone", "--depth", "1", "--branch", $ComfyTag, "https://github.com/Comfy-Org/ComfyUI.git", $Comfy) "Tải ComfyUI"
}
$ComfyPy = Join-Path $Comfy ".venv\Scripts\python.exe"
if (-not (Test-Path $ComfyPy)) { Run $Py @("-m", "venv", (Join-Path $Comfy ".venv")) "Tạo môi trường Python cho ComfyUI" }
$hasCuda = & $ComfyPy -c "import torch,sys; sys.stdout.write('1' if torch.cuda.is_available() else '0')" 2>$null
if ($hasCuda -ne "1") {
    Write-Host "    cài PyTorch bản CUDA (khoảng 3 GB)..."
    Run $ComfyPy @("-m", "pip", "install", "--upgrade", "pip") "Nâng pip"
    Run $ComfyPy @("-m", "pip", "uninstall", "-y", "torch", "torchvision", "torchaudio") "Gỡ torch cũ"
    Run $ComfyPy @("-m", "pip", "install", "torch", "torchvision", "torchaudio", "--index-url", $TorchIndex) "Cài PyTorch CUDA"
    # --index-url, không dùng --extra-index-url: PyPI có thể có bản torch mới hơn bản CUDA, mà trên Windows bản PyPI chỉ chạy CPU
}
Run $ComfyPy @("-m", "pip", "install", "-r", (Join-Path $Comfy "requirements.txt")) "Cài thư viện ComfyUI"
$hasCuda = & $ComfyPy -c "import torch,sys; sys.stdout.write('1' if torch.cuda.is_available() else '0')"
if ($hasCuda -eq "1") { Ok "PyTorch thấy card NVIDIA" } else { Fail "PyTorch không thấy card NVIDIA (thường do driver cũ)" }

# ------------------------------------------------------------------ 4. rea-video + capsule-cinema
Say "4/8 rea-video và capsule-cinema"
$Rea = Join-Path $Root "rea-video"
$Cap = Join-Path $Root "capsule-cinema"
$ReaPy = Join-Path $Rea ".venv\Scripts\python.exe"
$CapPy = Join-Path $Cap ".venv\Scripts\python.exe"
if (-not (Test-Path $ReaPy)) { Run $Py @("-m", "venv", (Join-Path $Rea ".venv")) "Tạo môi trường cho rea-video" }
Run $ReaPy @("-m", "pip", "install", "--upgrade", "pip") "Nâng pip (rea-video)"
Run $ReaPy @("-m", "pip", "install", "-e", "$Rea[ocr]") "Cài rea-video"
# Nhận dạng giọng nói (lấy lời gốc cho tools\make_voice.py) là phần thêm: cài không được thì vẫn chạy tiếp
& $ReaPy -m pip install "sherpa-onnx>=2.0.2"
if ($LASTEXITCODE -ne 0) { Warn "Không cài được sherpa-onnx (nhận dạng giọng nói). Vẫn dùng được, chỉ không lấy được lời gốc của video." }
& $ReaPy -m pip show opencv-python *> $null
if ($LASTEXITCODE -eq 0) {   # rapidocr kéo theo opencv-python, trùng với bản headless (giống scripts/install_skill.sh)
    Run $ReaPy @("-m", "pip", "uninstall", "-y", "opencv-python") "Gỡ opencv trùng"
    Run $ReaPy @("-m", "pip", "install", "--force-reinstall", "--no-deps", "opencv-python-headless>=4.8,<5") "Cài lại opencv headless"
}
Ok "rea-video"
if (-not (Test-Path $CapPy)) { Run $Py @("-m", "venv", (Join-Path $Cap ".venv")) "Tạo môi trường cho capsule-cinema" }
Run $CapPy @("-m", "pip", "install", "--upgrade", "pip") "Nâng pip (capsule-cinema)"
Run $CapPy @("-m", "pip", "install", "-r", (Join-Path $Cap "lib\requirements.txt")) "Cài capsule-cinema"
Run $CapPy @("-m", "pip", "install", "-r", (Join-Path $Root "studio\requirements.txt")) "Cài Studio"
Ok "capsule-cinema"
# Giọng đọc VieNeu (tools\make_voice.py --engine vieneu) chạy trên CPU, môi trường riêng để không đụng PyTorch của ComfyUI.
# Là phần thêm: cài không được thì vẫn dùng giọng Edge. Model (~0.5 GB) tải ở lần đọc đầu tiên.
$VnPy = Join-Path $Root "vieneu\.venv\Scripts\python.exe"
if (-not (Test-Path $VnPy)) { & $Py -m venv (Join-Path $Root "vieneu\.venv") }
if (Test-Path $VnPy) {
    # tokenizers 1.x đổi cách gọi, VieNeu 3.8.7 chạy lỗi với nó
    & $VnPy -m pip install "vieneu>=3.8,<4" "tokenizers>=0.20,<1"
    if ($LASTEXITCODE -eq 0) { Ok "giọng đọc VieNeu" } else { Warn "Không cài được VieNeu. Vẫn dùng được giọng Edge." }
} else { Warn "Không tạo được môi trường cho VieNeu. Vẫn dùng được giọng Edge." }
# Dựng cảnh chữ + đồ họa bằng code (tools\dung_code.py): HyperFrames, cần Node.js 22.19 trở lên.
# Là phần thêm: không có Node thì bỏ qua. Tải khoảng 100 MB thư viện + 200 MB trình duyệt để render.
$env:HYPERFRAMES_NO_TELEMETRY = "1"; $env:DO_NOT_TRACK = "1"; $env:HYPERFRAMES_SKIP_SKILLS = "1"
$HfDir = Join-Path $Root "hyperframes"
$HfBin = Join-Path $HfDir "node_modules\.bin\hyperframes.cmd"
$NodeOk = $false
if (Has "node") {
    try { $NodeOk = ([version]((& node --version) -replace '^v', '')) -ge ([version]"22.19.0") } catch { $NodeOk = $false }
}
if (-not $NodeOk) {
    Warn "Chưa có Node.js 22.19 trở lên nên bỏ qua HyperFrames (tools\dung_code.py). Cần thì cài Node từ nodejs.org rồi chạy lại setup.bat."
} else {
    Push-Location $HfDir
    & npm ci --no-audit --no-fund
    Pop-Location
    if (Test-Path $HfBin) {
        & $HfBin browser ensure
        $HfOk = ($LASTEXITCODE -eq 0)
        & $HfBin telemetry disable | Out-Null
        if ($HfOk) { Ok "HyperFrames (dựng cảnh bằng code)" } else { Warn "HyperFrames chưa tải được trình duyệt để render. Chạy lại setup.bat." }
    } else { Warn "Không cài được HyperFrames. Phần còn lại vẫn dùng được." }
}

# ------------------------------------------------------------------ 5. cấu hình (không có key nào)
Say "5/8 Ghi cấu hình"
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
function Set-EnvKeys($file, $pairs, $header) {
    # chỉ thêm dòng còn thiếu; không sửa, không xoá dòng người dùng đã có
    if (-not (Test-Path $file)) { [IO.File]::WriteAllText($file, "$header`r`n", $Utf8NoBom) }
    $lines = [IO.File]::ReadAllLines($file, $Utf8NoBom)
    foreach ($k in $pairs.Keys) {
        if (-not ($lines | Where-Object { $_ -match "^\s*$k\s*=" })) { [IO.File]::AppendAllText($file, "$k=$($pairs[$k])`r`n", $Utf8NoBom) }
    }
}
$reaEnv = [ordered]@{
    "REA_VLM_BASE_URL" = "http://localhost:11434/v1"; "REA_VLM_API_KEY" = "ollama"; "REA_VLM_MODEL" = "qwen3-vl:8b-instruct";
    "REA_VLM_MEDIA" = "frames"; "CAPSULE_CINEMA_ROOT" = $Cap; "CAPSULE_CINEMA_PYTHON" = $CapPy
}
Set-EnvKeys (Join-Path $Rea ".env") $reaEnv "# video-local: ghi bởi setup.ps1. Qwen3-VL chạy trong Ollama trên máy; REA_VLM_API_KEY chỉ là chữ giữ chỗ, không phải key."
$capEnv = [ordered]@{ "COMFYUI_URL" = "http://127.0.0.1:8188"; "CAPSULE_CINEMA_DEFAULT_IMAGE_ENGINE" = "local-flux2-klein" }
Set-EnvKeys (Join-Path $Cap ".env") $capEnv "# video-local: ghi bởi setup.ps1. Engine ảnh/video mặc định chạy trên máy qua ComfyUI. Muốn dùng engine trả phí thì tự thêm key của mình ở dưới."
& (Join-Path $Rea ".venv\Scripts\rea-video.exe") prefs capsule_root $Cap | Out-Null
Ok "rea-video/.env, capsule-cinema/.env (chỉ có địa chỉ máy local, không có key)"

# ------------------------------------------------------------------ 6. Qwen3-VL trong Ollama
Say "6/8 Model đọc video: Qwen3-VL 8B (Ollama)"
if ($Mode -eq "nomodels") { Warn "bỏ qua (nomodels)" } else {
    & ollama list *> $null
    if ($LASTEXITCODE -ne 0) {
        Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Hidden
        Start-Sleep -Seconds 5
    }
    $models = (Get-Content (Join-Path $Root "config\models.json") -Raw -Encoding UTF8 | ConvertFrom-Json)
    $ds = @($models.ollama)
    if ($Mode -eq "full") { $ds += @($models.ollama_quality) }
    foreach ($m in $ds) { Run "ollama" @("pull", $m) "Tải $m" ; Ok $m }
}

# ------------------------------------------------------------------ 7. model ảnh/video cho ComfyUI
Say "7/8 Model tạo ảnh/video cho ComfyUI"
function Get-Model($f) {
    $dir = Join-Path $Comfy ("models\" + $f.dest)
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $name = Split-Path $f.path -Leaf
    $final = Join-Path $dir $name
    $size = [int64]$f.size
    if ((Test-Path $final) -and ((Get-Item $final).Length -eq $size)) { Ok "$name (đã có)"; return }
    if (Test-Path $final) { Remove-Item $final -Force }
    $part = "$final.part"
    $url = "https://huggingface.co/$($f.repo)/resolve/$($f.revision)/$($f.path)"
    Write-Host ("    tải {0} ({1:N1} GB)..." -f $name, ($size / 1GB))
    for ($try = 1; $try -le 5; $try++) {
        & curl.exe -L --fail --retry 3 --retry-delay 5 -C - -o $part $url
        if ((Test-Path $part) -and ((Get-Item $part).Length -eq $size)) { break }
        Warn "tải chưa xong (lần $try), thử tiếp..."
        Start-Sleep -Seconds 5
    }
    if (-not ((Test-Path $part) -and ((Get-Item $part).Length -eq $size))) { Fail "Không tải đủ $name" }
    Write-Host "    kiểm tra sha256..."
    $hash = (Get-FileHash -Algorithm SHA256 -Path $part).Hash.ToLower()
    if ($hash -ne $f.sha256) { Remove-Item $part -Force; Fail "$name tải về bị hỏng (sai sha256), chạy lại setup.bat" }
    Move-Item -Force $part $final
    Ok $name
}
if ($Mode -eq "nomodels") { Warn "bỏ qua (nomodels)" } else {
    $models = (Get-Content (Join-Path $Root "config\models.json") -Raw -Encoding UTF8 | ConvertFrom-Json)
    foreach ($f in $models.groups.default) { Get-Model $f }
    if ($Mode -eq "full") { foreach ($f in $models.groups.quality) { Get-Model $f } }
    if ($Mode -in "full", "edit") { foreach ($f in $models.groups.edit) { Get-Model $f } }
}
if ($Mode -ne "nomodels") {
    & $CapPy -X utf8 -m studio.nhac   # nhạc nền (~130 MB), thiếu thì vẫn dùng được Studio
    if ($LASTEXITCODE -ne 0) { Warn "Chưa tải đủ nhạc nền. Vào Studio bấm Tải kho nhạc." }
}

# ------------------------------------------------------------------ 8. kiểm tra
Say "8/8 Kiểm tra"
& (Join-Path $Rea ".venv\Scripts\rea-video.exe") --help *> $null
if ($LASTEXITCODE -eq 0) { Ok "rea-video chạy được" } else { Warn "rea-video --help báo lỗi" }
& $CapPy -c "import sys; sys.path[:0]=[r'$Cap\lib', r'$Cap\scripts']; from env_loader import load_video_agent_env; load_video_agent_env(__import__('pathlib').Path(r'$Cap')); from custom_tools.video_generation.video_generation_tool import registered_video_engines as r; e=r(); assert 'local-wan-2.2' in e, e; print('    OK  capsule-cinema thấy engine local:', ', '.join(k for k in e if k.startswith('local')))"
if ($LASTEXITCODE -ne 0) { Warn "capsule-cinema chưa thấy engine local" }
if ($Mode -ne "nomodels") {
    Write-Host "    bật thử ComfyUI để kiểm tra workflow..."
    $proc = Start-Process -FilePath $ComfyPy -ArgumentList @((Join-Path $Comfy "main.py"), "--listen", "127.0.0.1", "--port", "8188", "--disable-auto-launch") -WorkingDirectory $Comfy -WindowStyle Minimized -PassThru
    $up = $false
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Seconds 3
        try { Invoke-RestMethod "http://127.0.0.1:8188/system_stats" -TimeoutSec 3 | Out-Null; $up = $true; break } catch {}
    }
    if ($up) {
        $extra = @(); if ($Mode -eq "full") { $extra = @("--with-14b", "--with-edit") } elseif ($Mode -eq "edit") { $extra = @("--with-edit") }
        & $CapPy (Join-Path $Root "tools\check_comfyui.py") @extra
        if ($LASTEXITCODE -eq 0) { Ok "ComfyUI nhận đủ workflow ảnh và video" } else { Warn "ComfyUI từ chối workflow, xem dòng FAIL ở trên" }
    } else { Warn "ComfyUI không bật lên được trong 3 phút, xem cửa sổ ComfyUI" }
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
}

Write-Host ""
Write-Host "XONG. Lần sau chỉ cần:" -ForegroundColor Green
Write-Host "  Dễ nhất: start-studio.bat   (mở web, tự bật những thứ cần)"
Write-Host "  Hoặc tự gõ lệnh:"
Write-Host "  1. start-comfyui.bat   (bật máy tạo ảnh/video, để cửa sổ đó chạy)"
Write-Host "  2. open-terminal.bat   (mở cửa sổ lệnh có sẵn rea-video, capsule-cinema)"
Write-Host "  Thử tạo 1 ảnh + 1 clip: python tools\check_comfyui.py --run"
Stop-Transcript | Out-Null
