# =============================================================================
# EKIP Production Cluster Single-Command Bringup (PowerShell)
# =============================================================================

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   Enterprise Knowledge Intelligence Platform (EKIP)       " -ForegroundColor Cyan
Write-Host "             Production Cluster Deployment                " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Environment Check
if (-not (Test-Path ".env")) {
    Write-Host "[WARNING] .env not found. Creating from .env.example..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "[INFO] Please ensure GEMINI_API_KEY and JWT_SECRET_KEY are set in .env" -ForegroundColor Yellow
}

# 2. Build and Launch Containers
Write-Host "`n[STEP 1/3] Building and starting containerized services..." -ForegroundColor Green
docker compose -f infrastructure/docker/docker-compose.prod.yml up -d --build

# 3. Wait for Backend Readiness
Write-Host "`n[STEP 2/3] Awaiting cluster health readiness..." -ForegroundColor Green
$maxAttempts = 30
$attempt = 0
$healthy = $false

while ($attempt -lt $maxAttempts -and -not $healthy) {
    Start-Sleep -Seconds 2
    $attempt++
    try {
        $res = Invoke-RestMethod -Uri "http://localhost:8000/api/v1/health" -Method Get -TimeoutSec 3 -ErrorAction SilentlyContinue
        if ($res.status -eq "healthy" -or $res.status -eq "ok") {
            $healthy = $true
        }
    } catch {
        Write-Host "Waiting for service initialization... (attempt $attempt/$maxAttempts)" -ForegroundColor DarkGray
    }
}

# 4. Final Status
if ($healthy) {
    Write-Host "`n[STEP 3/3] Cluster is fully operational!" -ForegroundColor Green
    Write-Host "  - Reverse Proxy:    http://localhost" -ForegroundColor White
    Write-Host "  - API Documentation: http://localhost:8000/docs" -ForegroundColor White
    Write-Host "  - Prometheus Target: http://localhost:8000/metrics" -ForegroundColor White
} else {
    Write-Host "`n[NOTICE] Services launched in background. Check docker logs for status." -ForegroundColor Yellow
}
