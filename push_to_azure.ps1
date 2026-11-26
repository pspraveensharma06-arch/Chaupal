# Push your latest commits to Azure DevOps (that also starts the CI/CD pipeline).
# Git asks for a password: paste your Azure Personal Access Token (nothing shows while you paste) and press Enter.
Write-Host "Azure pe push kar rahe hain (password = Azure token)..." -ForegroundColor Cyan
git -c credential.helper= push -u origin main
if ($LASTEXITCODE -ne 0) { Write-Host "Push nahi hua. Token sahi hai? Pehle 'git pull' to nahi chahiye?" -ForegroundColor Red; exit 1 }
Write-Host "Ho gaya! Azure DevOps -> Pipelines mein deploy chalta hua dikhega." -ForegroundColor Green
