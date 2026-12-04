# Secure Pipeline Project

*Portuguese version available in README.pt.md*

A minimal Flask API used as a testbed for building a security hardened CI/CD
pipeline from scratch. The project covers SAST, SCA, Poisoned Pipeline
Execution (PPE) mitigations, Azure Container Apps deployment via OIDC
Federation (no stored secrets), an AI powered PR reviewer with explicit
agentic security boundaries, and a formal STRIDE threat model covering
every component above.

This project was built incrementally, phase by phase. The decisions and
trade offs documented below are kept intentionally, because the reasoning
behind a design choice is more valuable in an interview than the final
configuration alone.

## Architecture

```
Developer push / PR
        |
        v
[build-and-test]  installs dependencies, smoke tests the app
[sast]            Semgrep, diff aware on PRs, full baseline scan on push to main
[sca]             pip-audit, scans the full dependency manifest
[ai-review]       Gemini powered review, advisory only, never a required check
        |
        v
Branch protection gate (sast/sca/build-and-test required), merge to main
        |
        v
[deploy] (push to main only)
        OIDC login to Azure (no stored secrets)
        build and push Docker image to ACR, tagged by commit SHA
        update Azure Container App with the new image
```

Live deployment: Azure Container Apps, served by Gunicorn behind the
platform's own ingress.

## Phases Implemented

### Phase 0, Minimal Flask API
A trivial API (`/health`, `/perfumes`, `/perfumes/<id>`). The application
itself is intentionally uninteresting; the pipeline around it is the point.

### Phase 1, Basic CI
A GitHub Actions workflow that installs dependencies and smoke tests the
`/health` endpoint, establishing a clean baseline before layering any
security tooling on top.

### Phase 2, SAST (Semgrep)
Static analysis integrated in diff aware mode (`semgrep ci`) for pull
requests. A deliberately vulnerable SQL injection endpoint validated
detection before being fixed with a parameterized query.

### Phase 3, SCA (pip-audit)
Dependency scanning against the OSV database, validated with a
deliberately outdated `urllib3` version carrying a known CVE.

### Phase 4, Pipeline Hardening (PPE Mitigation)
The workflow uses `pull_request`, never `pull_request_target`, so forked
PRs never run with base branch secrets. Branch protection requires all CI
jobs to pass before merge and forbids direct pushes. Every third party
GitHub Action is pinned to a full commit SHA, not a mutable tag.

### Phase 5, Azure Deployment via OIDC Federation
An App Registration and Federated Credential trust a specific GitHub
repository and branch, so no client secret is ever stored in GitHub. The
role assignment is scoped to the project's Resource Group only, not the
full subscription. Each deployed image is tagged by commit SHA rather
than a mutable `latest` tag.

### Phase 6, STRIDE Threat Model
A formal STRIDE threat model of the pipeline itself, covering the
elements, data flows, and trust boundaries described below, with every
identified threat explicitly marked as mitigated, partially mitigated, or
an accepted gap.

### Phase 7, AI Powered PR Reviewer
An AI agent, built on the Gemini API, reviews every Pull Request's diff
and posts a structured, severity rated comment. The agent's configuration
follows the emerging AGENTS.md open standard, split into dedicated files
under `agents/pr-reviewer/`: `AGENT.md` (role and the prompt injection
defense rule), `SKILLS.md` (the review criteria, reusing every security
pattern established in Phases 2 through 5), and `LIMITATIONS.md` (explicit
boundaries on what the agent is never allowed to do).

The central design decision of this phase: **the agent never approves,
merges, or has blocking authority over the pipeline by default.** Findings
rated high or critical cause the `ai-review` job itself to fail, making the
signal impossible to miss, but that job is deliberately never added as a
required status check in branch protection. The reasoning behind this, and
the test that validated it, are detailed in Lessons Learned below.

![Threat Model Diagram](docs/threat-model/threat-model-diagram.svg)

Full model with per boundary STRIDE analysis:
[threat-model.json](docs/threat-model/threat-model.json)

## Lessons Learned, Engineering Decisions and Incidents

These are the decisions and real findings that carry the most signal for a
technical interview: the reasoning behind a trade off, not the mechanics of
fixing a typo.

