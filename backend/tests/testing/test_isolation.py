import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from app.config import get_settings
from tests.fixtures.test_utils import OWNER_LABEL, OwnedDockerResources

BACKEND = Path(__file__).resolve().parents[2]


def test_application_defaults_are_owned(tmp_path, tmp_path_factory):
    from app.archive.uploads import ARCHIVE_UPLOAD_TMP_DIR

    root = get_settings().server_path.parent
    assert root.parent == tmp_path_factory.getbasetemp()
    assert root.name.startswith("runtime")
    assert root != tmp_path
    assert list(tmp_path.iterdir()) == []
    assert get_settings().archive_path.parent == root
    assert get_settings().logs_dir.parent == root
    assert get_settings().static_path.parent.name.startswith("mc-admin-pytest-")
    assert get_settings().database_url == f"sqlite+aiosqlite:///{root / 'runtime.sqlite3'}"
    assert get_settings().restic is None
    assert ARCHIVE_UPLOAD_TMP_DIR.parent == get_settings().static_path.parent


def test_non_docker_tests_cannot_connect_through_sdk():
    import docker

    with pytest.raises(RuntimeError, match="requires @pytest.mark.docker"):
        docker.APIClient()


def test_non_docker_tests_cannot_spawn_docker():
    with pytest.raises(RuntimeError, match="requires @pytest.mark.docker"):
        subprocess.run(["docker", "rm", "-f", "not-owned"], check=False)


@pytest.mark.parametrize("operation", ["connect", "connect_ex", "sendto", "resolve"])
def test_external_network_requires_explicit_capability(operation):
    with pytest.raises(RuntimeError, match="External network requires"):
        if operation == "resolve":
            socket.getaddrinfo("api.example.invalid", 443)
        else:
            kind = socket.SOCK_DGRAM if operation == "sendto" else socket.SOCK_STREAM
            with socket.socket(socket.AF_INET, kind) as connection:
                address = ("192.0.2.1", 443)
                if operation == "sendto":
                    connection.sendto(b"must not leave the runner", address)
                else:
                    getattr(connection, operation)(address)


def test_local_network_uses_real_connections():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        with socket.create_connection(listener.getsockname(), timeout=2) as sender:
            receiver, _ = listener.accept()
            with receiver:
                receiver.settimeout(2)
                sender.sendall(b"owned local service")
                assert receiver.recv(64) == b"owned local service"


def test_owned_process_gate_cannot_bypass_docker_capability_guard():
    gate = BACKEND / "app/operations/process_gate.py"
    with pytest.raises(RuntimeError, match="requires @pytest.mark.docker"):
        subprocess.run([sys.executable, str(gate), "99", "docker", "version"], check=False)


async def test_operation_runner_cannot_bypass_docker_capability_guard():
    from app.operations.processes import spawn_process

    with pytest.raises(RuntimeError, match="requires @pytest.mark.docker"):
        await spawn_process("docker", "version")


@pytest.mark.parametrize("kind", ["container", "network"])
async def test_cleanup_rejects_another_owner(monkeypatch, tmp_path, kind):
    resources = OwnedDockerResources(tmp_path)
    calls = []

    async def command(*args):
        calls.append(args)
        labels = {OWNER_LABEL: "another-test"}
        return json.dumps([{"Id": "foreign-id", "Config": {"Labels": labels}, "Labels": labels}])

    monkeypatch.setattr("tests.fixtures.test_utils.exec_command", command)
    with pytest.raises(RuntimeError, match="Refusing to remove"):
        await resources.remove(kind, "reused-name")
    assert calls == [("docker", kind, "inspect", "reused-name")]


async def test_cleanup_uses_verified_ids_and_attempts_every_resource(monkeypatch, tmp_path):
    resources = OwnedDockerResources(tmp_path)
    resources.compose(resources.name("first"), 25565, 25575)
    resources.compose(resources.name("second"), 25566, 25576)
    calls = []

    async def command(*args):
        calls.append(args)
        if args[1:3] == ("network", "ls"):
            return "owned-network\n"
        if args[2] == "inspect":
            labels = {OWNER_LABEL: resources.owner}
            return json.dumps([{"Id": args[-1] + "-id", "Config": {"Labels": labels}, "Labels": labels}])
        if args[-1] == resources.containers[-1] + "-id":
            raise RuntimeError("synthetic removal failure")
        return ""

    monkeypatch.setattr("tests.fixtures.test_utils.exec_command", command)
    with pytest.raises(ExceptionGroup, match="cleanup failed"):
        await resources.cleanup()
    assert ("docker", "rm", "-f", resources.containers[0] + "-id") in calls
    assert ("docker", "network", "rm", "owned-network-id") in calls
