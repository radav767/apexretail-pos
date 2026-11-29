# Dedicated Windows recovery key ceremony — 29 November 2026

**PAUSED / superseded as a release dependency:** user29 November requires organization-owned recovery independent of any laptop/person. This laptop is an optional workstation; do not continue this key ceremony or framework. Follow the [finite release decision](PHASE11-LIMITED-RELEASE-DECISION-2026-11-29.md). Historical instructions/evidence below are preserved, not current work or acceptance.

**Current path:** exact source hash matched, but Windows blocked execution with PSSecurityException/UnauthorizedAccess. Script did not run; no key/pinentry/policy change. Do not retry through inline/encoded/other-shell script execution or change policy. Use the [reviewed native GUI alternative](PHASE11-WINDOWS-GUI-RECOVERY-2026-11-29.md). The prior pinned source/invocation below is historical preparation, not the next execution request.

Operator verifies **gpg (GnuPG)2.5.24**, executable **C:\Program Files\GnuPG\bin\gpg.exe**. No recovery key generated/imported. This records the operator's native version check, not a witnessed ceremony, key protection, challenge decryption, custody, backup or restore result. Portable PostgreSQL staging remains unreported.

## Exact source and invocation

Download [Initialize-ApexRecovery.ps1](../ops/phase11/recovery/windows/Initialize-ApexRecovery.ps1) unchanged into **Downloads**. Use the current original file, not an older dated ZIP, copy/paste reconstruction or editor-resaved CRLF variant. The exact bytes are pinned by SHA256:

`9ea80bcb50f4570634de9977e51946c34d4d241d6f68d4dc4368e3ded0831ea6`

Open ordinary Windows PowerShell as your own Windows account. Do not elevate or enable transcription/debugging for this ceremony. Verify then invoke:

```powershell
$ErrorActionPreference = 'Stop'
$InitializerPath = Join-Path $env:USERPROFILE 'Downloads\Initialize-ApexRecovery.ps1'
$ExpectedInitializerHash = '9ea80bcb50f4570634de9977e51946c34d4d241d6f68d4dc4368e3ded0831ea6'
if ((Get-FileHash -LiteralPath $InitializerPath -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant() -ne $ExpectedInitializerHash) {
  throw 'STOP: initializer bytes differ from the reviewed file.'
}
& $InitializerPath
```

The script binds the verified executable path and exact first version line2.5.24; it does not search PATH or use the default GnuPG home for key operations. It creates a new local `%LOCALAPPDATA%\ApexPOS-Recovery\windows-<date>-<random>\gnupg` home. Reparse-point ancestry and preexisting target checks run before generation; the new root has inheritance disabled and only current-user/SYSTEM access rules, checked before private files are created. Every key command explicitly uses `--no-options --homedir $RecoveryGnuPgHome`. No application/user credentials or old GnuPG homes are changed.

**Enter the strong nonempty passphrase only in native pinentry.** Do not type it into PowerShell/chat/files. Cancel if no native prompt appears. Two interactive calls create a dedicated v4 RSA4096 certification/signing primary and RSA4096 encryption subkey, both2-year expiry. No batch/loopback/passphrase arguments, private-key export or old-key import. Native protected-private-key store markers must pass locally before public export. Actual prompt/protection/unlock must be confirmed on Windows; Linux parser checks cannot establish them. If script policy blocks execution, stop and report the policy error; do not change policy, bypass it or execute reconstructed script text. If generation fails, retain the newly created directory; do not rerun blindly or delete evidence.

## Return public evidence only

The initializer prints a local recovery-home path for your records, a custody reference, primary/encryption fingerprints, public export SHA256 and paths of **public-recipient.asc** and **PUBLIC-RECIPIENT.json**. Record the home locally. Return only the custody reference, both full public fingerprints, public-file SHA256, whether native pinentry was witnessed, and those two public files through the established channel. Do not send the gnupg directory, private-keys-v1.d files, revocation certificate, secret exports or passphrase. The metadata records protection checks, tool/source hashes and pending challenge/copy/restore; it deliberately does not assert functional decryption or full restore. Second approved device still needs a genuine protected copy/unlock/custody ceremony; it is not completed by generating this laptop key.

Source server will first independently parse the bounded public-only certificate, reject secret/compressed/unsupported/old/mismatched material, compare fingerprints/export hash, validate native self-signature/subkey binding/expiry/capabilities and prepare an exclusive **public-only** context. It will not generate/import a private key or overwrite old contexts. No such server installation occurred yet.

## Next: portable tools and a fresh public-key challenge

Follow [portable PostgreSQL staging section](PHASE11-WINDOWS-INSTALL-2026-11-29.md#3-stage-the-restore-tools-without-a-service-or-database): official vendor16.16-2 x64 ZIP, SHA256`add1de261b150e6923266abee293f05050795e73f5356158aee4221a2170c073`, extract to a new local tool directory and run only the two `--version` commands. Return those PostgreSQL version lines; do not initialize/start a cluster/service or decrypt business backups. No WSL/Docker required. Vendor hash was verified on29 November; missing/changed archive or dependencies stop staging, not an unreviewed substitution.

After verified public inputs arrive, source creates a **fresh non-sensitive random challenge**, binds challenge/ciphertext SHA256, both fingerprints and UTC attempt/reference, and encrypts to the exact validated encryption subkey. Challenge does not contain application secrets, customers or backup data. Existing SSH/SCP command presence is not authenticated source access/host trust; verify actual transfer host before use. Never disable host-key checking or invent a server/login path. Exact ciphertext file/hash and decryption command can be supplied only after that genuine challenge exists.

Windows decryption will explicitly select this same recovery home and native `--pinentry-mode ask`, use a new exclusive output file, and compare its SHA256 to the independently supplied challenge binding. Qualify a fresh unlock of the dedicated agent, not another home or a cached default key; any agent-cache reset must target only this new home and preserve other sessions. No private export/return is involved. Record only sanitized challenge hashes/result and owner pinentry witness. A successful challenge proves current key usability only, not independent recovery copy, complete capture, off-server backup custody or full restore.

Windows restore isolation/capacity/ACL/encrypted-volume/socket behavior, genuine DB+config/media capture, authenticated laptop/second-device retrieval and independent full restore are still required. All original keys/backups/business data/queues/revocations/immutable evidence remain preserved. Production deployment remains HOLD and Super Admin closed; no real provider/messages/payout/APK action.

## Preparation verification

Corrected two Windows-specific defects in the earlier unexecuted draft: `$Home` reused the automatic `$HOME` variable; numeric user SID in icacls lacked the required `*` prefix. Current script uses `$RecoveryGnuPgHome`, explicit verified executable/version, proper numeric SID and positive ACL checks. Microsoft documents automatic variables and numeric SID behavior; the old draft is superseded, not declared successfully executed. [Automatic variables](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_automatic_variables), [icacls](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/icacls).

A publisher-digest-verified disposable Linux PowerShell7.7 parser checks syntax/AST, no automatic-variable writes, all6 GPG invocations, explicit dedicated home, native pinentry, numeric-SID/private-ACL contracts, and the non-Windows guard. No key generation branch runs, no private key generated. This is not Windows PowerShell5.1 execution/NTFS ACL/pinentry acceptance. Seven public-input/native-negative tests also pass. Application/frontend/Android/runtime/production unchanged.
