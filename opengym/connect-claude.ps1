# Connects openGym to Claude Code. Paste the API token when asked (hidden). Run: powershell -ExecutionPolicy Bypass -File C:\ServerData\Stacks\opengym\connect-claude.ps1
$claude = if (Get-Command claude -EA 0) { "claude" } else { "$env:USERPROFILE\.local\bin\claude.exe" }
$origin = ((Get-Content (Join-Path $PSScriptRoot '.env')) -match '^ORIGIN=' | Select-Object -First 1) -replace '^ORIGIN=',''
$url = "$($origin.Trim())/mcp"
$sec = Read-Host 'Paste your openGym API token (hidden)' -AsSecureString
$tok = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)).Trim()
if ($tok -notlike 'ogt_*') { Write-Host 'That does not look like an openGym token (it starts with ogt_). Nothing changed.'; exit 1 }
$body = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"setup-check","version":"1"}}}'
try {
  $r = Invoke-WebRequest $url -Method Post -Body $body -UseBasicParsing -TimeoutSec 15 -Headers @{ Authorization = "Bearer $tok"; Accept = 'application/json, text/event-stream' } -ContentType 'application/json'
  Write-Host "Token works (HTTP $($r.StatusCode))."
} catch {
  $code = $_.Exception.Response.StatusCode.value__
  Write-Host "openGym refused the token (HTTP $code). Make a new one in Settings > Integrations > API tokens. Nothing changed."; exit 1
}
& $claude mcp remove opengym --scope user 2>$null | Out-Null
& $claude mcp add --transport http --scope user opengym $url --header "Authorization: Bearer $tok" | Out-Null
$tok = $null
if (& $claude mcp list 2>$null | Select-String 'opengym') { Write-Host 'Done. openGym is connected to Claude Code. Start a new session and paste the prompt.' }
else { Write-Host 'The token works but adding it to Claude Code failed. Is the claude command installed?'; exit 1 }
