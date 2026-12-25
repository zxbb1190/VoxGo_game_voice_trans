param(
    [string]$Version = "0.7.3",
    [switch]$SkipLite,
    [switch]$SkipFull,
    [switch]$SkipFullCuda,
    [switch]$TargetOnly,
    [switch]$SkipCudaRuntimeZip
)

$ErrorActionPreference = "Stop"

$Python = ".\.venv-win\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    throw "Missing $Python. Create .venv-win and install requirements first."
}
if (-not (Test-Path ".\.venv-win\Scripts\pyinstaller.exe")) {
    & $Python -m pip install pyinstaller==6.11.1
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install PyInstaller."
    }
}

New-Item -ItemType Directory -Force release | Out-Null

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,
        [string[]]$Arguments
    )

    $argumentLine = ($Arguments | ForEach-Object {
        if ($_ -match '[\s";]') {
            '"' + ($_.Replace('"', '\"')) + '"'
        } else {
            $_
        }
    }) -join " "

    $process = Start-Process `
        -FilePath $FilePath `
        -ArgumentList $argumentLine `
        -NoNewWindow `
        -Wait `
        -PassThru
    if ($process.ExitCode -ne 0) {
        throw "Command failed with exit code $($process.ExitCode): $FilePath $($Arguments -join ' ')"
    }
}

function Compress-DirectoryWithRetry {
    param(
        [Parameter(Mandatory = $true)]
        [string]$SourceDir,
        [Parameter(Mandatory = $true)]
        [string]$DestinationPath
    )

    for ($attempt = 1; $attempt -le 5; $attempt++) {
        try {
            Invoke-Checked $Python @(
                "-B", "-X", "utf8", (Join-Path $PSScriptRoot "archive_portable.py"),
                "--source", $SourceDir, "--destination", $DestinationPath
            )
            return
        } catch {
            if ($attempt -eq 5) {
                throw
            }
            Write-Warning "Streaming ZIP creation failed on attempt $attempt. Retrying..."
            Start-Sleep -Seconds ([Math]::Min(10, $attempt * 2))
        }
    }
}

function Build-Portable {
    param(
        [string]$Edition,
        [string]$IncludeModel,
        [bool]$IncludeCudaRuntimeForPackage = $false
    )

    if ($IncludeModel -eq "1") {
        # CPU Full stages the verified general INT8 files in VoxGo.spec.
        $legacyModels = @("small")
        if ($IncludeCudaRuntimeForPackage) { $legacyModels += "base" }
        foreach ($modelSize in $legacyModels) {
            $modelRoot = ".models\models--Systran--faster-whisper-$modelSize"
            $modelRef = Join-Path $modelRoot "refs\main"
            $hasModelCache = $false
            if (Test-Path $modelRef) {
                $snapshot = (Get-Content $modelRef -Raw).Trim()
                if ($snapshot) {
                    $snapshotRoot = Join-Path $modelRoot ("snapshots\" + $snapshot)
                    $hasModelCache = (
                        (Test-Path (Join-Path $snapshotRoot "config.json")) -and
                        (Test-Path (Join-Path $snapshotRoot "model.bin")) -and
                        (Test-Path (Join-Path $snapshotRoot "tokenizer.json")) -and
                        (Test-Path (Join-Path $snapshotRoot "vocabulary.txt"))
                    )
                }
            }
            if (-not $hasModelCache) {
                Invoke-Checked $Python @(
                    "-c",
                    "from faster_whisper import WhisperModel; WhisperModel('$modelSize', device='cpu', compute_type='int8', download_root='.models')"
                )
            } else {
                Write-Host "Using existing faster-whisper-$modelSize cache."
            }
        }
    }

    # Local unsigned previews retain the original single-entry layout.
    $env:VOXGO_PATCH_BUILD = if ($TargetOnly -or $env:VOXGO_PATCH_PUBLIC_KEY) { "1" } else { "0" }
    $env:INCLUDE_MODEL = $IncludeModel
    $env:INCLUDE_CUDA_RUNTIME = if ($IncludeCudaRuntimeForPackage) { "1" } else { "0" }

    Remove-Item -Recurse -Force "dist\VoxGo" -ErrorAction SilentlyContinue
    Remove-Item -Recurse -Force "build\VoxGo" -ErrorAction SilentlyContinue
    # The patchable app and its DLLs are collected together under _internal.
    $distRoot = if ($env:VOXGO_PATCH_BUILD -eq "1") { "dist\VoxGo" } else { "dist" }
    Invoke-Checked $Python @("-m", "PyInstaller", "--clean", "--noconfirm", "--distpath", $distRoot, "VoxGo.spec")

    if ($TargetOnly) { return }
    if ($env:VOXGO_PATCH_PUBLIC_KEY) {
        Copy-Item -LiteralPath "dist\VoxGoLauncher\VoxGo.exe" -Destination "dist\VoxGo\VoxGo.exe"
        Copy-Item -Recurse -LiteralPath "dist\VoxGoLauncher\_updater" -Destination "dist\VoxGo\_updater"
        Invoke-Checked $Python @("scripts/revision_release.py", "base", "--version", $Version,
                                "--root", "dist/VoxGo", "--out", "release")
    }

    $packageName = "VoxGo-v$Version-$Edition"
    $packageDir = "release\$packageName"
    $zipPath = "release\$packageName.zip"

    Remove-Item -Recurse -Force $packageDir -ErrorAction SilentlyContinue
    Remove-Item -Force $zipPath -ErrorAction SilentlyContinue
    Copy-Item -Recurse "dist\VoxGo" $packageDir
    Compress-DirectoryWithRetry -SourceDir $packageDir -DestinationPath $zipPath

    $hash = (Get-FileHash $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $size = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
    Write-Host "$packageName.zip"
    Write-Host "  size: $size MB"
    Write-Host "  sha256: $hash"
}

function Assert-CudaRuntimeReady {
    $runtimeDir = "runtime\cuda"
    $requiredDlls = @(
        "cublas64_12.dll",
        "cublasLt64_12.dll",
        "cudart64_12.dll",
        "cudnn64_9.dll"
    )
    if (-not (Test-Path $runtimeDir)) {
        throw "Missing $runtimeDir. Run scripts\collect_cuda_runtime.ps1 before building Full-CUDA."
    }
    $missing = @()
    foreach ($name in $requiredDlls) {
        if (-not (Test-Path (Join-Path $runtimeDir $name))) {
            $missing += $name
        }
    }
    if ($missing.Count -gt 0) {
        throw "Missing CUDA runtime DLLs: $($missing -join ', ')"
    }
}

function Build-CudaRuntimeZip {
    if ($SkipCudaRuntimeZip) {
        return
    }

    Assert-CudaRuntimeReady
    $packageName = "VoxGo-v$Version-cuda-runtime"
    $packageDir = "release\$packageName"
    $zipPath = "release\$packageName.zip"

    Remove-Item -Recurse -Force $packageDir -ErrorAction SilentlyContinue
    Remove-Item -Force $zipPath -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force $packageDir | Out-Null
    Get-ChildItem -Path "runtime\cuda" -Filter "*.dll" -File |
        Copy-Item -Destination $packageDir -Force
    Compress-DirectoryWithRetry -SourceDir $packageDir -DestinationPath $zipPath

    $hash = (Get-FileHash $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $size = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
    Write-Host "$packageName.zip"
    Write-Host "  size: $size MB"
    Write-Host "  sha256: $hash"
}

if ($env:VOXGO_PATCH_PUBLIC_KEY -and -not $TargetOnly) {
    Invoke-Checked $Python @("-m", "PyInstaller", "--noconfirm", "installer/launcher.spec")
}

if (-not $SkipLite) {
    Build-Portable -Edition "lite" -IncludeModel "0" -IncludeCudaRuntimeForPackage $false
}

if (-not $SkipFull) {
    Build-Portable -Edition "full" -IncludeModel "1" -IncludeCudaRuntimeForPackage $false
}

if (-not $SkipFullCuda) {
    Assert-CudaRuntimeReady
    Build-Portable -Edition "full-cuda" -IncludeModel "1" -IncludeCudaRuntimeForPackage $true
}

if (-not $TargetOnly) { Build-CudaRuntimeZip }

Remove-Item Env:\VOXGO_PATCH_BUILD -ErrorAction SilentlyContinue
Remove-Item Env:\INCLUDE_MODEL -ErrorAction SilentlyContinue
Remove-Item Env:\INCLUDE_CUDA_RUNTIME -ErrorAction SilentlyContinue
