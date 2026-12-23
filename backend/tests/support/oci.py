import importlib
import io
import json
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
candidate = importlib.import_module("scripts.release.candidate")


def make_candidate(directory: Path, layer: bytes | None = None, layer_fault: str | None = None, *, source=None):
    directory.mkdir(exist_ok=True)
    layer_digest = candidate.digest(layer) if layer is not None else None
    descriptor = {"mediaType": "application/vnd.oci.image.layer.v1.tar", "digest": layer_digest, "size": len(layer)} if layer is not None else None
    if descriptor is not None:
        if layer_fault == "digest":
            descriptor["digest"] = "sha256:" + "0" * 64
        elif layer_fault == "size":
            descriptor["size"] += 1
        elif layer_fault == "unsupported":
            descriptor["digest"] = "sha512:" + "0" * 128
    config = json.dumps({"architecture": "amd64", "os": "linux", "rootfs": {"type": "layers", "diff_ids": [layer_digest] if layer is not None else []}, "config": {}}).encode()
    config_digest = candidate.digest(config)
    manifest = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                           "config": {"mediaType": "application/vnd.oci.image.config.v1+json", "digest": config_digest, "size": len(config)}, "layers": [descriptor] if descriptor is not None else []}).encode()
    manifest_digest = candidate.digest(manifest)
    index = json.dumps({"schemaVersion": 2, "manifests": [{"mediaType": "application/vnd.oci.image.manifest.v1+json", "digest": manifest_digest, "size": len(manifest)}]}).encode()
    with tarfile.open(directory / "application.oci.tar", "w") as archive:
        for name, data in {"oci-layout": b'{"imageLayoutVersion":"1.0.0"}', "index.json": index,
                           "blobs/sha256/" + config_digest[7:]: config, "blobs/sha256/" + manifest_digest[7:]: manifest}.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
        if layer is not None and layer_fault != "missing":
            assert descriptor is not None
            entry = tarfile.TarInfo("blobs/sha256/" + descriptor["digest"].removeprefix("sha256:"))
            if layer_fault == "nonregular":
                entry.type = tarfile.DIRTYPE
                archive.addfile(entry)
            else:
                entry.size = len(layer)
                archive.addfile(entry, io.BytesIO(layer))
    return candidate.capture(directory, source or {"revision": "a" * 40, "dirty": False, "fingerprint": "sha256:" + "b" * 64})
