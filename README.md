# Secure Pipeline Project

*Portuguese version available in README.pt.md*

A minimal Flask API used as a testbed for building a security hardened CI/CD
pipeline from scratch. The project covers SAST, SCA, Poisoned Pipeline
Execution (PPE) mitigations, Azure Container Apps deployment via OIDC
Federation (no stored secrets), and a formal STRIDE threat model of the
pipeline itself.

This project was built incrementally, phase by phase, documenting real
configuration issues encountered along the way. It is not a polished
pipeline assembled in one shot. The troubleshooting log below is
deliberately part of the deliverable: debugging scanner and cloud
integration issues is as much a part of this skill set as writing the
configuration itself.

## Architecture

```
Developer push / PR
        |
        v
[build-and-test]  installs dependencies, smoke tests the app
[sast]            Semgrep, diff aware on PRs, full baseline scan on push to main
[sca]             pip-audit, scans the full dependency manifest
        |
        v
Branch protection gate (all checks required), merge to main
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
`/health` endpoint. No security tooling yet, established as a clean
baseline before layering anything on top.

### Phase 2, SAST (Semgrep)
Static analysis integrated in diff aware mode (`semgrep ci`) for pull
requests. A deliberately vulnerable SQL injection endpoint (string
concatenated query in `/search`) was introduced to validate detection,
then fixed with a parameterized query once confirmed.

### Phase 3, SCA (pip-audit)
Dependency scanning against the OSV database. A deliberately outdated
`urllib3` version (with a known ReDoS CVE) was introduced to validate
detection, then upgraded alongside an unrelated Flask CVE the scanner
also surfaced.

### Phase 4, Pipeline Hardening (PPE Mitigation)
The workflow uses `pull_request`, not `pull_request_target`, ensuring
forked PRs never run with base branch secrets or elevated permissions.
"Require approval for first time contributors" is enabled for fork PR
workflows. Branch protection on `main` requires all CI jobs to pass before
merge and forbids direct pushes. All third party GitHub Actions are pinned
to full commit SHAs, not mutable tags.

### Phase 5, Azure Deployment via OIDC Federation
An App Registration and Federated Credential trust a specific GitHub
repository and branch, so no client secret is ever stored in GitHub. The
role assignment is scoped to the project's Resource Group only, not the
full subscription, though it remains broader than strictly needed (see
Known Trade-offs). The application is deployed to Azure Container Apps,
not App Service, after a real quota limitation documented below, via
Azure Container Registry. The `deploy` job only runs on `push` to `main`,
after `build-and-test`, `sast`, and `sca` all pass, and tags each image
with the commit SHA rather than a mutable `latest` tag. The production
server was switched from Flask's development server (Werkzeug) to
Gunicorn, removing a publicly visible "do not use in production" warning
that was live on the deployed endpoint.

### Phase 6, STRIDE Threat Model
A full STRIDE threat model of the pipeline itself, not the application,
the pipeline, covering 8 elements, 8 data flows, and 4 trust boundaries
from `git push` to the public facing API response.

![Threat Model Diagram](docs/threat-model/threat-model-diagram.svg)

Full model with per boundary STRIDE analysis:
[threat-model.json](docs/threat-model/threat-model.json)

Key gaps identified and deliberately left open (tracked in Known
Trade-offs below):
- Branch protection does not restrict repository owners by default
- The deploy Service Principal's `Contributor` role is broader than
  least privilege requires
- No job level timeout on CI runners, a denial of service surface for
  malicious pull requests
- No application level rate limiting on the public endpoint

## Lessons Learned, Real Troubleshooting Incidents

These are kept intentionally, mistakes included, because debugging
scanner and cloud integration issues is itself the relevant skill being
demonstrated.

**1. Silent scanner failure (Phase 2).**
The deprecated `semgrep/semgrep-action@v1` pinned an outdated Semgrep
engine that crashed (`ValueError: invalid rule severity value: MEDIUM`)
when given the current `p/ci` ruleset, but GitHub Actions reported the
job as succeeded, since the action did not propagate the crash as a
failed exit code. Fixed by running the official `semgrep/semgrep` Docker
image directly, with a pinned version.

**2. False negative by severity, not by detection (Phase 2).**
With the `p/ci` ruleset alone, a rule matching the SQL injection pattern
fired but was not configured as blocking. Widening to
`p/ci + p/python + p/owasp-top-ten` surfaced it through two independent
blocking rules. Not flagged and flagged but not configured to block are
different failure modes; only one is a true negative.

**3. Mutable Action references as a supply chain risk (Phase 3).**
Semgrep's own ruleset flagged `actions/checkout@v4` and
`actions/setup-python@v5` as mutable tag references, citing real supply
chain compromises of other GitHub Actions. Fixed by pinning to full
40 character commit SHAs, a fix that had to be reapplied twice, once per
job added later in the workflow, since diff aware scanning on pull
requests does not re-flag pre-existing unpinned references outside the
current diff. They only surfaced once a `push` to `main` triggered a
full baseline scan of the whole repository.

**4. Stale dependency file reaching CI (Phase 3).**
A `requirements.txt` fix committed without first confirming the file's
actual on disk content resulted in the old, vulnerable version still
being scanned. Confirmed and fixed by checking
`git show HEAD:requirements.txt` directly against the remote.

**5. Cloud quota limits are independent of billing credits (Phase 5).**
A Free Azure account with substantial available credit still failed to
provision an App Service F1 plan in three different regions
(`westeurope`, `eastus`, `centralus`), all reporting
`Current Limit (F1 App Service instances): 0`. Credits control how much
you can spend; quota is a separate, per resource type authorization limit
that can be zero on new accounts regardless of balance. Resolved by
switching the deployment target to Azure Container Apps instead of
waiting on a quota increase request.

**6. GitHub's immutable OIDC subject claim format (Phase 5).**
Starting July 15, 2026, GitHub automatically issues OIDC tokens using an
immutable subject format for new repositories,
`repo:<owner>@<owner_id>/<repo>@<repo_id>:ref:refs/heads/main`, instead
of the legacy name based format. The Azure Federated Credential,
configured with the legacy format, rejected every login attempt with
`AADSTS700213: No matching federated identity record found`, even though
owner and repo names matched exactly. Fixed by updating the federated
credential's subject to include the immutable owner and repository IDs,
which GitHub's own error log conveniently included in the failed
assertion.

## Known Trade-offs / Next Steps

- [ ] Role assignment for the GitHub Actions Service Principal currently
      uses the built in `Contributor` role, scoped correctly to the
      Resource Group but broader in permissions than strictly required
      (it could, for example, delete the ACR or Log Analytics workspace
      in the same group). A custom role limited to Container Apps and
      ACR push actions would be the more correct least privilege setup.
- [ ] No timeout configured on CI jobs, leaving a denial of service
      surface open for malicious pull requests.
- [ ] No application level rate limiting on the public API endpoint.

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