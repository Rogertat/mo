# Start Servers Script for Accelerator XDR Web App
# This script starts both the FastAPI backend and Next.js frontend

Write-Host "🚀 Starting Accelerator XDR Web App Servers" -ForegroundColor Green
Write-Host "=" * 50 -ForegroundColor Green

# Check if ports are available
function Test-Port {
    param([int]$Port)
    $result = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue
    return $result -ne $null
}

# Check backend port (8000)
if (Test-Port -Port 8000) {
    Write-Host "⚠️  Port 8000 is already in use. Please stop the existing process or use a different port." -ForegroundColor Yellow
    Write-Host "You can find the process using: netstat -ano | findstr :8000" -ForegroundColor Gray
}

# Check frontend port (3000)
if (Test-Port -Port 3000) {
    Write-Host "⚠️  Port 3000 is already in use. Please stop the existing process or use a different port." -ForegroundColor Yellow
    Write-Host "You can find the process using: netstat -ano | findstr :3000" -ForegroundColor Gray
}

Write-Host ""

# Function to start backend
function Start-Backend {
    Write-Host "🔧 Starting FastAPI Backend Server..." -ForegroundColor Blue
    Write-Host "📂 Backend Directory: .\backend" -ForegroundColor Gray
    Write-Host "🌐 Backend URL: http://localhost:8000" -ForegroundColor Gray
    Write-Host "📝 API Docs: http://localhost:8000/docs" -ForegroundColor Gray
    Write-Host ""
    
    Set-Location backend
    try {
        # Check if virtual environment exists
        if (Test-Path "venv\Scripts\activate.ps1") {
            Write-Host "🐍 Activating virtual environment..." -ForegroundColor Cyan
            & .\venv\Scripts\activate.ps1
        } elseif (Test-Path ".venv\Scripts\activate.ps1") {
            Write-Host "🐍 Activating virtual environment..." -ForegroundColor Cyan
            & .\.venv\Scripts\activate.ps1
        } else {
            Write-Host "⚠️  No virtual environment found. Using global Python." -ForegroundColor Yellow
        }
        
        # Start the FastAPI server
        Write-Host "🚀 Launching uvicorn server..." -ForegroundColor Green
        uvicorn app:app --host 0.0.0.0 --port 8000 --reload
    }
    catch {
        Write-Host "❌ Error starting backend: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host "💡 Make sure you have Python and uvicorn installed." -ForegroundColor Yellow
        Write-Host "💡 Try: pip install uvicorn fastapi sqlmodel" -ForegroundColor Yellow
    }
    finally {
        Set-Location ..
    }
}

# Function to start frontend
function Start-Frontend {
    Write-Host "⚛️  Starting Next.js Frontend Server..." -ForegroundColor Blue
    Write-Host "📂 Frontend Directory: .\frontend" -ForegroundColor Gray
    Write-Host "🌐 Frontend URL: http://localhost:3000" -ForegroundColor Gray
    Write-Host ""
    
    Set-Location frontend
    try {
        # Check if node_modules exists
        if (-not (Test-Path "node_modules")) {
            Write-Host "📦 Installing dependencies..." -ForegroundColor Cyan
            npm install
        }
        
        # Start the Next.js development server
        Write-Host "🚀 Launching Next.js dev server..." -ForegroundColor Green
        npm run dev
    }
    catch {
        Write-Host "❌ Error starting frontend: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host "💡 Make sure you have Node.js and npm installed." -ForegroundColor Yellow
        Write-Host "💡 Try: npm install" -ForegroundColor Yellow
    }
    finally {
        Set-Location ..
    }
}

# Ask user which servers to start
Write-Host "🔧 Server Startup Options:" -ForegroundColor Cyan
Write-Host "1. Start Backend Only (FastAPI - Port 8000)" -ForegroundColor White
Write-Host "2. Start Frontend Only (Next.js - Port 3000)" -ForegroundColor White
Write-Host "3. Start Both Servers (Recommended)" -ForegroundColor White
Write-Host "4. Manual Instructions" -ForegroundColor White
Write-Host ""

$choice = Read-Host "Enter your choice (1-4)"

switch ($choice) {
    "1" {
        Start-Backend
    }
    "2" {
        Start-Frontend
    }
    "3" {
        Write-Host "🚀 Starting both servers..." -ForegroundColor Green
        Write-Host "⚠️  This will open two terminal windows. Close this script window after both start." -ForegroundColor Yellow
        Write-Host ""
        
        # Start backend in new PowerShell window
        Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; Write-Host '🔧 Backend Server Starting...' -ForegroundColor Blue; cd backend; if (Test-Path 'venv\Scripts\activate.ps1') { .\venv\Scripts\activate.ps1 } elseif (Test-Path '.venv\Scripts\activate.ps1') { .\.venv\Scripts\activate.ps1 }; uvicorn app:app --host 0.0.0.0 --port 8000 --reload"
        
        # Wait a moment for backend to start
        Start-Sleep -Seconds 3
        
        # Start frontend in new PowerShell window
        Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; Write-Host '⚛️ Frontend Server Starting...' -ForegroundColor Blue; cd frontend; npm run dev"
        
        Write-Host "✅ Both servers started in separate windows!" -ForegroundColor Green
        Write-Host "🌐 Backend: http://localhost:8000" -ForegroundColor Cyan
        Write-Host "🌐 Frontend: http://localhost:3000" -ForegroundColor Cyan
        Write-Host "📝 API Docs: http://localhost:8000/docs" -ForegroundColor Cyan
        Write-Host ""
        Write-Host "Press any key to exit this script..." -ForegroundColor Gray
        $null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
    }
    "4" {
        Write-Host ""
        Write-Host "📋 Manual Server Startup Instructions:" -ForegroundColor Cyan
        Write-Host "=" * 40 -ForegroundColor Gray
        Write-Host ""
        Write-Host "🔧 Backend (FastAPI):" -ForegroundColor Blue
        Write-Host "1. Open a new terminal" -ForegroundColor White
        Write-Host "2. cd backend" -ForegroundColor Gray
        Write-Host "3. Activate virtual environment (if you have one):" -ForegroundColor White
        Write-Host "   .\venv\Scripts\activate (Windows)" -ForegroundColor Gray
        Write-Host "   source venv/bin/activate (Linux/Mac)" -ForegroundColor Gray
        Write-Host "4. uvicorn app:app --host 0.0.0.0 --port 8000 --reload" -ForegroundColor Gray
        Write-Host ""
        Write-Host "⚛️  Frontend (Next.js):" -ForegroundColor Blue
        Write-Host "1. Open another terminal" -ForegroundColor White
        Write-Host "2. cd frontend" -ForegroundColor Gray
        Write-Host "3. npm install (first time only)" -ForegroundColor Gray
        Write-Host "4. npm run dev" -ForegroundColor Gray
        Write-Host ""
        Write-Host "🌐 URLs:" -ForegroundColor Green
        Write-Host "Backend: http://localhost:8000" -ForegroundColor Cyan
        Write-Host "Frontend: http://localhost:3000" -ForegroundColor Cyan
        Write-Host "API Docs: http://localhost:8000/docs" -ForegroundColor Cyan
    }
    default {
        Write-Host "❌ Invalid choice. Please run the script again and choose 1-4." -ForegroundColor Red
    }
}

Write-Host ""
Write-Host "🎉 Script completed!" -ForegroundColor Green 