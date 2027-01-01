# Run in PowerShell 7 on Windows. Never launches or modifies the candidate.
param(
    [Parameter(Mandatory)][string]$Path,
    [Parameter(Mandatory)][ValidatePattern('\A[0-9a-fA-F]{64}\z')][string]$FileSha256,
    [Parameter(Mandatory)][ValidatePattern('\A[0-9a-fA-F]{64}\z')][string]$CertificateSha256
)
$ErrorActionPreference = 'Stop'
if (-not $IsWindows -or $Path -notmatch '^[A-Za-z]:[\\/]') {
    throw 'Use an absolute Windows path on a local drive.'
}
$file = Get-Item -LiteralPath $Path
if ($file.Name -ne 'DIP-Setup.exe' -or $file.PSIsContainer -or
    ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
    $file.Length -lt 1 -or $file.Length -gt 64MB) {
    throw 'Invalid installer file.'
}
# Keep the candidate read-only throughout both checks. Never launch it here.
$stream = [System.IO.File]::Open($file.FullName, 'Open', 'Read', 'Read')
try {
    $hash = (Get-FileHash -InputStream $stream -Algorithm SHA256).Hash
    if ($hash -ne $FileSha256) { throw 'Release hash mismatch.' }
    $signature = Get-AuthenticodeSignature -LiteralPath $file.FullName
    if ($signature.Status -ne 'Valid' -or $signature.SignatureType -ne 'Authenticode' -or
        $null -eq $signature.SignerCertificate) {
        throw 'Windows publisher verification failed.'
    }
    $pin = $signature.SignerCertificate.GetCertHashString([Security.Cryptography.HashAlgorithmName]::SHA256)
    if ($pin -ne $CertificateSha256) { throw 'Publisher certificate mismatch.' }
} finally {
    $stream.Dispose()
}
'Windows signature and both SHA-256 pins matched. Check the detached release separately.'
