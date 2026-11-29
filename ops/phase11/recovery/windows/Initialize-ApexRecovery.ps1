#Requires -Version 5.1
[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Run this only on the approved Windows recovery laptop.' }
$Gpg = 'C:\Program Files\GnuPG\bin\gpg.exe'
if (-not (Test-Path -LiteralPath $Gpg -PathType Leaf)) { throw 'Verified native GnuPG executable is missing.' }
$GpgVersion = @(& $Gpg --version)
if ($LASTEXITCODE -ne 0 -or $GpgVersion.Count -eq 0 -or $GpgVersion[0] -ne 'gpg (GnuPG) 2.5.24') {
  throw 'Expected the operator-verified native GnuPG 2.5.24; stop before creating a recovery home.'
}
$Identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$Sid = $Identity.User.Value
if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA) -or $env:LOCALAPPDATA.StartsWith('\\')) { throw 'A local private Windows profile is required.' }
# Refuse links anywhere in the local profile path before creating private material.
$ProfilePath = [IO.DirectoryInfo]::new($env:LOCALAPPDATA)
while ($null -ne $ProfilePath) {
  if (($ProfilePath.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Local recovery path must not traverse a link or redirected directory.' }
  $ProfilePath = $ProfilePath.Parent
}
$Parent = Join-Path $env:LOCALAPPDATA 'ApexPOS-Recovery'
if (-not (Test-Path -LiteralPath $Parent)) { [void](New-Item -ItemType Directory -Path $Parent) }
if (((Get-Item -LiteralPath $Parent).Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Recovery parent must not be a link or redirected folder.' }
$Reference = 'windows-' + (Get-Date -Format 'yyyyMMddTHHmmss') + '-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$Root = Join-Path $Parent $Reference
if (Test-Path -LiteralPath $Root) { throw 'Refusing an existing recovery directory.' }
[void](New-Item -ItemType Directory -Path $Root)
# Dedicated local ACL; no existing GnuPG home, key, drive or backup is changed.
& icacls.exe $Root '/inheritance:r' '/grant:r' ('*' + $Sid + ':(OI)(CI)F') '*S-1-5-18:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Private directory ACL setup failed. Stop before generating a key.' }
$RootAcl = Get-Acl -LiteralPath $Root
if (-not $RootAcl.AreAccessRulesProtected) { throw 'Recovery directory still inherits permissions.' }
foreach ($Rule in $RootAcl.Access) {
  $RuleSid = $Rule.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value
  if ($RuleSid -notin @($Sid, 'S-1-5-18') -or $Rule.AccessControlType -ne 'Allow') {
    throw 'Unexpected recovery directory permissions. Stop before key generation.'
  }
}
$RecoveryGnuPgHome = Join-Path $Root 'gnupg'
[void](New-Item -ItemType Directory -Path $RecoveryGnuPgHome)
$Uid = 'ApexPOS dedicated backup recovery ' + $Reference
Write-Host 'GnuPG will open its native passphrase dialog. Choose a strong, nonempty passphrase.'
Write-Host 'Keep the passphrase on this laptop/in your approved password manager. Never paste it into chat or a command.'
Write-Host 'Cancel if native pinentry does not open. Do not use loopback, command-line passphrase options or an empty passphrase.'
& $Gpg --no-options --homedir $RecoveryGnuPgHome --rfc4880 --cert-digest-algo SHA512 --pinentry-mode ask --quick-generate-key $Uid rsa4096 'cert,sign' 2y
if ($LASTEXITCODE -ne 0) { throw 'Key generation did not complete. Existing material is retained; do not retry in this directory.' }
$Listing = @(& $Gpg --no-options --homedir $RecoveryGnuPgHome --batch --with-colons --with-fingerprint --with-subkey-fingerprint --list-keys)
if ($LASTEXITCODE -ne 0) { throw 'Public metadata check failed.' }
$Primaries = @($Listing | Where-Object { $_.StartsWith('pub:') })
$Fingerprints = @($Listing | Where-Object { $_.StartsWith('fpr:') })
if ($Primaries.Count -ne 1 -or $Fingerprints.Count -ne 1) { throw 'Expected one dedicated primary and no preexisting keys.' }
$Fingerprint = ($Fingerprints[0] -split ':')[9]
if ($Fingerprint -notmatch '^[A-F0-9]{40}$') { throw 'Invalid public fingerprint.' }
& $Gpg --no-options --homedir $RecoveryGnuPgHome --rfc4880 --cert-digest-algo SHA512 --pinentry-mode ask --quick-add-key $Fingerprint rsa4096 encr 2y
if ($LASTEXITCODE -ne 0) { throw 'Encryption subkey generation did not complete. Keep this directory for diagnosis.' }
$Listing = @(& $Gpg --no-options --homedir $RecoveryGnuPgHome --batch --with-colons --with-fingerprint --with-subkey-fingerprint --list-keys $Fingerprint)
if ($LASTEXITCODE -ne 0) { throw 'Encryption metadata check failed.' }
$Subs = @($Listing | Where-Object { $_.StartsWith('sub:') })
if ($Subs.Count -ne 1 -or ($Subs[0] -split ':')[11] -notmatch 'e') { throw 'Expected one encryption subkey.' }
$Fingerprints = @($Listing | Where-Object { $_.StartsWith('fpr:') })
if ($Fingerprints.Count -ne 2) { throw 'Expected primary and encryption-subkey fingerprints.' }
$EncryptionFingerprint = ($Fingerprints[1] -split ':')[9]
if ($EncryptionFingerprint -notmatch '^[A-F0-9]{40}$' -or $EncryptionFingerprint -eq $Fingerprint) { throw 'Invalid encryption subkey fingerprint.' }
# Check native local key-store protection without exporting or printing secret material.
$KeyDirectory = Join-Path $RecoveryGnuPgHome 'private-keys-v1.d'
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
& $Gpg --no-options --homedir $RecoveryGnuPgHome --batch --armor --output $Public --export $Fingerprint
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $Public)) { throw 'Public export failed.' }
$PublicHash = (Get-FileHash -LiteralPath $Public -Algorithm SHA256).Hash.ToLowerInvariant()
$Metadata = [ordered]@{
  schema='apex-new-windows-recipient-v1'; created_utc=[DateTime]::UtcNow.ToString('o')
  custody_reference=$Reference; primary_fingerprint=$Fingerprint; encryption_fingerprint=$EncryptionFingerprint
  public_export_sha256=$PublicHash; private_material_exported=$false
  gpg_binary_sha256=(Get-FileHash -LiteralPath $Gpg -Algorithm SHA256).Hash.ToLowerInvariant()
  gpg_version=$GpgVersion[0]
  initializer_sha256=(Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant()
  private_keystore_protection_verified=$true; native_pinentry_witness='OWNER_MUST_CONFIRM'
  functional_decryption_verified=$false; second_independent_copy_verified=$false; full_restore_verified=$false
}
$Metadata | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $Root 'PUBLIC-RECIPIENT.json') -Encoding UTF8
Write-Host ''
Write-Host ('Recovery home (keep local): ' + $RecoveryGnuPgHome)
Write-Host ('Custody reference: ' + $Reference)
Write-Host ('PUBLIC primary fingerprint: ' + $Fingerprint)
Write-Host ('PUBLIC encryption fingerprint: ' + $EncryptionFingerprint)
Write-Host ('PUBLIC export SHA256: ' + $PublicHash)
Write-Host ('Public files to transfer: ' + $Public + ' and PUBLIC-RECIPIENT.json')
Write-Host 'Keep the gnupg directory and passphrase private on this laptop. Do not upload them.'
Write-Host 'This creates no backup, proves no restore and establishes no second custody copy yet.'
