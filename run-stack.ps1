# Vercel (мини-приложение) + Docker (боты и nginx на :3333)
$ErrorActionPreference = "Continue"
$Root = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
Set-Location $Root

Write-Host "`n=== Mini App -> Vercel ===" -ForegroundColor Cyan
try {
    if ($env:VERCEL_TOKEN) {
        npx --yes vercel@latest deploy --prod --yes --token $env:VERCEL_TOKEN
    } else {
        npx --yes vercel@latest deploy --prod --yes
    }
} catch {
    Write-Host "Vercel: $($_.Exception.Message)" -ForegroundColor Yellow
    Write-Host "Подсказка: npx vercel login  или  `$env:VERCEL_TOKEN = '...' из https://vercel.com/account/tokens" -ForegroundColor Gray
}

Write-Host "`n=== Боты + nginx (Docker) ===" -ForegroundColor Cyan
if (Get-Command docker -ErrorAction SilentlyContinue) {
    docker compose -f "$Root\docker-compose.yml" up -d --build
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Готово: http://localhost:3333 — статика; user-bot и admin-bot запущены." -ForegroundColor Green
    }
} else {
    Write-Host "Docker не в PATH. Установите Docker Desktop и перезапустите терминал." -ForegroundColor Yellow
}
