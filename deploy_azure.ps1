# One-command deploy of Chaupaal to Azure App Service (Linux, Python 3.12, Free F1).
# Run again any time to redeploy the latest commit.
#   powershell -ExecutionPolicy Bypass -File .\deploy_azure.ps1
param(
    [string]$AppName = "chaupaal-praveen",
    [string]$ResourceGroup = "chaupaal-rg",
    [string]$Location = "centralindia",
    [string]$Sku = "F1",
    [string]$Tenant = ""          # pass your directory (tenant) id if login needs MFA for it
)
# az prints warnings on stderr; Windows PowerShell would treat them as errors with 'Stop',
# so we keep 'Continue' and check $LASTEXITCODE after every important step instead.
$ErrorActionPreference = "Continue"

function Step($msg) { Write-Host "`n== $msg" -ForegroundColor Cyan }
function Fail($msg) { Write-Host "`nRUKA: $msg" -ForegroundColor Red; exit 1 }

# A freshly installed Azure CLI isn't on PATH in terminals that were already open
if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
    $env:Path = "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin;" + $env:Path
}

Step "1/5 Azure login"
az account show --output none 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Browser mein Azure login khulega, apne account se sign in kijiye..." -ForegroundColor Yellow
    if ($Tenant) { az login --tenant $Tenant --output none } else { az login --output none }
    if ($LASTEXITCODE -ne 0) { Fail "Azure login nahi hua." }
    az account show --output none 2>$null
    if ($LASTEXITCODE -ne 0) { Fail "Login hua par koi Azure subscription nahi mili." }
}
$sub = az account show --query name --output tsv
Write-Host "Subscription: $sub"

Step "2/5 Sirf saved (committed) code taiyaar kar rahe hain (.env / database / .venv nahi jayenge)"
$work = Join-Path $env:TEMP "chaupaal-deploy"
if (Test-Path $work) { Remove-Item $work -Recurse -Force }
New-Item -ItemType Directory $work | Out-Null
git archive --format=zip -o "$work\app.zip" HEAD
if ($LASTEXITCODE -ne 0) { Fail "git archive nahi bana." }
Expand-Archive "$work\app.zip" -DestinationPath "$work\app"
Remove-Item "$work\app.zip"

Step "3/5 Web App bana ke code bhej rahe hain (5-10 minute lag sakte hain)"
Push-Location "$work\app"
az webapp up --name $AppName --resource-group $ResourceGroup --location $Location `
    --runtime "PYTHON:3.12" --sku $Sku
$upCode = $LASTEXITCODE
Pop-Location
if ($upCode -ne 0) { Fail "Web App banane/deploy mein dikkat. Upar ka error dekhiye (naam pehle se liya ho to -AppName badliye)." }

Step "4/5 Settings laga rahe hain"
$secret = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 60 | ForEach-Object { [char]$_ })
az webapp config appsettings set --name $AppName --resource-group $ResourceGroup --output none --settings `
    SCM_DO_BUILD_DURING_DEPLOYMENT=true DEBUG=0 "SECRET_KEY=$secret" `
    "DATABASE_URL=sqlite:////home/data/chaupaal.sqlite3" MEDIA_ROOT=/home/data/media SERVE_MEDIA=1 DEMO_LOGIN=1
if ($LASTEXITCODE -ne 0) { Fail "App settings nahi lage." }
az webapp config set --name $AppName --resource-group $ResourceGroup --output none `
    --startup-file "bash startup.sh" --web-sockets-enabled true
if ($LASTEXITCODE -ne 0) { Fail "Startup command / web sockets set nahi hue." }

Step "5/5 Restart"
az webapp restart --name $AppName --resource-group $ResourceGroup
$url = "https://$AppName.azurewebsites.net"
Write-Host "`nHo gaya! Website: $url" -ForegroundColor Green
Write-Host "Pehli baar khulne mein 1-3 minute lag sakte hain (server sample data bana raha hota hai)." -ForegroundColor Yellow