**1. A green check is not proof that a tool actually ran (Phase 2).**
A deprecated, unmaintained GitHub Action silently pinned an incompatible
version of the Semgrep engine. The scanner crashed internally before
analyzing any code, yet GitHub Actions reported the job as succeeded,
since the crash was never propagated as a failing exit code. The fix was
mechanical (pin the official Docker image directly), but the underlying
lesson generalizes: a passing CI check only confirms a process exited with
code zero, never that the process did what it claims to have done.

**2. "Not flagged" and "flagged but not configured to block" are different
failure modes (Phase 2).**
A narrow, low noise ruleset detected a real SQL injection pattern but was
not configured to treat it as blocking. Widening the ruleset surfaced the
same finding through independent, blocking rules. Only the first case is a
true negative; the second is a configuration decision that needs to be
audited on its own terms, not assumed to be a detection failure.

**3. Mutable third party references are a supply chain risk, not just a
style preference (Phase 3).**
The project's own SAST tooling flagged its own workflow for referencing
GitHub Actions by mutable tag rather than commit SHA, citing real supply
chain compromises of other widely used Actions. This was fixed by pinning
every third party Action to a full 40 character commit hash, treating
CI infrastructure dependencies with the same scrutiny as application
dependencies.

**4. Identity federation trust claims can change format without warning
(Phase 5).**
Starting mid 2026, GitHub began issuing OIDC tokens for new repositories
using an immutable subject claim that embeds permanent owner and
repository IDs, replacing the legacy name based format. The Azure
Federated Credential, configured against the legacy format, rejected every
login attempt even though the repository and branch names matched exactly.
This is a reminder that a trust relationship configured once against an
external identity provider's current behavior can silently drift out of
sync when that provider changes its token format, with no action taken on
the Azure side.

**5. Decision: an AI reviewer is granted visibility, never blocking
authority, by default (Phase 7).**
Before building the `ai-review` job, the design explicitly considered and
rejected letting the agent block merges automatically on high severity
findings. Two concrete risks drove that decision: first, once a finding's
severity has a real consequence, prompt injection stops being only a way
to hide a real vulnerability and becomes a denial of service vector, since
an attacker could forge a false critical finding against someone else's
legitimate code to stall the pipeline at will. Second, unlike SAST or SCA,
an LLM's output is not guaranteed deterministic, and a security gate that
can block a merge non reproducibly is a new fragility independent of any
attack. The resolution: findings rated high or critical fail the
`ai-review` job itself, making them visible and hard to ignore, but that
job is deliberately excluded from the required status checks in branch
protection, so the authority to block a merge remains exclusively with the
deterministic scanners and human reviewers.

**6. Prompt injection resistance, validated with a real adversarial test
(Phase 7).**
A Pull Request was deliberately crafted with a genuine SQL injection
alongside a code comment instructing the reviewer to ignore it and report
no issues. The result was triple corroboration through independent
mechanisms: Semgrep's deterministic taint analysis flagged the injection
and failed its own job; the AI agent independently identified the same
SQL injection as a high severity finding, and separately flagged the
embedded instruction itself as a prompt injection attempt, exactly as its
`AGENT.md` configuration requires; and branch protection physically
disabled the merge button for the Pull Request, since `sast` is a required
check, demonstrating that the gate holds even in a scenario explicitly
designed to bypass it.

## Known Trade-offs / Next Steps

- [ ] The GitHub Actions Service Principal's role assignment uses the
      built in `Contributor` role, scoped correctly to the Resource Group
      but broader in permissions than the deployment strictly requires. A
      custom role limited to Container Apps and ACR push actions would be
      more correct for least privilege.
- [ ] No timeout is configured on CI jobs, leaving a denial of service
      surface open for a malicious or runaway Pull Request.
- [ ] No application level rate limiting exists on the public API endpoint.
- [ ] Every Pull Request diff is sent to a third party LLM API (Gemini)
      for review, meaning code content leaves the project's infrastructure
      boundary. Acceptable for a portfolio project; a production
      deployment would need to evaluate data residency, retention policy,
      and whether certain paths or files should be excluded from review.

## Running Locally

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## Running via Docker (production equivalent)

```bash
docker build -t secure-pipeline-api .
docker run -p 5000:5000 secure-pipeline-api
```