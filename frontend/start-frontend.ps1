# Frontend Startup Script
# This script ensures the frontend starts on the correct port

Write-Host "🚀 Starting Quantix Frontend..." -ForegroundColor Green

# Kill any existing Node processes
Write-Host "🔄 Stopping existing Node processes..." -ForegroundColor Yellow
Get-Process | Where-Object {$_.ProcessName -like "*node*"} | Stop-Process -Force -ErrorAction SilentlyContinue

# Wait a moment
Start-Sleep -Seconds 2

# Navigate to frontend directory
Set-Location "D:\Quantix-V2\git\Acclerator-XDR-Web-App\frontend"

# Install dependencies if needed
Write-Host "📦 Checking dependencies..." -ForegroundColor Yellow
npm install --silent

# Start frontend on port 3000
Write-Host "🌐 Starting frontend on http://localhost:3000..." -ForegroundColor Green
npx next dev --port 3000
