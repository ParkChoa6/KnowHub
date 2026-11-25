[CmdletBinding()]
param([ValidateRange(1024, 65535)][int]$Port = 18080)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$keyDirectory = Join-Path $project '.local/keys'
$privateKey = Join-Path $keyDirectory 'private.pem'
$publicKey = Join-Path $keyDirectory 'public.pem'
$envFile = Join-Path $project '.env'

if ((Test-Path -LiteralPath $privateKey) -xor (Test-Path -LiteralPath $publicKey)) {
    throw "JWT key pair is incomplete in $keyDirectory"
}
if (-not (Test-Path -LiteralPath $privateKey)) {
    $openssl = (Get-Command openssl -ErrorAction Stop).Source
    New-Item -ItemType Directory -Path $keyDirectory -Force | Out-Null
    & $openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out $privateKey
    if ($LASTEXITCODE -ne 0) { throw 'JWT private key generation failed' }
    & $openssl pkey -in $privateKey -pubout -out $publicKey
    if ($LASTEXITCODE -ne 0) { throw 'JWT public key generation failed' }
}

if (-not (Test-Path -LiteralPath $envFile)) {
    @(
        "KNOWHUB_PORT=$Port"
        "MYSQL_ROOT_PASSWORD=$([Guid]::NewGuid().ToString('N'))"
        "MYSQL_PASSWORD=$([Guid]::NewGuid().ToString('N'))"
        "REDIS_PASSWORD=$([Guid]::NewGuid().ToString('N'))"
    ) | Set-Content -LiteralPath $envFile -Encoding ascii
}

Write-Output 'Local configuration and JWT keys are ready.'
