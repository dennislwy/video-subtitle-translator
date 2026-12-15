#Requires -Version 5.1

<#
.SYNOPSIS
Runs the local subtitle workflow for a video.
.DESCRIPTION
Creates or reuses a job, extracts audio, recognizes speech, builds subtitles,
and validates the output. Existing completed stages are reused unless -Force
is supplied. Reviewed translations pause until their JSON entries are filled.
Recognition can skip quiet speech and telephone voices. Use -Recover to recognize
the stretches without words again before translation. This is slow, but each
stretch is recognized only once.
.EXAMPLE
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -Task translate -Model medium
.EXAMPLE
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -Name video-japanese
.EXAMPLE
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -TargetLanguage zh -Name video-chinese
.EXAMPLE
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -TargetLanguage zh -Model large-v3 -Recover
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateNotNullOrEmpty()]
    [string]$VideoPath,

    [ValidateSet('transcribe', 'translate')]
    [string]$Task = 'transcribe',

    [ValidateNotNullOrEmpty()]
    [string]$Language = 'auto',

    [ValidateNotNullOrEmpty()]
    [string]$TargetLanguage,

    [ValidateNotNullOrEmpty()]
    [string]$Name,

    [ValidateNotNullOrEmpty()]
    [string]$Model,

    [ValidateSet('cpu', 'cuda', 'auto')]
    [string]$Device = 'cpu',

    [ValidateNotNullOrEmpty()]
    [string]$ComputeType = 'int8',

    [ValidateRange(1, 1024)]
    [int]$Threads = 6,

    [ValidateRange(1, 1024)]
    [int]$BatchSize = 4,

    [switch]$Recover,

    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Invoke-SubtitleCommand {
    param([Parameter(Mandatory)][string[]]$Arguments)

    & uv run --project $PSScriptRoot python (Join-Path $PSScriptRoot 'subtitle.py') @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "subtitle.py $($Arguments[0]) failed (exit code $LASTEXITCODE)."
    }
}

function Resolve-JobPath {
    param([Parameter(Mandatory)][string]$Path)

    if ([System.IO.Path]::IsPathRooted($Path)) {
        return [System.IO.Path]::GetFullPath($Path)
    }
    return [System.IO.Path]::GetFullPath((Join-Path $jobDirectory $Path))
}

