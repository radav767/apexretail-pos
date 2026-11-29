# GUI alternative and independent public-profile release checks — 29 November 2026

Base45833ef. Operator-reported initializer exact hash matched but PSSecurityException/UnauthorizedAccess prevented execution; no key/pinentry/policy change. Follow the new native GUI runbook, not the blocked PS1/old ZIP. “Yes” is not version/path/protection/custody evidence. Actual Kleopatra path/version requested; local controls/standalone/home binding must be verified before Create. No generic wizard assumed qualified.

Primary source review29 November:

- KDE kleopatra_options.h and main.cpp: standalone option/primary-instance bypass/UI server behavior; no homedir app option listed. GnuPG home selected through child-process GNUPGHOME, never assumed from title or icon.
- KDE libkleo openpgpcertificatecreationdialog.cpp: RSA strength assigned to both primary/subkey; ordinary certify/sign primary versus encryption subkey; expiry/passphrase controls. Kleopatra newopenpgpcertificatecommand.cpp: unchecked protection invokes empty-passphrase loopback path. Must explicitly protect/no team; own agent config forbids loopback and enforces minimum20 characters.
- GnuPG configuration/agent manuals, command.c KEYINFO definition and gpgconf manual: local options/home resolution/check-only commands; protection P versus unprotected C/unknown; protection is not inferred from public certificate or cache flag.
- Microsoft cmd process environment: set affects only fresh console/descendants; no setx/registry/global environment/policy. No blocked script is evaluated/repackaged or keygen CLI supplied. If organization also prohibits these ordinary native operations, stop rather than bypass.

Source URLs are linked at the exact supporting GUI runbook steps. Review of upstream behavior is not proof of identical installed binary behavior; actual version/options/GUI/home/NTFS/pinentry checks remain pending. No fake native acceptance.

Public-only profiles under ops/phase11/recovery/windows/gui-profile validated with /usr/bin/gpgconf2.2.27 in a fresh exclusive empty /tmp home, env-i PATH/HOME/GNUPGHOME. Check --list-dirs homedir matches the explicit new home; --check-options gpg and gpg-agent both exit0. No private-keys-v1.d or default .gnupg created. Result/config hashes retained in config-syntax-result.json. This is configuration syntax/home-binding evidence on Linux2.2, not Windows2.5.24 configuration/pinentry acceptance. No GPG/key generation branch, private-key import or global configuration action occurs.

Independent finite-P0 source fix: validate_native_listing requires exact lowercase per-key roles; uppercase aggregates no longer confer missing signing/encryption capabilities. Primary own signing+certification, encryption-only subkey, compatible RSA key role,4096/validity/shape/signatures enforced. Disabled, extra usages, wrong algorithms, malformed/mismatched/expired/future profiles and secret/extra records rejected. Public export cannot prove private protection/custody; Windows agent+pinentry/challenge/copy gates remain separate.

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 /tmp/apex-phase11-release-qualified-311/bin/python -m unittest discover -s ops/phase11/recovery -p 'test_*.py' -v
```

11pass, including4 new profile tests/multiple subcases and retained native GPG unsigned-certificate rejection. Test colon records/public packet bytes are synthetic non-key material, not genuine native certificate success/custody evidence. No private keys generated; no new production source context installed. Native positive Windows public-certificate/challenge qualification awaits actual operator export.

Python AST/JSON/evidence/source hashes/private-armor exclusion/whitespace checks pass. Application/backend/frontend/Android/runtime inputs unchanged versus45833ef; no unnecessary full-stack reexecution claimed. Old public script/source manifests preserved; no production/schema/service/grant/owner/key/credential/queue action. No complete capture/offhost transfer/real restore/recurring schedule or deployment. Test-only modes/recipes/payouts disabled, Super Admin closed. Genuine custody/config-media/restore/recurring, runtime/cutover/final default-disabled UI/offline/freeze and actual maintenance/device/queue/open-shift clearance remain release gates.
