# Clean-Room Offline Unity Roslyn, Config & Anti-Deadlock Gates

A zero-dependency, domain-agnostic quality gate script ([`unity-offline-roslyn-and-config-gate.ps1`](unity-offline-roslyn-and-config-gate.ps1)) compatible with **Windows PowerShell 5.1** and **cross-platform PowerShell 7 (`pwsh`)** on Ubuntu Linux CI.

## Why These Three Gates Exist

1. **Gate A — Lock-Free Offline Unity Roslyn Compile (Local Windows Unity Runner Only)**: Invoking Unity Editor in batch mode solely to check C# compilation acquires Unity's project lockfile and stalls whenever an Editor instance is already open. Gate A parses Unity's existing Bee build response files (`Library/Bee/artifacts/*.dag/*.rsp`), rewrites output and inter-assembly `.ref.dll` paths into an isolated temp directory, and compiles target assemblies directly with Unity's bundled `dotnet.exe` + Roslyn `csc.dll` in seconds without touching `Library/` or acquiring Editor locks.
2. **Gate B — Zero-Fake-Config JSON ↔ C# Cross-Reference Validator (Portable CI)**: Strips C# comments (while intentionally preserving string literals because runtime config loaders reference JSON keys via string arguments such as `GetConfigInt("key")`) and performs lexical bidirectional verification—flagging unreferenced JSON keys (`[dead-config]`) and C# config lookups whose key does not exist in JSON (`[phantom-config]`). *(Scope boundary: lexical matching without full Roslyn AST binding means a JSON key appearing inside an arbitrary non-config string literal is treated as referenced; pair with Gate A Roslyn compile for strict typed symbol checks.)*
3. **Gate C — Unity Main-Thread Anti-Deadlock Scanner (Portable CI)**: Scans runtime C# scripts (excluding test paths and explicit `// ALLOW_BLOCKING_WAIT` markers) for blocking sync-over-async calls (`.GetAwaiter().GetResult()`, `.Result`, `.Wait(`) that deadlock Unity's `UnitySynchronizationContext`.

## Explicit Platform Scope

| Gate | Windows Unity Runner (Bee `.dag` + `csc.dll` installed) | Headless Linux / Non-Unity CI (`ubuntu-latest`) |
| --- | :---: | :---: |
| **Gate A: Roslyn `.rsp` → `csc.dll`** | Runs lock-free multi-assembly C# compile | **Explicitly `SKIPPED`** with diagnostic (never mocked as `PASSED`; `-RequireRoslyn` exits `1` if missing) |
| **Gate B: Zero-Fake-Config JSON ↔ C#** | Active (`-FailOnDeadConfig` enforces exit `1`) | Active (`-FailOnDeadConfig` enforces exit `1`) |
| **Gate C: Main-Thread Anti-Deadlock** | Active (enforces exit `1`) | Active (enforces exit `1`) |

## CLI Usage

### Portable CI Mode (Gate B + Gate C; Gate A Explicitly Skipped)

Windows PowerShell 5.1:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File 04-systems-benchmark-and-governance/unity-offline-gates/unity-offline-roslyn-and-config-gate.ps1 `
  -DataDir 04-systems-benchmark-and-governance/unity-offline-gates/test-fixtures/pass-case/data `
  -ScriptsDir 04-systems-benchmark-and-governance/unity-offline-gates/test-fixtures/pass-case/scripts `
  -SkipRoslyn -FailOnDeadConfig
```

Linux / macOS PowerShell 7 (`pwsh`):

```bash
pwsh -NoProfile -File 04-systems-benchmark-and-governance/unity-offline-gates/unity-offline-roslyn-and-config-gate.ps1 \
  -DataDir 04-systems-benchmark-and-governance/unity-offline-gates/test-fixtures/pass-case/data \
  -ScriptsDir 04-systems-benchmark-and-governance/unity-offline-gates/test-fixtures/pass-case/scripts \
  -SkipRoslyn -FailOnDeadConfig
```

### Local Windows Unity Runner (All 3 Gates Including Lock-Free Roslyn Compile)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File unity-offline-roslyn-and-config-gate.ps1 `
  -UnityProjectDir <UNITY_PROJECT_DIR> `
  -Assemblies Game.Core,Game.Runtime,Game.Editor `
  -DataDir <UNITY_PROJECT_DIR>/Assets/Resources/Data `
  -ScriptsDir <UNITY_PROJECT_DIR>/Assets/Scripts `
  -RequireRoslyn -FailOnDeadConfig
```

## Controlled RED → GREEN Self-Test Suite

Synthetic fixtures under [`test-fixtures/`](test-fixtures/) verify both failure detection (RED) and clean pass + honest skip semantics (GREEN):

| Fixture / Case | Expected Exit | Verified Assertion |
| --- | :---: | --- |
| [`test-fixtures/fail-dead-config/`](test-fixtures/fail-dead-config/) | `1` (RED) | Catches both `[dead-config]` (`legacyUnusedThreshold`, even when commented in C#) and `[phantom-config]` (`phantomMissingLimit`) |
| [`test-fixtures/fail-deadlock/`](test-fixtures/fail-deadlock/) | `1` (RED) | Catches `[anti-deadlock]` on `.GetAwaiter().GetResult()`, `.Result`, and `.Wait()` with exact file + line numbers |
| `-RequireRoslyn` without Bee `.dag` | `1` (RED) | Fails fast with `[roslyn-prereq]` when strict Roslyn compilation is requested on a non-Unity host |
| [`test-fixtures/pass-case/`](test-fixtures/pass-case/) (`-SkipRoslyn`) | `0` (GREEN) | Verifies Gate B + Gate C `PASSED`, respects `Tests/` allowlist and `// ALLOW_BLOCKING_WAIT`, and marks Gate A `SKIPPED` |
| [`test-fixtures/pass-case/`](test-fixtures/pass-case/) (no `-SkipRoslyn`, no Bee cache) | `0` (GREEN) | Confirms Gate A reports `SKIPPED` rather than mocking `PASSED` |

Run locally or in CI:

```powershell
# Windows PowerShell 5.1
powershell -NoProfile -ExecutionPolicy Bypass -File 04-systems-benchmark-and-governance/unity-offline-gates/test_unity_offline_gates.ps1
```

```bash
# Linux / macOS (pwsh) or cross-platform Python wrapper
pwsh -NoProfile -File 04-systems-benchmark-and-governance/unity-offline-gates/test_unity_offline_gates.ps1
python 04-systems-benchmark-and-governance/unity-offline-gates/test_unity_offline_gates.py
```
