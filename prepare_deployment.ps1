# Deployment Package Creator for Hostinger
# This script creates a clean deployment package with only the necessary files

# Configuration
$deployDir = "deploy_package"
$excludeDirs = @(
    "__pycache__",
    ".venv",
    "venv",
    ".git",
    "uploads",
    "outputs",
    "test_files"
)

# Create clean deployment directory
if (Test-Path $deployDir) {
    Remove-Item -Path $deployDir -Recurse -Force
}
New-Item -ItemType Directory -Path $deployDir | Out-Null

# Function to copy files with exclusions
function Copy-FilesWithExclusions {
    param (
        [string]$Source,
        [string]$Destination,
        [string[]]$ExcludeDirs
    )
    
    Get-ChildItem -Path $Source -Recurse -File | ForEach-Object {
        $relativePath = $_.FullName.Substring((Resolve-Path $Source).Path.Length + 1)
        $targetPath = Join-Path $Destination $relativePath
        $targetDir = [System.IO.Path]::GetDirectoryName($targetPath)
        
        # Skip excluded directories
        $skip = $false
        foreach ($dir in $ExcludeDirs) {
            if ($relativePath -like "*\$dir\*" -or $relativePath.StartsWith("$dir\")) {
                $skip = $true
                break
            }
        }
        
        if (-not $skip) {
            if (-not (Test-Path $targetDir)) {
                New-Item -ItemType Directory -Path $targetDir -Force | Out-Null
            }
            Copy-Item -Path $_.FullName -Destination $targetPath -Force
        }
    }
}

# Copy necessary files and directories
Write-Host "Copying project files..." -ForegroundColor Cyan

# Copy Python files
Copy-FilesWithExclusions -Source ".\app" -Destination "$deployDir\app" -ExcludeDirs $excludeDirs

# Copy root files
$rootFiles = @(
    "requirements.txt",
    "Procfile",
    "runtime.txt",
    ".htaccess",
    "DEPLOYMENT.md",
    "README.md"
)

foreach ($file in $rootFiles) {
    if (Test-Path $file) {
        Copy-Item -Path $file -Destination "$deployDir\$file" -Force
    }
}

# Create .env.example from .env if it exists
if (Test-Path ".env") {
    $envContent = Get-Content -Path ".env" -Raw
    $envContent = $envContent -replace '=.*', '=your_value_here'
    $envContent = $envContent -replace '\b(?:HUGGINGFACE_TOKEN|REDIS_PASSWORD|SECRET_KEY)=.*', '$1=your_secret_here'
    Set-Content -Path "$deployDir\.env.example" -Value $envContent
}

# Create zip file
$timestamp = Get-Date -Format "yyyyMMddHHmmss"
$zipFile = "ai_dubbing_deploy_$timestamp.zip"

# Compress the deployment package
Compress-Archive -Path "$deployDir\*" -DestinationPath $zipFile -Force

# Clean up
try {
    # Try to remove the deployment directory
    Remove-Item -Path $deployDir -Recurse -Force -ErrorAction Stop
    $cleanupStatus = "Cleanup completed"
} catch {
    $cleanupStatus = "Warning: Could not clean up temporary files. You may need to delete the '$deployDir' folder manually."
}

# Display results
Write-Host "`n=== Deployment Package Created Successfully ===" -ForegroundColor Green
Write-Host "Package: $zipFile" -ForegroundColor Cyan
Write-Host "Size: $([math]::Round((Get-Item $zipFile).Length / 1MB, 2)) MB" -ForegroundColor Cyan
Write-Host "`nNext Steps:" -ForegroundColor Yellow
Write-Host "1. Upload $zipFile to Hostinger"
Write-Host "2. Extract it in your public_html directory"
Write-Host "3. Rename .env.example to .env and update with your settings"
Write-Host "4. Set up Python app in Hostinger control panel"
Write-Host "5. Configure environment variables"
Write-Host "`n$cleanupStatus" -ForegroundColor Cyan
