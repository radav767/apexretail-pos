# Parser/AST checks only; never exercise the Windows key-generation branch.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Initializer)
$ErrorActionPreference = 'Stop'
$ParseTokens = $null
$ParseErrors = $null
$Tree = [Management.Automation.Language.Parser]::ParseFile($Initializer, [ref]$ParseTokens, [ref]$ParseErrors)
if ($ParseErrors.Count -ne 0) { throw 'Initializer parse failed.' }
$Assignments = $Tree.FindAll({param($Node) $Node -is [Management.Automation.Language.AssignmentStatementAst]}, $true)
foreach ($Assignment in $Assignments) {
  if ($Assignment.Left.Extent.Text -match '^\$(?:HOME|PSHOME|PID|Host|PWD|PSCommandPath|PSVersionTable|env:HOME|env:CODEX_HOME)$') {
    throw 'Automatic or system variable must not be overwritten.'
  }
}
$GpgCommands = @($Tree.FindAll({param($Node)
  $Node -is [Management.Automation.Language.CommandAst] -and $Node.CommandElements[0].Extent.Text -eq '$Gpg'
}, $true))
if ($GpgCommands.Count -ne 6) { throw 'Unexpected GnuPG invocation count; review the new commands.' }
foreach ($Command in $GpgCommands) {
  $Text = $Command.Extent.Text
  if ($Text -match '--version') { continue }
  if ($Text -notmatch '--no-options --homedir \$RecoveryGnuPgHome') { throw 'GnuPG operation lacks dedicated explicit home.' }
  if ($Text -match '--quick-(generate|add)-key' -and $Text -notmatch '--pinentry-mode ask') { throw 'Native pinentry required.' }
  if ($Text -match '--passphrase|--pinentry-mode loopback|--export-secret') { throw 'Secret automation/export forbidden.' }
}
$Text = [IO.File]::ReadAllText($Initializer)
if (-not $Text.Contains("('*' + `$Sid + ':(OI)(CI)F')")) { throw 'Numeric icacls SID requires star prefix.' }
if (-not $Text.Contains('$RootAcl.AreAccessRulesProtected')) { throw 'Private ACL verification required.' }
if (-not $Text.Contains("C:\Program Files\GnuPG\bin\gpg.exe")) { throw 'Verified executable must be explicit.' }
if (-not $Text.Contains('protected-private-key')) { throw 'Protected native key-store check required.' }
# Execute only the unconditional non-Windows rejection, with a clean private HOME.
if ($IsWindows) { throw 'This check runner is for isolated Linux parser acceptance only.' }
try {
  & $Initializer
  throw 'Non-Windows execution unexpectedly succeeded.'
} catch {
  if ($_.Exception.Message -ne 'Run this only on the approved Windows recovery laptop.') { throw }
}
[ordered]@{parse_errors=0;automatic_variable_assignments=0;gpg_calls=$GpgCommands.Count;dedicated_home_checks=$true;native_pinentry_contract=$true;numeric_sid_acl_contract=$true;non_windows_execution_blocked=$true;private_keys_generated=$false;windows_executed=$false} | ConvertTo-Json
