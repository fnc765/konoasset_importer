param(
    [Parameter(Mandatory = $true)]
    [string]$Repository,

    [Parameter(Mandatory = $true)]
    [string]$TagName,

    [Parameter(Mandatory = $true)]
    [string]$ReleaseName,

    [Parameter(Mandatory = $true)]
    [string]$TargetCommitish,

    [string]$PreviousTagName = "",

    [Parameter(Mandatory = $true)]
    [string]$AssetName,

    [Parameter(Mandatory = $true)]
    [string]$RunUrl,

    [Parameter(Mandatory = $true)]
    [string]$OutputPath
)

$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true

function Get-ReadmeVersionSection {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ReadmeText,

        [Parameter(Mandatory = $true)]
        [string]$Version
    )

    $escapedVersion = [regex]::Escape($Version)
    $pattern = "(?ms)^##\s+v?$escapedVersion\b.*?(?=^##\s+|\z)"
    $match = [regex]::Match($ReadmeText, $pattern)
    if (-not $match.Success) {
        return ""
    }

    $sectionText = $match.Value.Trim()
    $lines = $sectionText -split "\r?\n"
    if ($lines.Count -le 1) {
        return ""
    }

    return ($lines[1..($lines.Count - 1)] -join "`n").Trim()
}

$repoRoot = if ($env:GITHUB_WORKSPACE) {
    $env:GITHUB_WORKSPACE
} else {
    (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
}

$readmePath = Join-Path $repoRoot "README.md"
$readmeText = if (Test-Path -LiteralPath $readmePath) {
    Get-Content -Raw -LiteralPath $readmePath
} else {
    ""
}

$version = if ($TagName.StartsWith("v")) {
    $TagName.Substring(1)
} else {
    $TagName
}

$generateNotesArgs = @(
    "api",
    "--method", "POST",
    "repos/$Repository/releases/generate-notes",
    "-f", "tag_name=$TagName",
    "-f", "target_commitish=$TargetCommitish",
    "-f", "name=$ReleaseName",
    "--jq", ".body"
)

if ($PreviousTagName) {
    $generateNotesArgs += @("-f", "previous_tag_name=$PreviousTagName")
}

$generatedNotesRaw = & gh @generateNotesArgs
if ($LASTEXITCODE -ne 0) {
    throw "Failed to generate release notes."
}
$generatedNotes = ($generatedNotesRaw -join "`n").Trim()

$highlights = Get-ReadmeVersionSection -ReadmeText $readmeText -Version $version
$sections = New-Object System.Collections.Generic.List[string]

$sections.Add(@"
## Package
- Asset: $AssetName
- Tag: $TagName
- Target: $TargetCommitish
- Workflow run: $RunUrl
"@.Trim())

if ($highlights) {
    $sections.Add(@"
## Highlights
$highlights
"@.Trim())
}

if ($generatedNotes) {
    $sections.Add($generatedNotes)
}

$notes = ($sections -join "`n`n").Trim() + "`n"
[System.IO.File]::WriteAllText($OutputPath, $notes, [System.Text.UTF8Encoding]::new($false))
