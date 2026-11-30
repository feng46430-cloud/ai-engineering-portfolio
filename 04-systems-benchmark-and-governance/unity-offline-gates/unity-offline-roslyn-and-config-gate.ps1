<#
.SYNOPSIS
    Clean-room offline Unity Roslyn compile, zero-fake-config, and main-thread anti-deadlock gate.

.DESCRIPTION
    Compatible with both Windows PowerShell 5.1 and cross-platform PowerShell 7 (pwsh) on Linux/macOS CI.

    Implements three deterministic quality gates:
      - Gate A (Local Windows Unity Runner only): Lock-free offline Roslyn compilation using Unity Bee
        artifacts (Library/Bee/artifacts/*.dag/*.rsp) and Unity's bundled csc.dll without acquiring the
        Unity Editor lockfile. Explicitly SKIPPED (never mocked as PASSED) when -SkipRoslyn is set or
        when running on a non-Unity / Linux CI runner.
      - Gate B (Portable cross-platform): Zero-fake-config JSON <-> C# bidirectional cross-reference
        validator detecting unreferenced JSON config keys ([dead-config]) and phantom script config
        lookups ([phantom-config]).
      - Gate C (Portable cross-platform): Unity main-thread deadlock scanner flagging blocking
        sync-over-async calls (.GetAwaiter().GetResult(), .Result, .Wait()) in runtime C# scripts
        outside allowlisted comments or test paths.
#>
[CmdletBinding()]
param(
    [string]$UnityProjectDir = "",
    [string[]]$Assemblies = @("Assembly-CSharp"),
    [string]$DataDir = "",
    [string]$ScriptsDir = "",
    [switch]$SkipRoslyn,
    [switch]$RequireRoslyn,
    [switch]$FailOnDeadConfig,
    [string[]]$DeadlockAllowlistPaths = @("*Tests*", "*Test*.cs"),
    [string]$DeadlockAllowMarker = "ALLOW_BLOCKING_WAIT"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Utf8NoBom = [System.Text.UTF8Encoding]::new($false)
$Errors = [System.Collections.Generic.List[string]]::new()
$Warnings = [System.Collections.Generic.List[string]]::new()

function Add-GateError([string]$Message) {
    $Errors.Add($Message)
}

function Add-GateWarning([string]$Message) {
    $Warnings.Add($Message)
}

function Read-Utf8Text([string]$FilePath) {
    return [System.IO.File]::ReadAllText($FilePath, $Utf8NoBom)
}

function Write-Utf8NoBomText([string]$FilePath, [string]$Text) {
    [System.IO.File]::WriteAllText($FilePath, $Text, $Utf8NoBom)
}

function Get-RelativeDisplayPath([string]$BaseDir, [string]$FullPath) {
    $NormBase = [System.IO.Path]::GetFullPath($BaseDir).TrimEnd('\', '/')
    $NormFull = [System.IO.Path]::GetFullPath($FullPath)
    if ($NormFull.StartsWith($NormBase, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $NormFull.Substring($NormBase.Length).TrimStart('\', '/').Replace('\', '/')
    }
    return $NormFull.Replace('\', '/')
}

function Collect-JsonKeys($Node, [string]$FileLabel, [hashtable]$KeyToFiles) {
    if ($null -eq $Node) { return }
    if ($Node -is [System.Management.Automation.PSCustomObject]) {
        foreach ($Prop in $Node.PSObject.Properties) {
            if (-not $KeyToFiles.ContainsKey($Prop.Name)) {
                $KeyToFiles[$Prop.Name] = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
            }
            [void]$KeyToFiles[$Prop.Name].Add($FileLabel)
            Collect-JsonKeys $Prop.Value $FileLabel $KeyToFiles
        }
    } elseif ($Node -is [System.Collections.IEnumerable] -and -not ($Node -is [string])) {
        foreach ($Item in $Node) {
            Collect-JsonKeys $Item $FileLabel $KeyToFiles
        }
    }
}

function Strip-CSharpCommentsPreserveStrings([string]$SourceText) {
    $Pattern = '(@"([^"]|"")*"|"([^"\\]|\\.)*")|//[^\r\n]*|/\*[\s\S]*?\*/'
    return [regex]::Replace($SourceText, $Pattern, {
        param($m)
        if ($m.Groups[1].Success) {
            return $m.Groups[1].Value
        }
        return " "
    })
}

