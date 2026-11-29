#Requires -Version 5.1
# Read-only availability check. No environment dump, keys, credentials or data.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
'gpg','docker','wsl','ssh','scp' | ForEach-Object {
    [pscustomobject]@{ Tool = $_; Available = [bool](Get-Command $_ -ErrorAction SilentlyContinue) }
}
