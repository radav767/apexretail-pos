# Minimum Windows recovery tools — 29 November 2026

**PAUSED / superseded as a release dependency:** user29 November requires organization-owned recovery independent of any laptop/person. This laptop is an optional workstation; do not continue this key ceremony or framework. Follow the [finite release decision](PHASE11-LIMITED-RELEASE-DECISION-2026-11-29.md). Historical instructions/evidence below are preserved, not current work or acceptance.

**Update:** operator has verified native GnuPG2.5.24 at `C:\Program Files\GnuPG\bin\gpg.exe`; no key generated/imported. Installation instructions below are retained for provenance, not a request to reinstall. Proceed with the [hash-pinned dedicated-home key ceremony](PHASE11-WINDOWS-KEY-CEREMONY-2026-11-29.md); portable PostgreSQL staging remains pending.

Operator confirms push through775c4cd. GPG/Docker unavailable; both WSL checks report “The Windows Subsystem for Linux is not installed.” SSH/SCP commands exist, but authenticated server access/host identity are unverified. No laptop installation, key generation or settings change has occurred. This document prepares operator actions; Linux cannot perform or attest them.

Use native **Gpg4win5.1.2** for laptop-only key custody and **PostgreSQL16.16-2 portable x64 binaries** for a separately commissioned restore cluster. WSL, Docker, Python, pgAdmin and a persistent database service are not required by this plan. Native Windows restore execution remains untested; do not treat tool installation as backup or restore acceptance. PostgreSQL16 is a restore target for qualification, not authorization to major-upgrade production.

## 1. Check the platform before installing

Open ordinary **Windows PowerShell**, not an elevated shell, and run:

```powershell
[pscustomobject]@{
  WindowsVersion = [Environment]::OSVersion.Version.ToString()
  Is64BitProcess = [Environment]::Is64BitProcess
  Architecture = $env:PROCESSOR_ARCHITECTURE
}
```

