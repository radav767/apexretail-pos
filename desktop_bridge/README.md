# ApexPOS desktop bridge commissioning (E03)

Software prerequisite only; not installed-device, OS-driver or printer acceptance.
Cloud grant mode remains disabled until integrated application and workstation
acceptance. No service, trust root, firewall or printer was changed by these files.
This module sends the original first-party 58/80mm raw ESC/POS bytes to a locally
approved OS queue. It cannot make an incompatible driver/device understand them.
A spool identifier means OS submission, never confirmed paper, cash-drawer action
or fiscal output. A4/PDF/XPS and non-ESC/POS devices are not supported by this raw
adapter. Existing Android and browser-dialog transports are preserved.

Use a reviewed source/artifact hash and an organization-managed per-user install.
Python 3.11+ with its standard library is required; no pip dependencies. Windows
native ACL/spooler APIs and installed browser local-network policy still require
real Windows acceptance. Linux requires locally configured CUPS client tools and
a compatible approved raw queue. Do not download a guessed driver or vendor SDK.

1. Obtain the public company, branch, existing register UUID and its current
   assignment revision through authenticated Backoffice. Choose the actual
   workstation user. Create a dedicated private parent directory (POSIX mode0700;
   Windows DACL protected, owned by that user, allowing only the user, SYSTEM and
   Administrators). Do not reuse any offline queue or browser profile directory.
2. From the reviewed source directory, initialize a **new** profile only:

   ```text
   python -m desktop_bridge --initialize <private-parent>/apex-bridge --company <company-uuid> --branch <branch-uuid> --device <register-uuid> --assignment <current-positive-revision>
   ```

   Initialization refuses an existing destination and never prints the generated
   local pairing credential. It writes a disabled profile, private pairing.secret
   and separate state directory. Never put those files in Git, shared logs or
   server backups. Windows broad inherited ACLs are rejected; fix the dedicated
   directory ACL through the approved Windows administration process, not by
   disabling verification or granting application administrator privileges.
3. Have the workstation administrator commission a certificate valid for IP SAN
   127.0.0.1 with serverAuth through the organization's approved local TLS trust
   process. Keep the key and certificate within the profile, readable only by the
   permitted local identities. The server requires TLS1.2+, never prompts for a
   passphrase in logs and does not install trust or disable certificate validation.
   A development self-signed certificate trusted only by a test client is not
   browser commissioning. Review actual Chromium/Edge/Firefox local-network access
   permission and managed policies on the installed target version. Do not bypass
   TLS, launch a browser with disabled security, or expose a nonloopback listener.
4. Review profile.json locally: exact approved POS/Backoffice HTTPS origins,
   actual backend origin, original register scope/revision, port17443 unless
   explicitly approved otherwise, TLS filenames and exact OS queue allowlist.
   Keep credentials out of command arguments, screenshots and chat. Transfer the
   local pairing secret only into the protected first-party device connection
   surface; this source SDK does not persist it in browser local/session storage.
   Never use a cloud JWT, employee PIN or application signing key as pairing.
5. Only after application/server qualification and explicit workstation setup,
   set enabled true and launch in the foreground from reviewed source:

   ```text
   python -m desktop_bridge --config <private-parent>/apex-bridge/profile.json
   ```

   There is no automatic system-service installation/startup. A scheduled/service
   operational design, if required, must preserve the same actual user ACLs and
   state; do not run as root/Administrator merely to avoid a permission error.
   Do not copy the journal to another active worker; one daemon owns it.
6. Confirm actual enumeration against the OS, explicit queue selection and
   first-party original job/claim mapping. Under separately approved hardware
   acceptance, witness real58/80mm content, encoding, cut/drawer options,
   disconnect/reconnect, OS timeouts, concurrent requests and user/register/logout
   changes on each supported workstation/browser/driver/printer combination.
   Record exact OS, driver, browser, device model and evidence, not a mock result.
   No printer exists for this programme yet; these steps remain pending.

Recovery: retain original cloud job payload/hash and claim, and the protected
bridge SQLite journal and original output bytes. Status/read-back requires a new
current short cloud status grant and the current scoped local pairing. It cannot
invoke the printer. Exact lost response retries reuse original issue ID, grant,
claim, selected queue and bytes. A restart changes submitting to uncertain and
reserved to not_submitted; it never reprints. Reconcile actual OS/printer evidence
before the original explicit server retry workflow permits another claim. A new
claim cannot change original bytes/source/queue/register assignment. Do not clear
SQLite, clear offline queues, regenerate historical output, mark printed from
browser status, or assume an expired/revoked grant authorizes output.

Removing/retiring/reassigning a register invalidates current grants. Do not edit
an old journal's authority or silently bind it to another register. Preserve it
for authenticated original-job read/review; commission a separate new profile
for the new assignment. Physical output after the final cloud authorization is
an external OS/hardware boundary; revocation cannot retroactively remove paper.

Official API review (2026-12-04):
- [Microsoft EnumPrinters](https://learn.microsoft.com/en-us/windows/win32/printdocs/enumprinters): LOCAL|CONNECTIONS, level4, local installed queues; not device health.
- [Microsoft WritePrinter](https://learn.microsoft.com/en-us/windows/win32/printdocs/writeprinter): RAW data must describe the printer's supported language; no XPS support. Worker follows StartDoc/StartPage/Write/EndPage/EndDoc and checks written byte count.
- [CUPS lp](https://openprinting.github.io/cups/doc/man-lp.html): fixed destination/title/raw option and option terminator, no shell. Driver/raw compatibility is pending actual commissioning.
