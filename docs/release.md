# Candidate qualification and publication

The application ships as a single-platform `linux/amd64` OCI archive. Complete qualification executes static/frontend checks, Go tests, backend tests, API regression and browser journeys with their existing exact-once coverage and cleanup audits. Publication copies a qualified manifest with `skopeo copy --preserve-digests`; it never rebuilds the application.

## Content identities and source provenance

`scripts/release/content.py` fingerprints committed paths, modes and Git objects including application, version data, tests, fixtures, tools, workflows and unknown files. Only designated regular documentation is excluded. An executable Markdown file or a Markdown fixture still changes identity.

## Qualification routes

Push, PR, manual and tag runs serialize equivalent content and recheck existing evidence under the lock. A miss or `force_full=true` builds one candidate and requires candidate, static, backend, API and browser success. See [validation](ci.md#validation).

Reuse requires the same content, a trusted successful producer in this repository, and an original full verification less than 30 days old. The coordinator checks sources, run attempts, artifact bytes, OCI digests and runner checksum. A missing or expired candidate causes full verification. Corrupt evidence blocks promotion. The receipt records the target and original build separately, keeping the original age and bytes.

Version data at `frontend-react/public/static/release.json` participates in full validation. The build serves it at `/static/release.json`. The [notification tests](../frontend-react/docs/version-updates.md) and `browser/release.spec.ts` check the actual release entries, upgrade prompt and acknowledgment.

## Publication and immutable candidate checks

Only promotion has `packages: write`. It validates the current receipt/content/target revision, copies the final candidate to the exact destination tags and reads back each raw registry manifest to compare its digest. Manifest rewrites fail. Candidate construction never pushes images or build cache to GHCR.

Candidate inspection verifies one supported OCI manifest/config and every blob. Layers are hashed in bounded chunks with descriptor sizes checked; missing, nonregular, unsupported or truncated payloads fail before load/publication. The archive checksum is independent. API/browser audits retain actual candidate identity, successful exact-once outcomes and owned cleanup; cloud cleanup remains independently required.

Tags use `vMAJOR.MINOR.PATCH`, optionally with SemVer prerelease identifiers. Build metadata is excluded from image tags. Prereleases publish only their complete version and SHA tag; stable releases additionally publish major/minor aliases and `latest`. `scripts/release/tags.py` checks the entire destination set before registry writes. Promotion requires the full clean target revision; synthetic local validation is restricted to loopback destinations.

## Digest terminology

The OCI manifest digest identifies the registry artifact. The config digest identifies the image configuration and is Docker's local image ID with the classic image store. They are different hashes. The archive checksum additionally identifies the transported tar file; the same OCI image could otherwise be repackaged into a different tar.

API and browser qualification runners explicitly select the classic `overlay2`
image store before loading any candidate or creating owned environments. The
containerd image store uses a manifest/index digest for the local image ID;
its default on newer hosted runners does not satisfy this config-ID verification
contract. The runner setup checks the selected driver and retains the strict
loaded-config and runtime identity checks. This setting applies only to the
disposable CI runner, not application deployments.

Loading into Docker uses `skopeo copy` to a temporary Docker archive followed by the installed Docker CLI's `docker load`. Docker may require a different transport manifest format; the config digest must remain unchanged. Publication uses the original OCI archive, preserving the original OCI manifest. This avoids older Skopeo versions' `docker-daemon:` API incompatibility with newer Docker engines. Temporary transport archives are removed after loading.

## Local qualification of an uncommitted workspace

A local dirty workspace is not presented as its base commit. Freeze application and fixture changes, then copy a source snapshot outside the working tree. The recorded fingerprint hashes the copied paths, modes and contents. Subsequent documentation edits in the original workspace cannot alter the candidate source snapshot.

```bash
# Run from the repository root. Use new, owned output paths.
uv run --project backend python scripts/release/candidate.py source \
  --allow-dirty --snapshot /tmp/mc-admin-candidate-source \
  --output /tmp/mc-admin-candidate-source.json

# Build only from the copied source. Build its Go executable with go.mod's version.
docker build -t mc-admin:local-candidate /tmp/mc-admin-candidate-source
mkdir -p /tmp/mc-admin-candidate
make -C /tmp/mc-admin-candidate-source/e2e build
cp /tmp/mc-admin-candidate-source/e2e/bin/mc-admin-e2e /tmp/mc-admin-candidate/
docker save --output /tmp/mc-admin-candidate/application.docker.tar mc-admin:local-candidate
skopeo copy docker-archive:/tmp/mc-admin-candidate/application.docker.tar \
  oci-archive:/tmp/mc-admin-candidate/application.oci.tar
rm /tmp/mc-admin-candidate/application.docker.tar
uv run --project backend python scripts/release/candidate.py capture \
  --directory /tmp/mc-admin-candidate --source /tmp/mc-admin-candidate-source.json
uv run --project backend python scripts/release/candidate.py load \
  --directory /tmp/mc-admin-candidate --output /tmp/mc-admin-candidate-loaded.json
```

Run only change-related API, browser, workload or deployment checks against the returned `local_image_id`. Keep the OCI manifest digest and source fingerprint alongside those reports. Delivery requires a current-target GitHub Actions qualification receipt. This local dirty-source evidence cannot satisfy the CI `verify --revision <SHA>` requirement, which demands the matching clean checkout.

## Executable gate checks

`backend/tests/ci/test_release_gates.py` injects unsuccessful results for every required gate, checks source/artifact mismatches and verifies tag policy. Its subprocess checks run the actual promotion CLI with synthetic archives and a recording external-command adapter: invalid source inputs never reach that adapter, while valid clean or explicitly local inputs do. `scripts/release/verify_local.py` additionally runs a disposable loopback registry, confirms rejected gates create no registry repository, loads a synthetic OCI image, and verifies that a successful copy retains the exact manifest digest. The registry is labeled with a random owner, bound to loopback, and removed only after its identity is checked; its data and temporary local image tag are also removed.

```bash
cd backend
uv run pytest tests/ci/test_release_gates.py
cd ..
uv run --project backend python -m scripts.release.verify_local \
  --output /tmp/mc-admin-local-promotion.json
```

This synthetic image checks the transfer and gate mechanism. It is not an application regression run or a production publication. Real GHCR credentials, a version tag and approved source selection remain separate from local validation. The workflow is statically validated with pinned actionlint; local execution does not claim that a remote GitHub Actions run has occurred.

After the actual candidate's static, backend, API and browser evidence is complete, the same loopback exercise can consume that candidate and its real qualification receipt:

```bash
uv run --project backend python -m scripts.release.verify_local \
  --candidate /tmp/mc-admin-candidate --receipt /tmp/qualified-local.json \
  --output /tmp/mc-admin-application-promotion.json
```

Both options are required together. The script verifies the candidate archive and receipt before creating a registry, reuses the receipt for the successful copy, records its checksum, and tests each necessary gate's failed/cancelled/skipped/missing variants without registry writes. It does not generate successful qualification for an unverified application.
