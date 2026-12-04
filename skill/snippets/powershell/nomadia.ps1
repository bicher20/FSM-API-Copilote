<#
  Appel du Scheduler API Nomadia (v1) en PowerShell 7+ (Windows, macOS, Linux) — aucun module requis.
  Environnement de TEST par défaut. Clé : $env:NOMADIA_TEST_API_KEY (jamais dans un script versionné).
  Usage : ./nomadia.ps1 payload.json             (réponse complète enregistrée dans payload.response.json)
          ./nomadia.ps1 adresses.json -Geocode   ({"addresses":[…]})
#>
param([Parameter(Mandatory = $true)][string]$File, [switch]$Geocode)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$base = if ($env:NOMADIA_BASE_URL) { $env:NOMADIA_BASE_URL.TrimEnd('/') } else { 'https://scheduler-api-test.nomadia-app.com/api' }
$path = if ($Geocode) { '/v1/geocode' } else { '/v1/schedule' }
if (-not $env:NOMADIA_TEST_API_KEY) { Write-Output 'ERREUR — HTTP 0 code=no_key'; exit 2 }
$out = [IO.Path]::ChangeExtension($File, $null).TrimEnd('.') + '.response.json'
$status = 0; $content = ''
foreach ($attempt in 1..2) {   # une seule nouvelle tentative, sur 502/504/réseau
  try {
    $r = Invoke-WebRequest -Method Post -Uri "$base$path" -SkipHttpErrorCheck -TimeoutSec 90 `
         -Headers @{ 'x-api-key' = $env:NOMADIA_TEST_API_KEY } -ContentType 'application/json; charset=utf-8' `
         -Body ([IO.File]::ReadAllBytes((Resolve-Path $File)))
    $status = [int]$r.StatusCode; $content = $r.Content
  } catch { $status = 0; $content = '' }
  if ($status -in 0, 502, 504 -and $attempt -eq 1) { Start-Sleep -Seconds 1; continue }
  break
}
if ($content) { [IO.File]::WriteAllText($out, $content) }
$data = if ($content) { $content | ConvertFrom-Json } else { $null }
if ($status -eq 200) {
  if ($Geocode) { Write-Output "OK — géocodage : réponse dans $out" }
  else { Write-Output ("OK — jobs planifiés : {0}/{1} ; crédits : {2}" -f $data.summary.jobs_allocated, $data.summary.jobs_submitted, $data.usage.credits_consumed) }
} else {
  Write-Output ("ERREUR — HTTP {0} code={1}" -f $status, $data.code); exit 1
}
