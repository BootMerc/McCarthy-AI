# ADR-0011: Development and verification protocol

- Status: Accepted, with the owner's requirements recorded below
- Applies to: all phases

## Context

The owner requires that development and verification happen against the real project
repository, not a disconnected sandbox, and that nothing is reported as tested or verified
unless the command was actually run and its output was seen.

## Decision

- **Where.** The repository is `C:\Dev\mccarthy-ai`, outside OneDrive to avoid sync and Docker
  problems. The assistant reads and writes files there through the Filesystem MCP connector.
  The owner runs commands in PowerShell and provides the actual output.
- **Checkpoints.** Phase 1 runs one checkpoint at a time (CP0 to CP5). After each checkpoint
  the assistant stops, reports the files created, the decisions implemented and the commands to
  run, and waits for the owner's review. It never skips ahead.
- **Evidence states** used in `PROGRESS.md`:
  - `written`: the file exists and no command has been run for it
  - `verified`: the command, its exit status and its output were seen
  - `failed`: the output was seen and did not pass
  - `reported`: the owner states it passed, but the output was not shown to the assistant
  - `not run`: nothing has been done yet
- **Sandbox work.** The assistant may check files in its own sandbox to catch mistakes. Such
  results are reported separately as pre-flight, never count as verification, and are not
  recorded as test results.
- **Exit codes.** Verification commands are run through a helper that prints each exit code:

  ```powershell
  function Run { param([string]$c) Write-Host "`n> $c"; Invoke-Expression $c; Write-Host "exit=$LASTEXITCODE" }
  ```

- **Destructive commands.** Nothing that deletes data (for example `docker compose down -v`)
  runs without a clear warning and explicit confirmation. Normal verification never deletes
  existing project data. The CP5 stack smoke script runs its clean-start test in a separate
  Compose project with throwaway volumes and requires the project name to be typed before it
  removes anything.
- **Environment facts.** After CP0 the owner raised the Docker memory. Docker Desktop now
  reports 8 CPUs and 10,429,353,984 bytes (9,946 MiB, about 9.7 GiB), as given by the owner.
  The assistant does not change WSL or Docker memory settings. The default container limits
  are sized to fit ([ADR-0009](0009-resource-limits-and-global-protection.md)).

## Consequences

- Progress is slower than unattended development, and every claim is traceable to evidence.
- A claim without evidence is written as `written` or `not run`, never as verified.

## Verification

`PROGRESS.md` lists every claim with its evidence state and the command behind it.
