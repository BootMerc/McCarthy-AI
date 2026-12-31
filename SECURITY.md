# Security Policy

## Supported versions

McCarthy AI is in active development and has not reached its `1.0.0` stable release. Security fixes
are currently prepared for the latest commit on the default `main` branch. There is no promise of
security updates for older commits, forks, beta snapshots or locally modified deployments.

## Reporting a vulnerability

**Please do not report security vulnerabilities through public GitHub issues, discussions or pull
requests.** Use GitHub's private vulnerability reporting for this repository:

<https://github.com/BootMerc/McCarthy-AI/security/advisories/new>

This creates a private report for the maintainers. Do not publish proof-of-concept code, exploit
details, credentials, private datasets or personal information before the issue has been assessed
and a coordinated disclosure plan has been agreed.

When reporting, include as much of the following as you can safely provide:

- The affected commit, version or deployment configuration.
- A concise description of the security impact and affected component.
- Reproduction steps using synthetic data and accounts you control.
- Any relevant logs with credentials, tokens, session cookies, personal data and uploaded content
  removed.
- A suggested mitigation, if known.

Do not access, modify, download or retain data that does not belong to you. Stop testing if you
encounter another person's data or a service disruption.

## Response and disclosure

The maintainers will review private reports and aim to acknowledge them as promptly as practical.
There is no guaranteed response or remediation service-level agreement. Please allow time for
validation and a coordinated fix before disclosing a vulnerability publicly. The maintainers may
ask for additional information or coordinate disclosure with the reporter.

## Scope and deployment responsibilities

Reports are welcome for security defects in McCarthy AI's own source code, API, frontend, Docker
configuration, authentication/session handling, data isolation, model artifact handling and
deployment/inference paths.

The project is self-hosted. Operators are responsible for their host, Docker daemon, network
exposure, HTTPS ingress, secrets, backups, monitoring, access controls and third-party integrations.
The default Compose configuration binds the frontend and diagnostic service ports to loopback;
changing that exposure requires an operator-managed HTTPS ingress and an environment-specific
security review. A successful CI run or local test suite is not a production security certification.

Do not use the project's issue tracker to disclose third-party vulnerabilities before following
the affected vendor's coordinated disclosure process. Do not conduct denial-of-service testing,
social engineering, physical attacks or testing against systems you do not own or have permission
to assess.
