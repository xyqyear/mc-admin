# CI scheduling and verification

## Scheduling budget

A full run executes static checks, frontend tests, Go tests and backend pytest alongside one application build. API and browser jobs deploy that candidate. [Release](release.md) describes reuse and promotion.

Each family plans once from current discovery. A five-minute target guides allocation without shortening business or cleanup deadlines. Keep [backend files and fixture groups](../backend/docs/test-planning.md), [API recipes](../e2e/docs/scheduling.md) and [browser isolation boundaries](../frontend-react/docs/browser-tests.md) intact. Each family checks actual execution against its plan. Explicit DNSPod runs remain separate.

## Historical feedback

`scripts/ci/timing_history.py` considers the ten most recent artifacts for a family. It uses compatible audited measurements from the same repository, excluding forks, expired artifacts and the current run. Missing data gets a positive estimate. Timing can change placement only. Only successful audited execution publishes new history.

## Evidence

| Artifact | Evidence |
| --- | --- |
| `backend-test-inventory` | Full inventory and deterministic shard plan |
| `backend-test-shard-N` | Selection manifest, precise setup/call/teardown timings, JUnit and raw coverage |
| `backend-test-reports` | Audited shard evidence and centrally combined coverage reports |
| `frontend-test-results` | Vitest JSON with individual test outcomes and durations |
| `go-test-results` | Race-enabled Go test JSON events, including per-test and package elapsed times |
| `api-results-N` | API plan, provider dependencies, lifecycle timings, outcomes, candidate identity and redacted diagnostics; cloud-dependent shards retain DNS/Minecraft observations and verified non-secret recovery manifests |
| `browser-results-*` | Assigned Playwright identities, durations, outcomes, wrapper timings and owned application evidence |
| `timing-history-backend`, `timing-history-api`, `timing-history-browser` | Successfully audited reusable costs with execution compatibility and source identity |

The backend audit verifies the original inventory, selection policy, plan identity, exact-once membership and successful phase outcomes. A collection manifest alone is never sufficient. Failed runs retain available evidence but cannot qualify an image. The Go JSON pipeline uses Bash `pipefail`; writing a report cannot turn failed tests into a successful candidate build.

Coverage instrumentation remains enabled in every backend shard. Only raw data is produced there; the audit job combines it and generates XML/HTML once. GitHub artifact uploads explicitly include hidden coverage files. Tool downloads use Dockerfile pins, bounded transport retries and SHA-256 verification; business assertions are not retried into success.

Committed backend log intervals and embedded API costs are cold-start scheduling estimates. Precise phase reports distinguish execution from queueing and automatically inform later compatible plans. Skipped, failed-to-start, cancelled or incomplete execution cannot contribute zero or reduced successful costs. Browser wrapper initialization and cleanup are measured separately so repeated fixture costs are not omitted from shard estimates.

## Validation

Follow [local test selection](../AGENTS.md#交付与测试要求). Push triggers **Qualify and Publish Application**. Match the run ID to the pushed SHA. Dispatch manually only if the automatic entry did not trigger or a forced full run is needed. Use `publish=false` for development. Changes to the E2E engine also require the API workflow with environment reuse disabled.

The primary agent waits once, silently, without parallel work or polling.

```bash
gh run watch <run-id> --exit-status --interval 60 --compact > <log-path> 2>&1
```

Resume the same command across tool yields. A lost connection leaves the result unknown. After exit, check `gh run view <run-id> --json headSha,status,conclusion,jobs,url` and the qualification receipt. Confirm the exact SHA, successful candidate/Go, static/frontend, backend, API and browser jobs including coverage and cleanup, or verified identical content with the original successful run, timestamp and image. For failures, inspect `gh run view <run-id> --log-failed`, fix, verify locally and push again.

## Cloud configuration and recovery

Every API shard uses the unrestricted `dns-e2e` Environment as a configuration store. It has no branch restrictions or protection rules; shard provider dependencies select configuration and recovery steps, and Huawei steps receive `HUAWEICLOUD_AK` and `HUAWEICLOUD_SK` when needed. These bindings apply to PR, automatic, manual and release runs. Missing required credentials, cancelled or missing execution, and residual managed records fail the API aggregate gate. Explicit DNSPod selection receives `E2E_EXTERNAL_CONFIG`.

Environment variables `HUAWEICLOUD_DNS_ZONE`, optional `HUAWEICLOUD_DNS_PARENT` and `HUAWEICLOUD_DNS_REGION` configure an existing public zone without committing account domains. The common environment ID supplies each run's relative name, followed by the optional parent. EXIT and unconditional recovery stop owned writers and reclaim managed cloud records using the domain and scope recorded in non-secret manifests and currently supplied credentials after success, failure or cancellation. Local Docker cleanup does not replace cloud verification. Explicit manual selection can disable reuse. See [DNS qualification and recovery](../e2e/suites/dns/README.md).