$locationChanged = $false
try {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw 'uv is required. Install uv and ensure it is available on PATH.'
    }
    if (-not (Test-Path -LiteralPath $VideoPath -PathType Leaf)) {
        throw "Source video not found: $VideoPath"
    }
    $sourcePath = (Resolve-Path -LiteralPath $VideoPath).ProviderPath
    if (-not $Name) {
        $Name = [System.IO.Path]::GetFileNameWithoutExtension($sourcePath)
    }
    if ([string]::IsNullOrWhiteSpace($Name) -or $Name -in @('.', '..') -or $Name -match '[<>:"/\\|?*]') {
        throw 'Name must be a single directory name.'
    }
    if ($Model -and (Test-Path -LiteralPath $Model -PathType Container)) {
        $Model = (Resolve-Path -LiteralPath $Model).ProviderPath
    }

    $jobDirectory = Join-Path (Join-Path $PSScriptRoot 'jobs') $Name
    $manifest = Join-Path $jobDirectory 'job.json'
    Push-Location -LiteralPath $PSScriptRoot
    $locationChanged = $true

    if (-not (Test-Path -LiteralPath $manifest -PathType Leaf)) {
        Write-Host '[1/6] Creating job...'
        $initializeArguments = @('init', $sourcePath, '--name', $Name, '--language', $Language, '--task', $Task)
        if ($TargetLanguage) {
            $initializeArguments += @('--target-language', $TargetLanguage)
        }
        Invoke-SubtitleCommand -Arguments $initializeArguments
    }

    $job = Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
    $legacyJob = $job.PSObject.Properties.Name -notcontains 'task'
    $jobTask = if ($legacyJob) { 'transcribe' } else { $job.task }
    $jobTarget = if ($legacyJob) { 'zh' }
    elseif ($job.PSObject.Properties.Name -contains 'target_language') { $job.target_language }
    elseif ($jobTask -eq 'translate') { 'en' }
    else { $null }
    $expectedTarget = if ($Task -eq 'translate' -and -not $TargetLanguage) { 'en' } else { $TargetLanguage }
    if ((Resolve-JobPath -Path $job.source) -ne $sourcePath) {
        throw "Job '$Name' belongs to a different video. Choose another -Name."
    }
    foreach ($setting in @(
        @{ Parameter = 'Task'; Actual = $jobTask; Expected = $Task },
        @{ Parameter = 'Language'; Actual = $job.language; Expected = $Language },
        @{ Parameter = 'TargetLanguage'; Actual = $jobTarget; Expected = $expectedTarget }
    )) {
        if ($PSBoundParameters.ContainsKey($setting.Parameter) -and $setting.Actual -ne $setting.Expected) {
            throw "Job '$Name' has a different $($setting.Parameter). Choose another -Name."
        }
    }
    Write-Host "[1/6] Using job: $manifest (task: $jobTask, source language: $($job.language))"

    $audioPath = Resolve-JobPath -Path $job.audio
    if ($Force -or -not (Test-Path -LiteralPath $audioPath -PathType Leaf)) {
        if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
            throw 'FFmpeg is required for audio extraction and must be available on PATH.'
        }
        Write-Host '[2/6] Extracting audio...'
        $extractArguments = @('extract', $manifest)
        if ($Force) { $extractArguments += '--force' }
        Invoke-SubtitleCommand -Arguments $extractArguments
    }
    else {
        Write-Host "[2/6] Reusing audio: $audioPath"
    }

    $transcriptPath = Resolve-JobPath -Path $job.transcript
    if ($Force -or -not (Test-Path -LiteralPath $transcriptPath -PathType Leaf)) {
        Write-Host '[3/6] Recognizing speech (the model downloads automatically if needed)...'
        $recognitionArguments = @(
            'transcribe', $manifest, '--device', $Device, '--compute-type', $ComputeType,
            '--threads', "$Threads", '--batch-size', "$BatchSize"
        )
        if ($Model) { $recognitionArguments += @('--model', $Model) }
        if ($Force) { $recognitionArguments += '--force' }
        Invoke-SubtitleCommand -Arguments $recognitionArguments
    }
    else {
        $transcript = Get-Item -LiteralPath $transcriptPath
        $recognitionPath = Join-Path $jobDirectory 'recognition.json'
        if ($transcript.Length -eq 0 -or (-not $legacyJob -and (
            -not (Test-Path -LiteralPath $recognitionPath -PathType Leaf) -or
            (Get-Item -LiteralPath $recognitionPath).LastWriteTimeUtc -lt $transcript.LastWriteTimeUtc
        ))) {
            throw 'The existing transcript may be incomplete. Use -Force to restart extraction and recognition, or review the files and run build manually.'
        }
        Write-Host "[3/6] Reusing completed recognition: $transcriptPath"
    }

    $reviewedJob = $legacyJob -or ($jobTask -eq 'transcribe' -and $jobTarget)
    if ($Recover) {
        Write-Host '[4/6] Recovering missed speech (slow; a later run continues where this one stops)...'
        $recoverArguments = @(
            'recover', $manifest, '--device', $Device, '--compute-type', $ComputeType,
            '--threads', "$Threads"
        )
        if ($Model) { $recoverArguments += @('--model', $Model) }
        Invoke-SubtitleCommand -Arguments $recoverArguments
        if (-not $reviewedJob) {
            Write-Host 'Recovered lines can contain invented text. Check the subtitles, and see "Recover missed speech" in README.md to remove a line.'
        }
    }
    else {
        Write-Host '[4/6] Checking for stretches without recognized words...'
        $summary = Invoke-SubtitleCommand -Arguments @('gaps', $manifest) | Select-Object -Last 1
        Write-Host $summary
        if ($summary -notmatch '; 0 not checked') {
            Write-Host 'These stretches can contain missed speech. Add -Recover to recognize them again (slow).'
        }
    }

    if ($reviewedJob) {
        Write-Host '[5/6] Preparing reviewed translation entries...'
        Invoke-SubtitleCommand -Arguments @('translations', $manifest)
        $translationDirectory = Resolve-JobPath -Path $job.translations
        $pendingFiles = @(
            foreach ($file in Get-ChildItem -LiteralPath $translationDirectory -Filter 'translations-*.json' -File) {
                $entries = Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
                foreach ($entry in $entries.PSObject.Properties) {
                    if ($entry.Value -is [string] -and [string]::IsNullOrWhiteSpace($entry.Value)) {
                        $file.FullName
                        break
                    }
                }
            }
        )
        if ($pendingFiles.Count -gt 0) {
            Write-Host "Paused: fill the $jobTarget translations in these files, then run the same command again:"
            $pendingFiles | ForEach-Object { Write-Host "  $_" }
            Write-Host 'Use null to omit nonverbal segments. No subtitles were built on this run.'
            return
        }
    }

    Write-Host '[5/6] Building subtitles...'
    Invoke-SubtitleCommand -Arguments @('split', $manifest)
    Invoke-SubtitleCommand -Arguments @('build', $manifest)
    $outputPath = Resolve-JobPath -Path $job.output
    Write-Host '[6/6] Validating subtitles...'
    Invoke-SubtitleCommand -Arguments @('validate', $outputPath)
    Write-Host "Subtitles ready: $outputPath"
    Write-Host "Review flags: $(Resolve-JobPath -Path $job.review)"
}
catch {
    [Console]::Error.WriteLine("Error: $($_.Exception.Message)")
    exit 1
}
finally {
    if ($locationChanged) { Pop-Location }
}
