# Rotate the ROOT_TOKEN: generate a fresh token, rewrite .env, restart the API.
# Bash twin: rotate-api-key.sh
param([string]$EnvFile = ".env")

if (-not (Test-Path $EnvFile)) { Write-Error "no $EnvFile found"; exit 1 }

# Create().GetBytes works on both Windows PowerShell 5.1 (.NET Framework, the
# Windows default) and PowerShell 7; the static ::Fill exists only on 7, so it
# would throw "no method 'Fill'" on the default shell
$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$newToken = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+','-').Replace('/','_')

Copy-Item $EnvFile "$EnvFile.bak"
$content = Get-Content $EnvFile
if ($content -match '^ROOT_TOKEN=') {
    $content = $content -replace '^ROOT_TOKEN=.*', "ROOT_TOKEN=$newToken"
} else {
    $content += "ROOT_TOKEN=$newToken"
}
Set-Content -Path $EnvFile -Value $content

Write-Host "ROOT_TOKEN rotated (backup in $EnvFile.bak)"
Write-Host "new token: $newToken"
Write-Host "restarting memory-api..."
docker compose up -d memory-api
Write-Host "done - distribute the new token and delete the backup"