Continue only on Windows10 build17763/1809 or later or Windows11, using a64-bit AMD64 PowerShell process. ARM64/32-bit/older Windows need a separately qualified package; do not force these installers or enable emulation. Gpg4win lists these supported Windows versions; OS security/support qualification remains separate. No username, hostname, product key or system inventory is requested. [Official requirements](https://www.gpg4win.org/system-requirements.html).

## 2. Install the key-custody tool only

1. In a browser open the [official Gpg4win download page](https://www.gpg4win.org/get-gpg4win.html). Download **gpg4win-5.1.2.exe** to Downloads. Do not run it yet. No donation/payment is required for this release workflow. Direct official file: <https://files.gpg4win.org/gpg4win-5.1.2.exe>.
2. Verify the saved file in PowerShell. If your browser used another location, change only `$GpgInstaller` to that local file. This block does not execute it:

```powershell
$GpgInstaller = Join-Path $env:USERPROFILE 'Downloads\gpg4win-5.1.2.exe'
$ExpectedGpgHash = '6bd36865f951c299e559ecb891f22e19b6fa0f4dfedc596f73d259f8365408eb'
if ((Get-FileHash -LiteralPath $GpgInstaller -Algorithm SHA256).Hash.ToLowerInvariant() -ne $ExpectedGpgHash) {
  throw 'STOP: Gpg4win installer checksum differs.'
}
$GpgSignature = Get-AuthenticodeSignature -LiteralPath $GpgInstaller
if ($GpgSignature.Status -ne 'Valid' -or $null -eq $GpgSignature.SignerCertificate) {
  throw 'STOP: Windows did not validate the installer signature.'
}
$CertHasher = [Security.Cryptography.SHA256]::Create()
try {
  $SignerHash = ([BitConverter]::ToString($CertHasher.ComputeHash($GpgSignature.SignerCertificate.RawData))).Replace('-','').ToLowerInvariant()
} finally { $CertHasher.Dispose() }
if ($SignerHash -ne 'cd5616b8ee4cf0eb90457e14e9892a6ebc26b5d3665903ee13cf1ece79700e2a') {
  throw 'STOP: signing certificate differs from the reviewed publisher certificate.'
}
'Gpg4win package hash and Windows signature verified; installer has NOT run.'
```

The file SHA256 and signing-certificate SHA256 above are distinct public pins, verified from the [official integrity page](https://www.gpg4win.org/package-integrity.html) on29 November. Publisher is **g10 Code GmbH**. If checksum/signature/certificate validation fails or a newer version replaces it, stop and report only that condition; do not disable signature validation or substitute a new hash silently. Timestamped signing and live certificate trust are judged by Windows, not invented here.

3. Run that verified installer from File Explorer. Accept UAC only for the expected publisher. Keep **GnuPG** and **Kleopatra**; leave optional Outlook/mail, Explorer, browser and office integrations unselected where offered. Use the installer defaults for paths. Do not create/import keys or configure email during setup. Do not change PowerShell execution policy. This is the sole native installation now requested.
4. Close/reopen PowerShell and check:

```powershell
gpg --version
```

Return only the first GnuPG version line and whether installation completed. The GnuPG component version can differ from the Gpg4win installer version. If `gpg` is not found, report that; do not edit system PATH speculatively or run a different existing executable. No `--list-secret-keys`, private files, user paths or passphrases are requested.

## 3. Stage the restore tools without a service or database

This can follow the Gpg4win check. Download **postgresql-16.16-2-windows-x64-binaries.zip** from the [EDB binary archive page](https://www.enterprisedb.com/download-postgresql-binaries), linked by the [PostgreSQL Windows page](https://www.postgresql.org/download/windows/). Direct vendor file: <https://get.enterprisedb.com/postgresql/postgresql-16.16-2-windows-x64-binaries.zip>. Use the **ZIP**, not the `.exe` service installer. EDB explicitly provides binaries for expert-managed installation; this workflow supplies the separate isolation procedure before starting them.

In ordinary PowerShell:

```powershell
$PgArchive = Join-Path $env:USERPROFILE 'Downloads\postgresql-16.16-2-windows-x64-binaries.zip'
$ExpectedPgHash = 'add1de261b150e6923266abee293f05050795e73f5356158aee4221a2170c073'
if ((Get-FileHash -LiteralPath $PgArchive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $ExpectedPgHash) {
  throw 'STOP: PostgreSQL archive checksum differs.'
}
$RecoveryTools = Join-Path $env:LOCALAPPDATA ('ApexPOS-RecoveryTools-' + [Guid]::NewGuid().ToString('N'))
if (Test-Path -LiteralPath $RecoveryTools) { throw 'STOP: destination already exists.' }
Expand-Archive -LiteralPath $PgArchive -DestinationPath $RecoveryTools -ErrorAction Stop
$PgBin = Join-Path $RecoveryTools 'pgsql\bin'
& (Join-Path $PgBin 'pg_restore.exe') --version
if ($LASTEXITCODE -ne 0) { throw 'STOP: pg_restore did not run.' }
& (Join-Path $PgBin 'postgres.exe') --version
if ($LASTEXITCODE -ne 0) { throw 'STOP: postgres did not run.' }
```

Expected both PostgreSQL16.16. Save `$RecoveryTools` **locally** for the next step. The SHA256 comes from the [vendor checksum file](https://get.enterprisedb.com/postgresql/postgresql-16.16-2-windows-x64-binaries.zip.sha256). No registry/PATH change, service registration, cluster initialization, port listening or firewall change is made by these commands. If runtime libraries are missing, stop and report the DLL/error name only; qualify Microsoft's official runtime prerequisite rather than downloading loose DLLs. If archiving is blocked by policy or disk space is insufficient, retain the download and report the condition; do not bypass policy or overwrite another installation.

## 4. Separate key ceremony, capture and actual restore

After verified native GnuPG availability, transfer the reviewed initializer via the established public-source channel and verify its exact source hash before local execution. `ops/phase11/recovery/windows/Initialize-ApexRecovery.ps1` creates an exclusive private Windows-local home with owner/SYSTEM ACL, native protected pinentry, dedicated RSA4096 primary+encryption subkey and public exports only. No execution-policy bypass; script restriction requires a reviewed native-GUI equivalent. Its native execution is not yet accepted. Do not use an email identity or existing key/home, launch Kleopatra's default-key wizard, or silently change algorithms. Stop after installation now; no private key is requested in chat.

Keep private material/passphrase on Windows, outside Git, shared/synced folders and all server backup directories. The server receives only the public export plus independently compared fingerprints/hash. Confirm challenge decryption before using the recipient for a genuine capture. An actual protected second recovery copy on the approved device and tested independent unlock/retrieval are still needed; naming it is not custody proof.

The source workflow must capture DB and canonical controls under one exported read-only snapshot, plus protected configuration/media/recovery metadata with encrypted secret-bearing manifests. All producer/encryption exit codes, immutable media bindings and ciphertext hashes must validate before publishing completion. Public recipient alone is insufficient; capture/pull/restore/recurring tooling commissioning remains open.

After encrypted transfer and authenticated checksum verification, restore into a **new disposable cluster/destination**, not an existing database, service or production mount. Before decryption/restore: qualify capacity, private ACL/encrypted-volume protection, native socket/HBA behavior, no external listener and actual outbound-provider isolation; disconnect networking for the restore drill if no verified process isolation is available. Do not run `initdb`, `pg_ctl`, `pg_restore`, application code, recovered configuration or providers yet. Do not load production LOGIN secrets/roles. Restore uses reviewed owner/ACL mapping; never `--clean` or `--create` against another cluster. An offline socket-only Windows cluster remains to be tested rather than assumed from Linux behavior.

Prove full original-row/control agreement, preserved revocations/queues/document bytes and restored config/media hashes in isolation. Only sanitized hashes/status/custody references leave the laptop. No plaintext dump, customer records, private key or passphrase is returned. Restoration cannot contact production/providers or enable any application worker. Recurring source replacement must use the existing one timer, preserve all old copies, surface failures and separately verify laptop/second-device readback. Nothing is scheduled by these installation steps.

Installation completion is not decryption, custody, backup or restore evidence. Production and Super Admin remain HOLD/closed while required gates fail. Real provider actions/messages/payouts and APK publication remain excluded.