function Strip-CSharpStringsAndCommentsPreserveLines([string]$SourceText, [string]$AllowMarker) {
    $Pattern = '(@"([^"]|"")*"|"([^"\\]|\\.)*"|''([^''\\]|\\.)*'')|(//[^\r\n]*)|(/\*[\s\S]*?\*/)'
    $MarkerEsc = [regex]::Escape($AllowMarker)
    return [regex]::Replace($SourceText, $Pattern, {
        param($m)
        $Val = $m.Value
        if ($m.Groups[5].Success -and ($Val -match $MarkerEsc)) {
            return "__GATE_C_ALLOW_LINE__"
        }
        return [regex]::Replace($Val, '[^\r\n]', ' ')
    })
}

function Test-PathMatchesAllowlist([string]$RelPath, [string[]]$Patterns) {
    $UnixPath = $RelPath.Replace('\', '/')
    foreach ($Pat in $Patterns) {
        if ($UnixPath -like $Pat) {
            return $true
        }
    }
    return $false
}

# Resolve optional DataDir / ScriptsDir from UnityProjectDir if omitted
$ResolvedProjectDir = ""
if (-not [string]::IsNullOrWhiteSpace($UnityProjectDir)) {
    if (-not (Test-Path -LiteralPath $UnityProjectDir)) {
        Add-GateError "[args] -UnityProjectDir does not exist: $UnityProjectDir"
    } else {
        $ResolvedProjectDir = (Resolve-Path -LiteralPath $UnityProjectDir).Path
        if ([string]::IsNullOrWhiteSpace($DataDir)) {
            $CandidateData = Join-Path (Join-Path (Join-Path $ResolvedProjectDir "Assets") "Resources") "Data"
            if (Test-Path -LiteralPath $CandidateData) { $DataDir = $CandidateData }
        }
        if ([string]::IsNullOrWhiteSpace($ScriptsDir)) {
            $CandidateScripts = Join-Path (Join-Path $ResolvedProjectDir "Assets") "Scripts"
            if (Test-Path -LiteralPath $CandidateScripts) { $ScriptsDir = $CandidateScripts }
        }
    }
}

$ResolvedDataDir = ""
if (-not [string]::IsNullOrWhiteSpace($DataDir)) {
    if (-not (Test-Path -LiteralPath $DataDir)) {
        Add-GateError "[args] -DataDir does not exist: $DataDir"
    } else {
        $ResolvedDataDir = (Resolve-Path -LiteralPath $DataDir).Path
    }
}

$ResolvedScriptsDir = ""
if (-not [string]::IsNullOrWhiteSpace($ScriptsDir)) {
    if (-not (Test-Path -LiteralPath $ScriptsDir)) {
        Add-GateError "[args] -ScriptsDir does not exist: $ScriptsDir"
    } else {
        $ResolvedScriptsDir = (Resolve-Path -LiteralPath $ScriptsDir).Path
    }
}

# ==============================================================================
# Gate A: Lock-Free Offline Unity Roslyn Compile Gate (Windows Unity Runner Only)
# ==============================================================================
$GateAStatus = "SKIPPED"
$GateADetail = ""
$IsWindowsHost = ($env:OS -eq "Windows_NT")

if ($SkipRoslyn) {
    $GateAStatus = "SKIPPED"
    $GateADetail = "-SkipRoslyn flag specified (portable Gate B/C mode; Roslyn csc.dll compile runs only on Windows Unity runners)"
    Write-Host "[Gate A | Roslyn] SKIPPED: $GateADetail"
} elseif ([string]::IsNullOrWhiteSpace($ResolvedProjectDir)) {
    $GateAStatus = "SKIPPED"
    $GateADetail = "No -UnityProjectDir provided"
    if ($RequireRoslyn) {
        $GateAStatus = "FAILED"
        Add-GateError "[roslyn-prereq] -RequireRoslyn specified but -UnityProjectDir was omitted."
    } else {
        Write-Host "[Gate A | Roslyn] SKIPPED: $GateADetail"
    }
} elseif (-not $IsWindowsHost) {
    $GateAStatus = "SKIPPED"
    $GateADetail = "Non-Windows host detected; offline Unity Bee .rsp -> csc.dll compile is scoped to local Windows Unity runners"
    if ($RequireRoslyn) {
        $GateAStatus = "FAILED"
        Add-GateError "[roslyn-prereq] -RequireRoslyn specified on non-Windows runner."
    } else {
        Write-Host "[Gate A | Roslyn] SKIPPED: $GateADetail"
    }
} else {
    $BeeArtifactsDir = Join-Path (Join-Path (Join-Path $ResolvedProjectDir "Library") "Bee") "artifacts"
    $DagDir = $null
    if (Test-Path -LiteralPath $BeeArtifactsDir) {
        $DagDir = Get-ChildItem -LiteralPath $BeeArtifactsDir -Directory -Filter "*.dag" -ErrorAction SilentlyContinue | Select-Object -First 1
    }

    if ($null -eq $DagDir) {
        $GateADetail = "Missing Library/Bee/artifacts/*.dag under $ResolvedProjectDir (no local Unity Bee build cache)"
        if ($RequireRoslyn) {
            $GateAStatus = "FAILED"
            Add-GateError "[roslyn-prereq] $GateADetail"
        } else {
            $GateAStatus = "SKIPPED"
            Write-Host "[Gate A | Roslyn] SKIPPED: $GateADetail"
        }
    } else {
        $UnityDataDir = ""
        $AllRsps = @(Get-ChildItem -LiteralPath $DagDir.FullName -File -Filter "*.rsp" -ErrorAction SilentlyContinue)
        foreach ($CandidateRsp in $AllRsps) {
            $MatchLine = Get-Content -LiteralPath $CandidateRsp.FullName | Where-Object { $_ -match '([A-Za-z]:[/\\][^"]*?Editor[/\\]Data)' } | Select-Object -First 1
            if ($MatchLine -and ($MatchLine -match '([A-Za-z]:[/\\][^"]*?Editor[/\\]Data)')) {
                $UnityDataDir = $Matches[1].Replace('/', '\')
                break
            }
        }

        $CscDll = $null
        $DotnetExe = $null
        if (-not [string]::IsNullOrWhiteSpace($UnityDataDir) -and (Test-Path -LiteralPath $UnityDataDir)) {
            $CscDll = Get-ChildItem -LiteralPath $UnityDataDir -Recurse -Filter "csc.dll" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
            $DotnetExe = Get-ChildItem -LiteralPath $UnityDataDir -Recurse -Filter "dotnet.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
        }

        if ([string]::IsNullOrEmpty($CscDll) -or [string]::IsNullOrEmpty($DotnetExe)) {
            $GateADetail = "Unity Roslyn csc.dll / dotnet.exe not installed or not discoverable from Bee .rsp files"
            if ($RequireRoslyn) {
                $GateAStatus = "FAILED"
                Add-GateError "[roslyn-prereq] $GateADetail"
            } else {
                $GateAStatus = "SKIPPED"
                Write-Host "[Gate A | Roslyn] SKIPPED: $GateADetail"
            }
        } else {
            $GateAErrorsBefore = $Errors.Count
            $TmpOut = Join-Path ([System.IO.Path]::GetTempPath()) ("unity_offline_csc_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
            New-Item -ItemType Directory -Force -Path $TmpOut | Out-Null
            Push-Location -LiteralPath $ResolvedProjectDir
            try {
                $DagRel = "Library/Bee/artifacts/$($DagDir.Name)"
                $TmpFwd = $TmpOut.Replace('\', '/')
                $BuiltAssemblies = [System.Collections.Generic.List[string]]::new()

                foreach ($Asm in $Assemblies) {
                    $RspPath = Join-Path $DagDir.FullName "$Asm.rsp"
                    if (-not (Test-Path -LiteralPath $RspPath)) {
                        Add-GateError "[roslyn-compile] Missing Bee response file: $RspPath"
                        continue
                    }

                    $RspLines = @(Get-Content -LiteralPath $RspPath | Where-Object { $_ -notmatch '^-out:|^-refout:|^-pdb:' } | ForEach-Object {
                        $Line = $_
                        foreach ($Prev in $BuiltAssemblies) {
                            $PrevRef = Join-Path $TmpOut "$Prev.ref.dll"
                            if (Test-Path -LiteralPath $PrevRef) {
                                $Line = $Line -replace [regex]::Escape("$DagRel/$Prev.ref.dll"), "$TmpFwd/$Prev.ref.dll"
                            }
                        }
                        $Line
                    })

                    $TmpRsp = Join-Path $TmpOut "$Asm.rsp"
                    Write-Utf8NoBomText $TmpRsp (($RspLines -join "`n") + "`n")

                    $PrevEap = $ErrorActionPreference
                    $ErrorActionPreference = "Continue"
                    try {
                        $OutText = @(& $DotnetExe $CscDll "@$TmpRsp" "-out:$TmpOut\$Asm.dll" "-refout:$TmpOut\$Asm.ref.dll" 2>&1 | ForEach-Object { $_.ToString() })
                        $CscExit = $LASTEXITCODE
                    } finally {
                        $ErrorActionPreference = $PrevEap
                    }

                    if ($CscExit -ne 0) {
                        $FirstErr = ($OutText | Where-Object { $_ -match "error CS" } | Select-Object -First 3) -join " | "
                        if ([string]::IsNullOrWhiteSpace($FirstErr)) {
                            $FirstErr = ($OutText | Select-Object -First 3) -join " | "
                        }
                        Add-GateError "[roslyn-compile] Assembly '$Asm' failed (exit=$CscExit): $FirstErr"
                    } else {
                        $BuiltAssemblies.Add($Asm)
                    }
                }
            } finally {
                Pop-Location
                Remove-Item -Recurse -Force -LiteralPath $TmpOut -ErrorAction SilentlyContinue
            }

            if ($Errors.Count -eq $GateAErrorsBefore) {
                $GateAStatus = "PASSED"
                $GateADetail = "Compiled $($Assemblies.Count) assembly(ies) lock-free via Unity Roslyn csc.dll"
                Write-Host "[Gate A | Roslyn] PASSED: $GateADetail"
            } else {
                $GateAStatus = "FAILED"
                $GateADetail = "One or more assemblies failed Roslyn compilation"
            }
        }
    }
}

# ==============================================================================
# Gate B: Portable Zero-Fake-Config JSON <-> C# Cross-Reference Validator
# ==============================================================================
$GateBStatus = "SKIPPED"
$GateBFindings = 0
$JsonFiles = @()
$CsFiles = @()

if (-not [string]::IsNullOrWhiteSpace($ResolvedScriptsDir)) {
    $CsFiles = @(Get-ChildItem -LiteralPath $ResolvedScriptsDir -Filter "*.cs" -Recurse -File | Sort-Object FullName)
}
if (-not [string]::IsNullOrWhiteSpace($ResolvedDataDir)) {
    $JsonFiles = @(Get-ChildItem -LiteralPath $ResolvedDataDir -Filter "*.json" -Recurse -File | Sort-Object FullName)
}

if (-not [string]::IsNullOrWhiteSpace($ResolvedDataDir) -and -not [string]::IsNullOrWhiteSpace($ResolvedScriptsDir)) {
    $GateBErrorsBefore = $Errors.Count
    $KeyToFiles = @{}

    foreach ($Jf in $JsonFiles) {
        $RelJson = Get-RelativeDisplayPath $ResolvedDataDir $Jf.FullName
        try {
            $RawJson = Read-Utf8Text $Jf.FullName
            $ParsedObj = $RawJson | ConvertFrom-Json
            Collect-JsonKeys $ParsedObj $RelJson $KeyToFiles
        } catch {
            Add-GateError "[json-syntax] Invalid JSON in ${RelJson}: $($_.Exception.Message)"
        }
    }

    $CodeChunks = [System.Collections.Generic.List[string]]::new()
    $ScriptLookupHits = [System.Collections.Generic.List[PSCustomObject]]::new()
    $LookupRegex = [regex]::new(
        '(?:\bConfigKey|\bGetConfig(?:Int|Float|Bool|String|Value)?|\[ConfigField)\s*\(\s*"([A-Za-z_][A-Za-z0-9_.-]*)"\s*\)',
        [System.Text.RegularExpressions.RegexOptions]::None
    )

    foreach ($Cf in $CsFiles) {
        $RelCs = Get-RelativeDisplayPath $ResolvedScriptsDir $Cf.FullName
        $Stripped = Strip-CSharpCommentsPreserveStrings (Read-Utf8Text $Cf.FullName)
        $CodeChunks.Add($Stripped)
        foreach ($Match in $LookupRegex.Matches($Stripped)) {
            $ScriptLookupHits.Add([PSCustomObject]@{
                File = $RelCs
                Key  = $Match.Groups[1].Value
            })
        }
    }
    $CsCorpus = $CodeChunks -join "`n"

    # Direction 1: Dead/unreferenced JSON config keys
    foreach ($Key in ($KeyToFiles.Keys | Sort-Object)) {
        $Pattern = "(?i)\b" + [regex]::Escape($Key) + "\b"
        if ($CsCorpus -notmatch $Pattern) {
            $GateBFindings++
            $SrcList = (@($KeyToFiles[$Key]) | Sort-Object) -join ", "
            $Msg = "[dead-config] JSON key '$Key' (in $SrcList) is never referenced in active C# scripts."
            if ($FailOnDeadConfig) {
                Add-GateError $Msg
            } else {
                Add-GateWarning $Msg
            }
        }
    }

    # Direction 2: Phantom script config references not defined in JSON
    $DefinedKeySet = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($K in $KeyToFiles.Keys) {
        [void]$DefinedKeySet.Add($K)
    }

    $ReportedPhantom = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($Hit in $ScriptLookupHits) {
        if (-not $DefinedKeySet.Contains($Hit.Key)) {
            $Dedup = "$($Hit.File)::$($Hit.Key)"
            if ($ReportedPhantom.Add($Dedup)) {
                $GateBFindings++
                $Msg = "[phantom-config] Script '$($Hit.File)' references config key '$($Hit.Key)' which does not exist in DataDir JSON files."
                if ($FailOnDeadConfig) {
                    Add-GateError $Msg
                } else {
                    Add-GateWarning $Msg
                }
            }
        }
    }

    if ($Errors.Count -gt $GateBErrorsBefore) {
        $GateBStatus = "FAILED"
    } elseif ($GateBFindings -gt 0) {
        $GateBStatus = "WARN"
        Write-Host "[Gate B | Zero-Fake-Config] WARN: $GateBFindings finding(s) detected (pass -FailOnDeadConfig to enforce exit 1)."
    } else {
        $GateBStatus = "PASSED"
        Write-Host "[Gate B | Zero-Fake-Config] PASSED: Verified $($KeyToFiles.Count) JSON key(s) across $($JsonFiles.Count) file(s) against $($CsFiles.Count) C# file(s)."
    }
} else {
    Write-Host "[Gate B | Zero-Fake-Config] SKIPPED: Requires both -DataDir and -ScriptsDir."
}

# ==============================================================================
# Gate C: Portable Unity Main-Thread Anti-Deadlock Scanner
# ==============================================================================
$GateCStatus = "SKIPPED"
$DeadlockRegex = [regex]::new(
    '\.GetAwaiter\s*\(\s*\)\s*\.GetResult\s*\(\s*\)|\.Wait\s*\(|\.Result\b',
    [System.Text.RegularExpressions.RegexOptions]::None
)

if (-not [string]::IsNullOrWhiteSpace($ResolvedScriptsDir)) {
    $GateCErrorsBefore = $Errors.Count
    $ScannedRuntimeFiles = 0

    foreach ($Cf in $CsFiles) {
        $RelCs = Get-RelativeDisplayPath $ResolvedScriptsDir $Cf.FullName
        if (Test-PathMatchesAllowlist $RelCs $DeadlockAllowlistPaths) {
            continue
        }
        $ScannedRuntimeFiles++
        $RawCs = Read-Utf8Text $Cf.FullName
        $SanitizedCs = Strip-CSharpStringsAndCommentsPreserveLines $RawCs $DeadlockAllowMarker
        $Lines = $SanitizedCs -split "`r?`n"

        for ($Idx = 0; $Idx -lt $Lines.Length; $Idx++) {
            $LineNum = $Idx + 1
            $CodePart = $Lines[$Idx]

            if ($CodePart.Contains("__GATE_C_ALLOW_LINE__") -or [string]::IsNullOrWhiteSpace($CodePart)) {
                continue
            }

            $MatchesFound = $DeadlockRegex.Matches($CodePart)
            if ($MatchesFound.Count -gt 0) {
                $Tokens = (@($MatchesFound | ForEach-Object { $_.Value.Trim() }) | Select-Object -Unique) -join ", "
                Add-GateError "[anti-deadlock] ${RelCs}:${LineNum} Blocking sync wait ($Tokens) forbidden on Unity main thread."
            }
        }
    }

    if ($Errors.Count -eq $GateCErrorsBefore) {
        $GateCStatus = "PASSED"
        Write-Host "[Gate C | Anti-Deadlock] PASSED: Scanned $ScannedRuntimeFiles runtime C# file(s) with 0 blocking waits."
    } else {
        $GateCStatus = "FAILED"
    }
} else {
    Write-Host "[Gate C | Anti-Deadlock] SKIPPED: Requires -ScriptsDir."
}

# ==============================================================================
# Summary & Deterministic Exit
# ==============================================================================
foreach ($Warn in $Warnings) {
    Write-Host "  [WARN] $Warn"
}

Write-Host "SUMMARY | GateA=$GateAStatus | GateB=$GateBStatus | GateC=$GateCStatus | Errors=$($Errors.Count) | Warnings=$($Warnings.Count)"

if ($Errors.Count -gt 0) {
    Write-Host "UNITY OFFLINE GATE FAILED ($($Errors.Count) error(s)):"
    foreach ($Err in $Errors) {
        Write-Host "  - $Err"
    }
    exit 1
}

Write-Host "UNITY OFFLINE GATE PASSED (0 errors)"
exit 0
