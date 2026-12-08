# Prime Pulse Clips Studio - PowerShell Engine Starter (Local Only)
$FactoryDir = "C:\Users\muham\Documents\jarvis\workspace\youtube_factory"
Set-Location $FactoryDir

Write-Host "=======================================================" -ForegroundColor Cyan
Write-Host "🚀 STARTING PRIME PULSE CLIPS AUTONOMOUS STUDIO (LOCAL ONLY)" -ForegroundColor Cyan
Write-Host "=======================================================" -ForegroundColor Cyan

Write-Host "[1/2] Starting Approval Dashboard and 24/7 Watchdog..." -ForegroundColor Yellow
Start-Process python -ArgumentList "approval_dashboard.py" -WorkingDirectory $FactoryDir

Write-Host "[2/2] Starting 2-Way Interactive Telegram Bot Daemon..." -ForegroundColor Yellow
Start-Process python -ArgumentList "telegram_bot_daemon.py" -WorkingDirectory $FactoryDir

Write-Host "`n=======================================================" -ForegroundColor Green
Write-Host "✅ ALL STUDIO ENGINES ARE ONLINE (STRICTLY LOCAL HOST)!" -ForegroundColor Green
Write-Host "   - Local Dashboard: http://localhost:5050" -ForegroundColor White
Write-Host "   - Telegram Bot:    @PrimePulseClipsbot" -ForegroundColor White
Write-Host "=======================================================" -ForegroundColor Green
