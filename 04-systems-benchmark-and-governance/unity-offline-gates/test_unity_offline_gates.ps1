<#
.SYNOPSIS
    Controlled RED -> GREEN self-test suite for unity-offline-roslyn-and-config-gate.ps1.
    Compatible with Windows PowerShell 5.1 and cross-platform PowerShell 7 (pwsh) on Linux/macOS CI.
#>
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$SuiteDir = $PSScriptRoot
$GateScript = Join-Path $SuiteDir "unity-offline-roslyn-and-config-gate.ps1"
$FixturesDir = Join-Path $SuiteDir "test-fixtures"

if (-not (Test-Path -LiteralPath $GateScript)) {
    Write-Error "Gate script not found: $GateScript"
    exit 1
}

$PsExe = (Get-Process -Id $PID).Path
$IsWindowsHost = ($env:OS -eq "Windows_NT")
$Passed = 0
$Failed = 0

function Invoke-Gate([string[]]$GateArgs) {
    $InvokeArgs = [System.Collections.Generic.List[string]]::new()
    $InvokeArgs.Add("-NoProfile")
    if ($IsWindowsHost) {
        $InvokeArgs.Add("-ExecutionPolicy")
        $InvokeArgs.Add("Bypass")
    }
    $InvokeArgs.Add("-File")
    $InvokeArgs.Add($GateScript)
    foreach ($Arg in $GateArgs) {
        $InvokeArgs.Add($Arg)
    }

    $PrevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $Lines = @(& $PsExe @($InvokeArgs.ToArray()) 2>&1 | ForEach-Object { $_.ToString() })
        $Code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $PrevEap
    }

    return [PSCustomObject]@{
        ExitCode = $Code
        Output   = ($Lines -join "`n")
    }
}

function Assert-Case(
    [string]$Name,
    [PSCustomObject]$Result,
    [int]$ExpectedExit,
    [string[]]$MustContain,
    [string[]]$MustNotContain = @()
) {
    $Issues = [System.Collections.Generic.List[string]]::new()
    if ($Result.ExitCode -ne $ExpectedExit) {
        $Issues.Add("expected exit=$ExpectedExit, got exit=$($Result.ExitCode)")
    }
    foreach ($Needle in $MustContain) {
        if ($Result.Output.IndexOf($Needle, [System.StringComparison]::Ordinal) -lt 0) {
            $Issues.Add("missing expected diagnostic '$Needle'")
        }
    }
    foreach ($Forbidden in $MustNotContain) {
        if ($Result.Output.IndexOf($Forbidden, [System.StringComparison]::Ordinal) -ge 0) {
            $Issues.Add("unexpected output marker '$Forbidden'")
        }
    }

    if ($Issues.Count -eq 0) {
        $script:Passed++
        Write-Host "[PASS] $Name (exit=$($Result.ExitCode))"
    } else {
        $script:Failed++
        Write-Host "[FAIL] $Name :: $($Issues -join '; ')"
        Write-Host "---- captured output ----"
        Write-Host $Result.Output
        Write-Host "-------------------------"
    }
}

# --- Controlled RED 1: Dead JSON config key + phantom C# config lookup ---
$DeadDir = Join-Path $FixturesDir "fail-dead-config"
$ResDead = Invoke-Gate @(
    "-DataDir", (Join-Path $DeadDir "data"),
    "-ScriptsDir", (Join-Path $DeadDir "scripts"),
    "-SkipRoslyn",
    "-FailOnDeadConfig"
)
Assert-Case "RED_1_fail_dead_and_phantom_config" $ResDead 1 @(
    "GateA=SKIPPED",
    "GateB=FAILED",
    "GateC=PASSED",
    "[dead-config]",
    "legacyUnusedThreshold",
    "[phantom-config]",
    "phantomMissingLimit"
) @("GateA=PASSED")

# --- Controlled RED 2: Blocking Unity main-thread sync waits ---
$LockDir = Join-Path $FixturesDir "fail-deadlock"
$ResLock = Invoke-Gate @(
    "-DataDir", (Join-Path $LockDir "data"),
    "-ScriptsDir", (Join-Path $LockDir "scripts"),
    "-SkipRoslyn",
    "-FailOnDeadConfig"
)
Assert-Case "RED_2_fail_main_thread_deadlocks" $ResLock 1 @(
    "GateA=SKIPPED",
    "GateB=PASSED",
    "GateC=FAILED",
    "[anti-deadlock]",
    ".GetAwaiter().GetResult()",
    ".Result",
    ".Wait("
) @("GateA=PASSED")

# --- Controlled RED 3: Strict -RequireRoslyn without Unity Bee cache must fail ---
$PassDir = Join-Path $FixturesDir "pass-case"
$ResReqRoslyn = Invoke-Gate @(
    "-UnityProjectDir", $PassDir,
    "-DataDir", (Join-Path $PassDir "data"),
    "-ScriptsDir", (Join-Path $PassDir "scripts"),
    "-RequireRoslyn",
    "-FailOnDeadConfig"
)
Assert-Case "RED_3_require_roslyn_without_bee_cache" $ResReqRoslyn 1 @(
    "GateA=FAILED",
    "[roslyn-prereq]"
) @("GateA=PASSED")

# --- Controlled GREEN 1: Clean pass-case with -SkipRoslyn ---
$ResPassSkip = Invoke-Gate @(
    "-DataDir", (Join-Path $PassDir "data"),
    "-ScriptsDir", (Join-Path $PassDir "scripts"),
    "-SkipRoslyn",
    "-FailOnDeadConfig"
)
Assert-Case "GREEN_1_pass_case_skip_roslyn" $ResPassSkip 0 @(
    "GateA=SKIPPED",
    "GateB=PASSED",
    "GateC=PASSED",
    "UNITY OFFLINE GATE PASSED"
) @("GateA=PASSED")

# --- Controlled GREEN 2: Non-Unity runner without -SkipRoslyn honestly SKIPS Gate A (never mocks PASSED) ---
$ResHonestSkip = Invoke-Gate @(
    "-UnityProjectDir", $PassDir,
    "-DataDir", (Join-Path $PassDir "data"),
    "-ScriptsDir", (Join-Path $PassDir "scripts"),
    "-FailOnDeadConfig"
)
Assert-Case "GREEN_2_honest_roslyn_skip_without_unity_bee" $ResHonestSkip 0 @(
    "[Gate A | Roslyn] SKIPPED:",
    "GateA=SKIPPED",
    "GateB=PASSED",
    "GateC=PASSED"
) @("GateA=PASSED")

Write-Host "UNITY_OFFLINE_GATES_SELF_TEST | Passed=$Passed | Failed=$Failed"
if ($Failed -gt 0) {
    exit 1
}
exit 0
