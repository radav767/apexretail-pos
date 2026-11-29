#Requires -Version 5.1
[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Run this only on the approved Windows recovery laptop.' }
$Gpg = (Get-Command gpg.exe -ErrorAction Stop).Source
$Identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$Sid = $Identity.User.Value
if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA) -or $env:LOCALAPPDATA.StartsWith('\\')) { throw 'A local private Windows profile is required.' }
$Parent = Join-Path $env:LOCALAPPDATA 'ApexPOS-Recovery'
if (-not (Test-Path -LiteralPath $Parent)) { [void](New-Item -ItemType Directory -Path $Parent) }
if (((Get-Item -LiteralPath $Parent).Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Recovery parent must not be a link or redirected folder.' }
$Reference = 'windows-' + (Get-Date -Format 'yyyyMMddTHHmmss') + '-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$Root = Join-Path $Parent $Reference
if (Test-Path -LiteralPath $Root) { throw 'Refusing an existing recovery directory.' }
[void](New-Item -ItemType Directory -Path $Root)
# Dedicated local ACL; no existing GnuPG home, key, drive or backup is changed.
& icacls.exe $Root '/inheritance:r' '/grant:r' ($Sid + ':(OI)(CI)F') '*S-1-5-18:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Private directory ACL setup failed. Stop before generating a key.' }
$Home = Join-Path $Root 'gnupg'
[void](New-Item -ItemType Directory -Path $Home)
$Uid = 'ApexPOS dedicated backup recovery ' + $Reference
Write-Host 'GnuPG will open its native passphrase dialog. Choose a strong, nonempty passphrase.'
Write-Host 'Keep the passphrase on this laptop/in your approved password manager. Never paste it into chat or a command.'
Write-Host 'Cancel if native pinentry does not open. Do not use loopback, command-line passphrase options or an empty passphrase.'
& $Gpg --no-options --homedir $Home --rfc4880 --cert-digest-algo SHA512 --pinentry-mode ask --quick-generate-key $Uid rsa4096 'cert,sign' 2y
if ($LASTEXITCODE -ne 0) { throw 'Key generation did not complete. Existing material is retained; do not retry in this directory.' }
$Listing = @(& $Gpg --no-options --homedir $Home --batch --with-colons --with-fingerprint --with-subkey-fingerprint --list-keys)
if ($LASTEXITCODE -ne 0) { throw 'Public metadata check failed.' }
$Primaries = @($Listing | Where-Object { $_.StartsWith('pub:') })
$Fingerprints = @($Listing | Where-Object { $_.StartsWith('fpr:') })
if ($Primaries.Count -ne 1 -or $Fingerprints.Count -ne 1) { throw 'Expected one dedicated primary and no preexisting keys.' }
$Fingerprint = ($Fingerprints[0] -split ':')[9]
if ($Fingerprint -notmatch '^[A-F0-9]{40}$') { throw 'Invalid public fingerprint.' }
& $Gpg --no-options --homedir $Home --rfc4880 --cert-digest-algo SHA512 --pinentry-mode ask --quick-add-key $Fingerprint rsa4096 encr 2y
if ($LASTEXITCODE -ne 0) { throw 'Encryption subkey generation did not complete. Keep this directory for diagnosis.' }
$Listing = @(& $Gpg --no-options --homedir $Home --batch --with-colons --with-fingerprint --with-subkey-fingerprint --list-keys $Fingerprint)
if ($LASTEXITCODE -ne 0) { throw 'Encryption metadata check failed.' }
$Subs = @($Listing | Where-Object { $_.StartsWith('sub:') })
if ($Subs.Count -ne 1 -or ($Subs[0] -split ':')[11] -notmatch 'e') { throw 'Expected one encryption subkey.' }
$Fingerprints = @($Listing | Where-Object { $_.StartsWith('fpr:') })
if ($Fingerprints.Count -ne 2) { throw 'Expected primary and encryption-subkey fingerprints.' }
$EncryptionFingerprint = ($Fingerprints[1] -split ':')[9]
# Check native local key-store protection without exporting or printing secret material.
$KeyDirectory = Join-Path $Home 'private-keys-v1.d'
$KeyFiles = @(Get-ChildItem -LiteralPath $KeyDirectory -Filter '*.key' -File)
if ($KeyFiles.Count -ne 2) { throw 'Expected two private key-store files; stop for local review.' }
foreach ($KeyFile in $KeyFiles) {
  $PrivateHeader = [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($KeyFile.FullName))
  if ($PrivateHeader -notmatch '(?m)^(?:Key:\s*)?\(protected-private-key[\s(]') {
    $PrivateHeader = $null
    throw 'Private-key protection was not confirmed. Do not transfer any private files; retain this directory for local review.'
  }
  $PrivateHeader = $null
}
$Public = Join-Path $Root 'public-recipient.asc'
& $Gpg --no-options --homedir $Home --batch --armor --output $Public --export $Fingerprint
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $Public)) { throw 'Public export failed.' }
$PublicHash = (Get-FileHash -LiteralPath $Public -Algorithm SHA256).Hash.ToLowerInvariant()
$Metadata = [ordered]@{
  schema='apex-new-windows-recipient-v1'; created_utc=[DateTime]::UtcNow.ToString('o')
  custody_reference=$Reference; primary_fingerprint=$Fingerprint; encryption_fingerprint=$EncryptionFingerprint
  public_export_sha256=$PublicHash; private_material_exported=$false
  gpg_binary_sha256=(Get-FileHash -LiteralPath $Gpg -Algorithm SHA256).Hash.ToLowerInvariant()
  initializer_sha256=(Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant()
  private_keystore_protection_verified=$true; native_pinentry_witness='OWNER_MUST_CONFIRM'
  functional_decryption_verified=$false; second_independent_copy_verified=$false; full_restore_verified=$false
}
$Metadata | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $Root 'PUBLIC-RECIPIENT.json') -Encoding UTF8
Write-Host ''
Write-Host ('Custody reference: ' + $Reference)
Write-Host ('PUBLIC primary fingerprint: ' + $Fingerprint)
Write-Host ('PUBLIC encryption fingerprint: ' + $EncryptionFingerprint)
Write-Host ('PUBLIC export SHA256: ' + $PublicHash)
Write-Host ('Public files to transfer: ' + $Public + ' and PUBLIC-RECIPIENT.json')
Write-Host 'Keep the gnupg directory and passphrase private on this laptop. Do not upload them.'
Write-Host 'This creates no backup, proves no restore and establishes no second custody copy yet.'
