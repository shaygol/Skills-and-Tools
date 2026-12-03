<#
Links every skill in this repository, and your own skills in private/skills/, into the skills
folder of each agent on this computer.
The repository stays the only copy; each agent folder gets a directory junction per skill
(mklink /J, no admin rights needed). Run it again after `git pull` or after adding a skill.
A private skill with the same name as a public one is reported and not linked.

  powershell -ExecutionPolicy Bypass -File tools\link-skills.ps1            # link
  powershell -ExecutionPolicy Bypass -File tools\link-skills.ps1 -DryRun    # show what it would do

An existing real folder with the same name is never deleted: it is reported and skipped,
so you can compare it with the repository copy and remove it yourself. A link that points into
this repository at a skill that no longer exists (for example after a rename) is removed; only
the link is removed.
#>
param(
  [switch]$DryRun,
  [string[]]$Targets = @(
    "$HOME\.claude\skills",          # Claude Code
    "$HOME\.gemini\config\skills",   # Antigravity / Gemini
    "$HOME\.codex\skills"            # Codex
  )
)

$repo = Split-Path -Parent $PSScriptRoot
$skills = @(Get-ChildItem -Path $repo -Directory |
  Where-Object { Test-Path (Join-Path $_.FullName 'SKILL.md') })
$private = Join-Path $repo 'private\skills'   # git-ignored here; kept in the private repository
if (Test-Path $private) {
  foreach ($p in Get-ChildItem -Path $private -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'SKILL.md') }) {
    if ($skills.Name -contains $p.Name) {
      Write-Warning "skip private skill $($p.Name): a public skill has the same name. If you published it, delete the private copy (lessons upload offers to); otherwise rename one of them."
      continue
    }
    $skills += $p
  }
}

foreach ($target in $Targets) {
  $agent = Split-Path -Parent $target
  if (-not (Test-Path $agent)) { Write-Host "skip $target (agent not installed)"; continue }
  if (-not (Test-Path $target)) {
    if ($DryRun) { Write-Host "would create $target" } else { New-Item -ItemType Directory -Path $target | Out-Null }
  }
  foreach ($s in $skills) {
    $link = Join-Path $target $s.Name
    $item = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
    if ($item) {
      if ($item.LinkType -in @('Junction', 'SymbolicLink')) {
        if ($item.Target -contains $s.FullName) { Write-Host "ok   $link"; continue }
        if ($DryRun) { Write-Host "would relink $link -> $($s.FullName)"; continue }
        $item.Delete()   # removes only the link, not the folder it points to
      } else {
        Write-Warning "keep $link (a real folder, not a link). Compare it with $($s.FullName) and remove it yourself."
        continue
      }
    }
    if ($DryRun) { Write-Host "would link $link -> $($s.FullName)" }
    else { New-Item -ItemType Junction -Path $link -Target $s.FullName | Out-Null; Write-Host "link $link -> $($s.FullName)" }
  }
  if (-not (Test-Path $target)) { continue }
  foreach ($item in Get-ChildItem -LiteralPath $target -Force) {
    if ($item.LinkType -notin @('Junction', 'SymbolicLink')) { continue }
    $dest = @($item.Target)[0]
    if ($dest -and $dest.StartsWith($repo, [StringComparison]::OrdinalIgnoreCase) -and -not (Test-Path -LiteralPath $dest)) {
      if ($DryRun) { Write-Host "would remove stale link $($item.FullName) -> $dest" }
      else { $item.Delete(); Write-Host "removed stale link $($item.FullName) -> $dest" }
    }
  }
}
