# Reviewed native GUI recovery alternative — 29 November 2026

**PAUSED / superseded as a release dependency:** user29 November requires organization-owned recovery independent of any laptop/person. This laptop is an optional workstation; do not continue this key ceremony or framework. Follow the [finite release decision](PHASE11-LIMITED-RELEASE-DECISION-2026-11-29.md). Historical instructions/evidence below are preserved, not current work or acceptance.

Operator reports exact initializer hash matched, but ordinary Windows PowerShell returned PSSecurityException/UnauthorizedAccess: running scripts disabled. **Initializer did not execute, no key or pinentry appeared, execution policy unchanged.** Native GnuPG2.5.24 is installed at `C:\Program Files\GnuPG\bin\gpg.exe`. The subsequent “yes” is acknowledgment only, not a Kleopatra version/path, key, ACL, custody or recovery result.

Use Windows folder-security dialogs and **Kleopatra's native key-creation GUI**. A fresh Command Prompt is used only to select this GUI process's GnuPG home, launch it, and perform native read-only checks. It does not execute/repackage the blocked initializer, run key-generation commands, change PowerShell policy, use encoded commands or create a CMD/PS script. If the organization's policy also restricts these ordinary native commands or application launches, stop; do not route around that restriction. No global environment/registry/credential changes or new installation are required by this alternative.

## 1. Locate the installed GUI without starting its default wizard

Find **Kleopatra** in Start, right-click → Open file location → shortcut Properties. Locate the actual installed executable; use its File Properties → Details to record its product version. Do not guess a Program Files path from GnuPG's different executable location. Return only GUI executable path/version if qualification cannot continue. If Kleopatra is absent, stop and report that; do not install an unrelated GUI.

