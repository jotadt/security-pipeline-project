# Secure Pipeline Project

*[Versão em português disponível em README.pt.md](README.pt.md)*

A minimal Flask API used as a testbed for building a security-hardened CI/CD
pipeline from scratch — SAST, SCA, and Poisoned Pipeline Execution (PPE)
mitigations, with Azure OIDC Federation deployment (in progress).

This project was built incrementally, phase by phase, documenting real
configuration issues encountered along the way — not a polished pipeline
assembled in one shot. The troubleshooting log below is deliberately part
of the deliverable: debugging scanner integration issues is as much a part
of this skill set as writing the configuration itself.

## Architecture

```
Developer push / PR
        ↓
[build-and-test] → installs dependencies, smoke-tests the app
[sast]            → Semgrep, diff-aware, scans only changed code
[sca]             → pip-audit, scans the full dependency manifest
        ↓
Branch protection gate (all 3 checks required) → merge to main
        ↓
(planned) Deploy to Azure via OIDC Federation — no stored secrets
```

## Phases Implemented

### Phase 0 — Minimal Flask API
A trivial API (`/health`, `/perfumes`, `/perfumes/<id>`) — the application
itself is intentionally uninteresting; the pipeline around it is the point.

### Phase 1 — Basic CI
A GitHub Actions workflow that installs dependencies and smoke-tests the
`/health` endpoint. No security tooling yet — established as a clean
baseline before layering anything on top.

### Phase 2 — SAST (Semgrep)
Static analysis integrated in diff-aware mode (`semgrep ci`), scoped to
only the lines changed in a given PR rather than the whole codebase — the
same baseline/incremental principle used for legacy codebase adoption.

A deliberately vulnerable SQL injection endpoint (string-concatenated
query in `/search`) was introduced to validate detection, then fixed with
a parameterized query once confirmed.

### Phase 3 — SCA (pip-audit)
Dependency scanning against the OSV database. A deliberately outdated
`urllib3` version (with a known ReDoS CVE) was introduced to validate
detection, then upgraded alongside an unrelated Flask CVE the scanner
also surfaced.

### Phase 4 — Pipeline Hardening (PPE Mitigation)
- Workflow uses `pull_request` (not `pull_request_target`), ensuring
  forked PRs never run with base-branch secrets or elevated permissions.
- "Require approval for first-time contributors" enabled for fork PR
  workflows.
- Branch protection on `main` requires all three CI jobs
  (`build-and-test`, `sast`, `sca`) to pass before merge, and forbids
  direct pushes.
- All third-party GitHub Actions are pinned to full commit SHAs, not
  mutable tags — Semgrep itself flagged this as a supply-chain risk
  during Phase 3 (see Lessons Learned below).

## Lessons Learned — Real Troubleshooting Incidents

These are kept intentionally, including the mistakes, because debugging
scanner integration issues is itself the relevant skill being demonstrated.

**1. Silent scanner failure (Phase 2).**
The deprecated `semgrep/semgrep-action@v1` pinned an outdated Semgrep
engine that crashed (`ValueError: invalid rule severity value: MEDIUM`)
when given the current `p/ci` ruleset — but GitHub Actions reported the
job as **succeeded**, since the action didn't propagate the crash as a
failed exit code. The pipeline was green while performing zero actual
analysis. Fixed by running the official `semgrep/semgrep` Docker image
directly, with a pinned version, instead of the unmaintained wrapper
action.

**2. False negative by severity, not by detection (Phase 2).**
With the `p/ci` ruleset alone, a rule matching the SQL injection pattern
fired but was not configured as blocking. Widening the ruleset to
`p/ci + p/python + p/owasp-top-ten` surfaced the same vulnerability
through two independent rules, both blocking. Lesson: "the scanner
didn't flag it" and "the scanner flagged it but isn't configured to
block on it" are different failure modes, and only one of them is a
true negative.

**3. Mutable Action references as a supply-chain risk (Phase 3).**
Semgrep's own `p/ci` ruleset flagged `actions/checkout@v4` and
`actions/setup-python@v5` as mutable tag references — citing real
supply-chain compromises of other GitHub Actions via tag repointing.
Fixed by pinning to full 40-character commit SHAs.

**4. Stale dependency file reaching CI (Phase 3).**
A `requirements.txt` fix committed without first confirming the file's
actual on-disk content resulted in the old, vulnerable version still
being scanned by CI. Confirmed and fixed by checking `git show
HEAD:requirements.txt` directly against the remote, rather than trusting
local assumptions about what had been saved.

## Running Locally

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## Status / Next Steps

- [ ] Phase 5 — Azure OIDC Federation deployment (no stored secrets)
- [ ] Phase 6 — STRIDE threat model of the pipeline itself (OWASP Threat
      Dragon)