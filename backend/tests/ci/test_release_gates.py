import io
import json
import os
import subprocess
import sys
import tarfile

import pytest
import yaml

from tests.support.oci import ROOT, candidate, make_candidate

EXPECTED_GATES = {"candidate", "static", "backend", "api", "browser"}


def test_oci_archive_validates_actual_layer_payload(tmp_path):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        entry = tarfile.TarInfo("app/Chinese directory/config.txt")
        payload = b"independent layer bytes\x00\xff"
        entry.size = len(payload)
        archive.addfile(entry, io.BytesIO(payload))
    metadata = make_candidate(tmp_path, buffer.getvalue())
    assert candidate.verify(tmp_path) == metadata
    assert metadata["archive_sha256"] == candidate.file_digest(tmp_path / "application.oci.tar")


@pytest.mark.parametrize("fault,exception,message", [
    ("digest", ValueError, "^OCI blob digest or size mismatch$"),
    ("size", ValueError, "^OCI blob digest or size mismatch$"),
    ("missing", KeyError, "blobs/sha256/"),
    ("nonregular", ValueError, "^OCI member is not a regular file: blobs/sha256/"),
    ("unsupported", ValueError, "^Unsupported OCI digest$"),
])
def test_oci_archive_rejects_invalid_layer(tmp_path, fault, exception, message):
    with pytest.raises(exception, match=message):
        make_candidate(tmp_path, b"actual layer payload\x00\xff", fault)


def test_oci_archive_rejects_truncated_layer(tmp_path):
    make_candidate(tmp_path, b"layer payload spanning blocks" * 100)
    path = tmp_path / "application.oci.tar"
    with tarfile.open(path) as archive:
        layer = archive.getmembers()[-1]
    with path.open("r+b") as stream:
        stream.truncate(layer.offset_data + layer.size - 1)
    with pytest.raises(tarfile.ReadError, match="unexpected end"):
        candidate.inspect_archive(path)


@pytest.mark.parametrize("gate", sorted(EXPECTED_GATES))
@pytest.mark.parametrize("status", ["failure", "cancelled", "skipped", "", None])
def test_any_unsuccessful_required_gate_prevents_registry_execution(tmp_path, monkeypatch, gate, status):
    metadata = make_candidate(tmp_path)
    receipt = {"candidate": metadata, "gates": dict.fromkeys(EXPECTED_GATES, "success")}
    receipt["gates"][gate] = status
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(receipt))
    calls = []
    monkeypatch.setattr(candidate.subprocess, "run", lambda *args, **kwargs: calls.append(args))
    for insecure, destination in [(True, "127.0.0.1:5000/owned:test"), (False, "registry.example.invalid/owned:test")]:
        with pytest.raises(ValueError, match="did not succeed"):
            candidate.promote(tmp_path, path, [destination], revision=metadata["source"]["revision"], insecure=insecure)
    assert calls == []


