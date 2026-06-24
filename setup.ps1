# TRACE Resume Search App - Launch and Setup Script
# Works on Windows (PowerShell)

$ErrorActionPreference = "Stop"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "      TRACE Resume Search Application - Launch Wizard      " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Check if Docker is installed
$dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
if (-not $dockerCmd) {
    Write-Host "[-] Docker is not installed on this system." -ForegroundColor Red
    Write-Host "Please download and install Docker Desktop: https://www.docker.com/products/docker-desktop" -ForegroundColor Yellow
    Write-Host "Opening download link in your browser..." -ForegroundColor Cyan
    Start-Process "https://www.docker.com/products/docker-desktop"
    Exit
}

# 2. Check if Docker Daemon is running
$dockerInfo = docker info --format '{{.ServerVersion}}' 2>$null
if (-not $dockerInfo) {
    Write-Host "[-] Docker Daemon is not running." -ForegroundColor Red
    Write-Host "Please start Docker Desktop and run this script again." -ForegroundColor Yellow
    Exit
}

Write-Host "[+] Docker environment verified." -ForegroundColor Green

# 3. Setup configuration files
$envPath = "backend/.env"
if (-not (Test-Path $envPath)) {
    # Write default env file if it doesn't exist
    Set-Content -Path $envPath -Value "TRACE_INDEX_DIR=../trace_idx"
}

# Clean out any old/original API key to maintain security
$envLines = Get-Content $envPath
$filteredLines = @()
foreach ($line in $envLines) {
    if (-not ($line.StartsWith("GEMINI_API_KEY="))) {
        $filteredLines += $line
    }
}
$filteredLines | Set-Content $envPath

# 4. Prompt configuration from user
Write-Host ""
Write-Host "Select your LLM Backend:" -ForegroundColor Yellow
Write-Host "[1] Google Gemini (Cloud API - requires API key)"
Write-Host "[2] Local vLLM (runs open-source models locally on CPU/GPU)"
$choice = Read-Host "Choose option [1 or 2, default 1]"
if ($choice -ne "2") { $choice = "1" }

if (-not (Test-Path "trace_idx")) {
    New-Item -ItemType Directory -Path "trace_idx" -Force | Out-Null
}

if ($choice -eq "1") {
    # Gemini Configuration
    Write-Host ""
    $apiKey = Read-Host "Enter your Google Gemini API Key"
    Add-Content -Path $envPath -Value "GEMINI_API_KEY=$apiKey"
    
    $settings = @{
        backend = "gemini"
        vllm_url = "http://localhost:8001/v1"
        vllm_model = "Qwen/Qwen2.5-3B-Instruct"
    }
    $settings | ConvertTo-Json | Set-Content "trace_idx/settings.json"
    Write-Host "[+] Gemini API key saved to backend/.env" -ForegroundColor Green
} else {
    # Local vLLM Configuration
    Write-Host ""
    Write-Host "Select local model preset:" -ForegroundColor Yellow
    Write-Host "[1] Qwen 2.5 3B (Highly recommended for CPUs/slower laptops)"
    Write-Host "[2] Qwen 3.5 9B (Best quality for GPUs/modern systems)"
    Write-Host "[3] Phi-4-mini (3.8B - Fast, excellent tool-calling)"
    $modelChoice = Read-Host "Choose preset [1-3, default 1]"
    
    $modelName = "Qwen/Qwen2.5-3B-Instruct"
    if ($modelChoice -eq "2") {
        $modelName = "Qwen/Qwen3.5-9B-Instruct"
    } elseif ($modelChoice -eq "3") {
        $modelName = "microsoft/Phi-4-mini-instruct"
    }
    
    Add-Content -Path $envPath -Value "GEMINI_API_KEY="
    
    # Save vLLM settings
    $settings = @{
        backend = "vllm"
        vllm_url = "http://vllm:8000/v1"
        vllm_model = $modelName
    }
    $settings | ConvertTo-Json | Set-Content "trace_idx/settings.json"
    
    Write-Host "[+] Configured for local vLLM using $modelName" -ForegroundColor Green
    Write-Host "[!] Note: To launch the local vLLM container, uncomment the 'vllm' service in docker-compose.yml" -ForegroundColor Yellow
}

# 5. Launch containers
Write-Host ""
Write-Host "[+] Starting TRACE Resume Search App container stack..." -ForegroundColor Cyan
docker-compose down 2>$null
docker-compose up --build -d

# 6. Wait for service to be online
Write-Host ""
Write-Host "Waiting for server to initialize..." -ForegroundColor Cyan
$url = "http://localhost:8000"
$ready = $false
$retries = 30
while (-not $ready -and $retries -gt 0) {
    try {
        # Call api settings endpoint to verify uvicorn is responding
        $response = Invoke-WebRequest -Uri "$url/api/settings" -Method Get -TimeoutSec 2 -UseBasicParsing -ErrorAction Stop
        if ($response.StatusCode -eq 200) {
            $ready = $true
        }
    } catch {
        $retries--
        Start-Sleep -Seconds 2
    }
}

if ($ready) {
    Write-Host ""
    Write-Host "==========================================================" -ForegroundColor Green
    Write-Host "[+] SUCCESS: TRACE Resume Search is running and ready!" -ForegroundColor Green
    Write-Host "[+] Opening the Search window at $url" -ForegroundColor Green
    Write-Host "==========================================================" -ForegroundColor Green
    Start-Process $url
} else {
    Write-Host "[-] Timeout waiting for FastAPI server." -ForegroundColor Red
    Write-Host "Check containers state with: docker-compose logs" -ForegroundColor Yellow
}
