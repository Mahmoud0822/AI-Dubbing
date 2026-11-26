# Create deployment package for Hostinger
$deployDir = "deploy_package"
$excludeDirs = @(
    "__pycache__",
    ".venv",
    ".venv310",
    "venv",
    "env",
    ".git",
    ".idea",
    "outputs",
    "uploads",
    "test_files",
    "espeak-ng-master",
    "ffmpeg-7.1.1",
    "piper"
)

$excludeFiles = @(
    "*.log",
    "*.wav",
    "*.mp3",
    "*.mp4",
    "*.srt",
    "*.ass",
    "*.vtt",
    "*.zip",
    "*.pt",
    "*.pth",
    "*.onnx",
    "*.bin",
    "*.h5"
)

# Create deployment directory
if (Test-Path $deployDir) {
    Remove-Item -Path $deployDir -Recurse -Force
}
New-Item -ItemType Directory -Path $deployDir | Out-Null

# Copy files
Get-ChildItem -Path . -Recurse | Where-Object {
    $include = $true
    foreach ($dir in $excludeDirs) {
        if ($_.FullName -match [regex]::Escape($dir)) {
            $include = $false
            break
        }
    }
    if ($include -and (-not $_.PSIsContainer)) {
        foreach ($ext in $excludeFiles) {
            if ($_.Name -like $ext) {
                $include = $false
                break
            }
        }
    }
    $include
} | ForEach-Object {
    $targetPath = $_.FullName.Substring((Get-Location).Path.Length + 1)
    $targetDir = Split-Path -Path (Join-Path $deployDir $targetPath) -Parent
    
    if (-not (Test-Path $targetDir)) {
        New-Item -ItemType Directory -Path $targetDir | Out-Null
    }
    
    if (-not $_.PSIsContainer) {
        Copy-Item -Path $_.FullName -Destination (Join-Path $deployDir $targetPath) -Force
    }
}

# Create zip file
$timestamp = Get-Date -Format "yyyyMMddHHmmss"
$zipFile = "ai_dubbing_deploy_$timestamp.zip"
if (Test-Path $zipFile) {
    Remove-Item $zipFile -Force
}

Add-Type -Assembly "System.IO.Compression.FileSystem"
[IO.Compression.ZipFile]::CreateFromDirectory($deployDir, $zipFile)

Write-Host "Deployment package created: $zipFile"
Write-Host "Size: $([math]::Round((Get-Item $zipFile).Length / 1MB, 2)) MB"