def test_missing_gate_or_different_source_artifact_cannot_be_qualified(tmp_path):
    metadata = make_candidate(tmp_path)
    needs = {name: {"result": "success"} for name in EXPECTED_GATES}
    candidate.qualify(metadata, needs, revision="a" * 40)
    with pytest.raises(ValueError, match="source"):
        candidate.qualify(metadata, needs, revision="c" * 40)
    del needs["browser"]
    with pytest.raises(ValueError, match="incomplete"):
        candidate.qualify(metadata, needs)

    binary_directory = tmp_path / "bin"
    binary_directory.mkdir()
    registry_calls = tmp_path / "registry-calls.txt"
    external_command = binary_directory / "skopeo"
    external_command.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> "$REGISTRY_CALL_LOG"\nexit 97\n')
    external_command.chmod(0o700)
    environment = {**os.environ, "PATH": str(binary_directory) + os.pathsep + os.environ["PATH"], "REGISTRY_CALL_LOG": str(registry_calls)}
    receipt_path = tmp_path / "receipt.json"
    for insecure, revision, dirty, reaches_registry in [
        (False, None, False, False),
        (False, "a" * 7, False, False),
        (False, "c" * 40, False, False),
        (False, "a" * 40, True, False),
        (False, None, True, False),
        (True, "c" * 40, False, False),
        (True, "a" * 7, False, False),
        (True, "a" * 40, True, False),
        (False, "a" * 40, False, True),
        (True, "a" * 40, False, True),
        (True, None, True, True),
    ]:
        source = {**metadata, "source": {**metadata["source"], "dirty": dirty}}
        (tmp_path / "candidate.json").write_text(json.dumps(source))
        receipt_path.write_text(json.dumps({"candidate": source, "gates": dict.fromkeys(EXPECTED_GATES, "success")}))
        registry_calls.unlink(missing_ok=True)
        destination = "127.0.0.1:5000/owned:test" if insecure else "registry.example.invalid/owned:test"
        arguments = [sys.executable, str(ROOT / "scripts/release/candidate.py"), "promote", "--directory", str(tmp_path), "--receipt", str(receipt_path), "--destination", destination]
        if revision is not None:
            arguments.extend(["--revision", revision])
        if insecure:
            arguments.append("--insecure-loopback")
        result = subprocess.run(arguments, env=environment, capture_output=True, text=True, check=False)
        assert result.returncode != 0
        if reaches_registry:
            assert registry_calls.read_text().splitlines()[:2] == ["copy", "--preserve-digests"]
            assert "exit status 97" in result.stderr
        else:
            assert not registry_calls.exists(), (insecure, revision, dirty)
            assert "source" in result.stderr and "revision" in result.stderr

    metadata["config_digest"] = "sha256:" + "d" * 64
    (tmp_path / "candidate.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="differs"):
        candidate.verify(tmp_path)


def test_release_tag_and_destination_policy_runs_before_promotion(tmp_path):
    workflow = yaml.safe_load((ROOT / ".github/workflows/docker-image.yml").read_text())
    steps = workflow["jobs"]["promote"]["steps"]
    validation = next(step["run"] for step in steps if step.get("id") == "release-tag")
    promotion = next(step["run"] for step in steps if "candidate.py promote" in step.get("run", ""))
    revision = "a" * 40
    promotion = promotion.replace("${{ github.sha }}", revision)
    calls = tmp_path / "promotion-call.json"
    github_output = tmp_path / "github-output"
    adapter = tmp_path / "uv"
    adapter.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "if sys.argv[4].endswith('/tags.py'):\n"
        "    os.execv(sys.executable, [sys.executable, *sys.argv[4:]])\n"
        "assert sys.argv[4:6] == ['scripts/release/candidate.py', 'promote']\n"
        "Path(os.environ['PROMOTION_CALL']).write_text(json.dumps(sys.argv[4:]))\n"
        "Path(sys.argv[sys.argv.index('--output') + 1]).write_text('{}')\n"
    )
    adapter.chmod(0o700)
    environment = {
        **os.environ, "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
        "GITHUB_OUTPUT": str(github_output), "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
        "GITHUB_REPOSITORY": "Owned/MC-Admin", "GITHUB_SHA": revision, "PROMOTION_CALL": str(calls),
    }
    for tag, stable in [
        ("v6.0.0-beta.1", False), ("v6.0.0-rc.0", False), ("v6.0.0-0.alpha-01", False),
        ("v0.0.0", True), ("v6.0.0", True), ("v10.22.333", True),
    ]:
        github_output.unlink(missing_ok=True)
        result = subprocess.run(["bash", "-e", "-c", validation], cwd=ROOT, env={**environment, "GITHUB_REF_NAME": tag}, capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stderr
        assert github_output.read_text() == f"stable={str(stable).lower()}\n"
    for tag in [
        "6.0.0-beta.1", "v06.0.0", "v6.00.0", "v6.0.00", "v6.0.0-", "v6.0.0-beta.01",
        "v6.0.0-01", "v6.0.0-beta..1", "v6.0.0-beta_1", "v6.0.0-beta/1", "v6.0.0-beta.1\n",
        "v6.0.0-beta.1+build", "v6.0.0-" + "a" * 128,
    ]:
        github_output.unlink(missing_ok=True)
        result = subprocess.run(["bash", "-e", "-c", validation], cwd=ROOT, env={**environment, "GITHUB_REF_NAME": tag}, capture_output=True, text=True, check=False)
        assert result.returncode != 0, tag
        assert not github_output.exists()
    image = "ghcr.io/owned/mc-admin"
    for tag, names in [
        ("v6.0.0-beta.1", ["6.0.0-beta.1", "sha-aaaaaaa"]),
        ("v6.0.0", ["6.0.0", "6.0", "6", "latest", "sha-aaaaaaa"]),
    ]:
        expected = [f"{image}:{name}" for name in names]
        combinations = [expected, expected[:-1], [*expected, expected[0]],
                        [value.replace(image, "ghcr.io/other/mc-admin") for value in expected]]
        combinations.extend([*expected, f"{image}:{name}"] for name in ("latest", "6", "6.0", "6.0.0", "sha-bbbbbbb"))
        for destinations in combinations:
            calls.unlink(missing_ok=True)
            command = promotion.replace("--output promotion.json", f"--output {tmp_path / 'promotion.json'}").replace("cat promotion.json", f"cat {tmp_path / 'promotion.json'}")
            result = subprocess.run(["bash", "-e", "-c", command], cwd=ROOT, env={**environment, "GITHUB_REF_NAME": tag, "IMAGE_TAGS": "\n".join(destinations)}, capture_output=True, text=True, check=False)
            if destinations == expected:
                assert result.returncode == 0, result.stderr
                arguments = json.loads(calls.read_text())
                assert arguments[arguments.index("--revision") + 1] == revision
                assert [arguments[index + 1] for index, value in enumerate(arguments) if value == "--destination"] == expected
            else:
                assert result.returncode != 0
                assert "release tag policy" in result.stderr
                assert not calls.exists()