Kleopatra's reviewed current source supports `--standalone`, which avoids forwarding to a preexisting default-home instance and does not expose the Explorer UI server. **It does not list `--homedir` as a supported app option.** Therefore this procedure uses process-local `GNUPGHOME` and verifies the native backend's resolved home. Do not launch via Start, double-click an export, use a URL/file association, or supply a guessed `--homedir` option. Close any existing Kleopatra session normally after finishing its work; do not force-kill agents or unrelated sessions. [KDE options](https://github.com/KDE/kleopatra/blob/master/src/kleopatra_options.h), [standalone startup implementation](https://github.com/KDE/kleopatra/blob/master/src/main.cpp).

## 2. Prepare a new protected home using File Explorer

1. In File Explorer, enter `%LOCALAPPDATA%` in the address bar. Use the ordinary local Windows profile on NTFS, outside Git, OneDrive/shared/network folders and old backup/key directories. If this location is redirected, a junction or an organizational shared profile, stop for a qualified local destination. Do not change existing folder ownership or protection.
2. Create `ApexPOS-Recovery` if absent; preserve it if present. Under it create a **new** folder named `windows-gui-20261129-01`. If that name exists, use a new unused suffix; never merge, empty or overwrite it. This folder name is the non-sensitive custody reference.
3. Before creating any key files, right-click **that new folder only** → Properties → Security → Advanced. Owner must be your current Windows account. Disable inheritance, choose **Remove all inherited permissions**, then add **your account** and **SYSTEM**, each Allow/Full control, applying to **This folder, subfolders and files**. Remove any other entries on this new empty folder. Apply and reopen Advanced Security to verify both entries and disabled inheritance. Do not apply changes to `%LOCALAPPDATA%`, its parent, old homes or other folders. If Windows refuses or ownership/ACL cannot be verified as your ordinary account, stop; do not elevate or broaden permissions.
4. Inside the protected folder create `gnupg`. Verify its permissions inherit only the two entries above. Use File Explorer's address bar/Copy as path to retain the absolute path locally. Do not send your profile path or private directory contents to chat.

## 3. Place only these two reviewed public configuration files in that new home

Use Notepad → Save As → **All files**, with file-name extensions visible. Save the following as **gpg.conf**, not gpg.conf.txt, in the new `gnupg` folder. Plain ASCII/UTF-8 without BOM is suitable. These files contain options, never a passphrase:

```text
rfc4880
cert-digest-algo SHA512
pinentry-mode ask
```

Save **gpg-agent.conf** beside it:

```text
enforce-passphrase-constraints
min-passphrase-len 20
min-passphrase-nonalpha 0
no-allow-loopback-pinentry
no-allow-external-cache
default-cache-ttl 0
max-cache-ttl 0
```

These settings belong **only to the new home**: v4-compatible certificate format, native pinentry, a minimum20-character passphrase, no loopback/external passphrase cache and no ordinary retained passphrase cache. Choose a strong nonempty passphrase in native pinentry; never place it in either file. The GUI must explicitly show password protection checked (it may be checked and locked by the constraint setting). Actual Windows parsing/protection must pass before acceptance. [GnuPG configuration/home rules](https://www.gnupg.org/documentation/manuals/gnupg/GPG-Configuration.html), [agent controls](https://www.gnupg.org/documentation/manuals/gnupg/Agent-Options.html).

Optional exact-file sources are `ops/phase11/recovery/windows/gui-profile/gpg.conf` and `gpg-agent.conf`; their LF byte hashes are recorded with this increment. Notepad line-ending differences can change file hashes; native option checks and the exact local contents above must still agree. Do not edit any default-home file.

## 4. Bind and verify the native GUI process before any key creation

Press Win+R, enter **cmd.exe /d**, and press Enter. Use an ordinary account, not Administrator. In this new Command Prompt, type the following, using the **exact new folder reference** from step2 (change `windows-gui-20261129-01` only if you chose a different unused suffix). `%LOCALAPPDATA%` expands locally; you do not need to type or share your account name. Do not leave angle-bracket placeholders, omit `gnupg` or reuse an old home:

```bat
set "GNUPGHOME=%LOCALAPPDATA%\ApexPOS-Recovery\windows-gui-20261129-01\gnupg"
"C:\Program Files\GnuPG\bin\gpgconf.exe" --list-dirs homedir
"C:\Program Files\GnuPG\bin\gpgconf.exe" --list-components
"C:\Program Files\GnuPG\bin\gpgconf.exe" --check-options gpg
echo %ERRORLEVEL%
"C:\Program Files\GnuPG\bin\gpgconf.exe" --check-options gpg-agent
echo %ERRORLEVEL%
```

The resolved `homedir` must equal the new folder (gpgconf can percent-escape characters in its output). Backend programs must be the installed GnuPG tools, not another installation. Both option checks must succeed with no configuration errors and the immediately following error-level output must be0. Do not use `--change-options`, `--apply-profile`, `--launch`, global Environment Variables dialogs or `setx`. The `set` here changes only this Command Prompt and descendants; it does not change Windows' saved environment. No environment dump is requested. [Microsoft cmd environment behavior](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/cmd), [GnuPG checks](https://www.gnupg.org/documentation/manuals/gnupg/Invoking-gpgconf.html).

From **the same Command Prompt**, launch the actual Kleopatra executable located in step1:

```bat
"ACTUAL_FULL_PATH_TO_KLEOPATRA.EXE" --standalone
```

This is a native GUI launch, not a replacement script. Replace the entire quoted placeholder with the real path, preserving quotes. If `--standalone` is unsupported, a system/portable profile ignores the new home, existing unrelated certificates appear, backend checks fail, or a default-instance window is reused, stop before Create. No silent fallback to a default key wizard or alternate process environment. Record Help → About Kleopatra version locally; include it with the sanitized evidence. Do not change global Kleopatra/registry policy to force hidden algorithms.

## 5. Explicitly qualify the GUI parameters, then create

Select **New OpenPGP key pair/certificate** (not S/MIME/X.509). Use name **ApexPOS dedicated backup recovery windows-gui-20261129-01** with your actual new reference. Leave email empty when permitted; if a mandatory email field is enforced, stop instead of inserting a real address or changing policy. Expand **Advanced options/Advanced settings**:

| Control | Required value before Create |
|---|---|
| Key material | `rsa4096` / RSA4096 |
| Legacy separate primary/subkey selectors, if present | RSA4096 primary **and** RSA4096 encryption subkey |
| Primary usage (if exposed) | Certification + Signing, no Authentication or primary Encryption |
| Subkey usage (if exposed) | Encryption only |
| Protect with a passphrase | Checked; never unchecked or empty protection |
| Team/shared-key option | Unchecked |
| Expiry | Checked; no later than two years from creation, both keys |

Reviewed KDE source maps `rsa4096` to a4096-bit RSA primary and4096-bit RSA encryption subkey; ordinary, non-team mode uses certification/signing on the primary and encryption on the subkey. It also uses an empty-passphrase provider if protection is unchecked: accepting that default is forbidden. Actual installed version/control behavior must match this review; if RSA4096/protection/expiry cannot be selected or required fields differ, cancel before creation and report version/visible choices. No fallback to ECC, RSA3072, team/extra signing subkeys, no expiry or an unprotected key. [Key parameter mapping](https://github.com/KDE/libkleo/blob/master/src/ui/openpgpcertificatecreationdialog.cpp), [password handling](https://github.com/KDE/kleopatra/blob/master/src/commands/newopenpgpcertificatecommand.cpp).

After checking every row, click Create/OK. Enter and confirm the passphrase **only in native pinentry**. Cancel if no native protected prompt appears or it offers an empty passphrase; retain any partial attempt directory. Do not paste/type a passphrase into Command Prompt, Notepad, chat, terminal prompts or screenshots. Decline publishing/upload/email, team sharing, printing secrets and secret-backup export at this stage. A success dialog alone is not acceptance.

## 6. Verify exact key shape and protection before public export

Open the created certificate's **Details → More details/Subkeys**. If necessary enable Fingerprint, Usage, Algorithm and Keygrip columns from the table header/context menu. Expect exactly **two key rows total**: a primary4096RSA Certification/Signing and one4096RSA Encryption-only subkey. Check full40-hex fingerprints, distinct primary/subkey, both expiry dates within two years, no authentication/ADSK/team/extra subkeys. Record both full fingerprints and keygrips locally. Do not confuse a16-hex Key ID with the full fingerprint. [KDE detail columns](https://github.com/KDE/kleopatra/blob/master/src/dialogs/subkeyswidget.cpp).

In the same bound Command Prompt, native **read-only** checks provide independent key-location and protection metadata:

```bat
"C:\Program Files\GnuPG\bin\gpg.exe" --no-options --homedir "%GNUPGHOME%" --with-colons --with-fingerprint --with-subkey-fingerprint --with-keygrip --list-keys
"C:\Program Files\GnuPG\bin\gpg-connect-agent.exe" --homedir "%GNUPGHOME%" "KEYINFO --list" /bye
```

The explicit-home public listing must contain exactly the same primary/subkey fingerprints and keygrips shown by the GUI. KEYINFO must contain exactly the corresponding **two disk keys (`D`)**, each passphrase-protected (`P`). Format is `S KEYINFO <keygrip> <type> <serial> <id> <cached> <protection> ...`; the `P` in the **protection** position is required, not a cached flag or another column. `C`, `-`, a smartcard/stub, missing/extra keys or a grip mismatch stops progression. These metadata commands do not export or reveal secret key material. Never open, copy, screenshot or upload private-key files. [GnuPG KEYINFO definitions](https://github.com/gpg/gnupg/blob/master/agent/command.c).

Return only protection/location-check statuses; not a raw agent/default-home dump. If any check fails, retain the attempt and report the sanitized condition; do not delete/recreate/reimport or fix it by disabling protection. Native generation, private-keystore protection and unlocking remain owner-observed facts until actually reported; a public certificate cannot prove them.

## 7. Export and verify public material only

Select the new certificate only and use **Export/Export Certificates** to an ASCII-armored **public-recipient.asc** under the protected attempt root, outside `gnupg`. Never select **Export Secret Keys**, **Backup Secret Keys**, subkey secret export, a `.p12` backup or a revocation certificate. Decline keyserver/upload/email actions.

Open only this public export in Notepad: first/last armor lines must be `-----BEGIN PGP PUBLIC KEY BLOCK-----` / `-----END PGP PUBLIC KEY BLOCK-----`. A header is not full validation; do not send a private-key block or entire home. Hash the saved public file with the native read-only command:

```bat
certutil -hashfile "ACTUAL_FULL_PATH_TO_PUBLIC_RECIPIENT.ASC" SHA256
```

Return only that public file, SHA256, primary+encryption fingerprints, custody reference, Kleopatra version, ACL/home/protection check results and native-pinentry witness. The blocked initializer did not produce `PUBLIC-RECIPIENT.json`: **do not fabricate its success metadata**. This GUI route uses a separately recorded owner report/public-certificate validation. Source will parse bounded public packets before import, validate native binding/signatures/expiry/strict roles and compare actual file hash/full fingerprints. No recovery context or challenge is claimed installed/created yet.

## 8. Subsequent gates remain separate

After public validation, create a fresh non-sensitive exact-recipient challenge, authenticated ciphertext transfer and exact-home GUI decryption/hash verification with a fresh native prompt. Do not use file associations/default key managers to open it. Challenge success is only current-key usability, not an independent recovery copy or backup/restore acceptance. Portable PostgreSQL staging remains available through the installation runbook, with no cluster/service start yet. Actual protected second-device key/ciphertext custody and unlock, complete snapshot/config/media encrypted capture, authenticated retrieval and isolated full restore plus recurring monitoring/retention are still mandatory.

No execution policy/credential/old-key/default-home/production ownership/service/schema change, new production backup, genuine restore, deployment, provider/messages/payout or APK action has occurred. Keep Super Admin closed and every sale/revocation/queue/immutable evidence guard intact.

## Independent implementation evidence

Linux native configuration syntax/home binding checks pass on an exclusive empty test home, no private keys/default home created; not Windows2.5.24 GUI/ACL acceptance. Tightened source public-recipient validation requires primary's own lowercase certification/signing and subkey's own lowercase encryption-only capabilities, correct RSA roles and validity/shape/signature checks. Uppercase GnuPG aggregate capabilities cannot substitute for the individual key roles. Eleven isolated tests pass, including native unsigned-certificate rejection and malformed/disabled/extra-usage/team-shape cases. No private keys generated on Linux. Source/profile hashes/results retained under artifacts/phase11-windows-gui-recovery-20261129.
