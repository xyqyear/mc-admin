import zlib

import pytest

from app.runtime_resources import current_runtime
from app.snapshots.restoration_models import RestorationType
from app.snapshots.scopes import WorldScope
from app.snapshots.selection_models import RestorationSelection
from tests.support.regions import chunk_value, region_bytes

from .support import complete, scope

pytestmark = [
    pytest.mark.binary("restic"),
    pytest.mark.binary("fd"),
    pytest.mark.binary("mcmap"),
]


@pytest.mark.parametrize("kind", ["dimension", "regions", "chunks"])
@pytest.mark.parametrize(
    ("ignored_name", "selected_name"),
    [("world", "world_alias"), ("world_alias", "world")],
)
async def test_world_restore_uses_its_selected_name_and_retains_rollback(
    world_case, kind, ignored_name, selected_name,
):
    case = world_case
    alias = case.data / "world_alias"
    alias.symlink_to(case.region.parent, target_is_directory=True)
    files = [case.region / "r.0.0.mca"]
    for sub in ("entities", "poi"):
        directory = case.region.parent / sub
        directory.mkdir()
        path = directory / "r.0.0.mca"
        path.write_bytes(region_bytes([f"source {sub} zero", f"source {sub} one"]))
        files.append(path)
    source_values = [(chunk_value(path, 0), chunk_value(path, 1)) for path in files]
    case.config.snapshots.ignored_paths = [ignored_name]
    selected = scope(kind, selected_name)
    target = await case.commands.check_world_target(selected)
    assert target.allowed
    source = await complete(
        case, await case.commands.create(scope("dimension", selected_name), 1)
    )
    for path in files:
        path.write_bytes(region_bytes(["live zero", "live one"]))

    accepted = await case.commands.restore(selected, source["snapshot"]["id"], 1)
    await complete(case, accepted)

    for path, (source_zero, source_one) in zip(files, source_values, strict=True):
        assert chunk_value(path, 0) == source_zero
        assert chunk_value(path, 1) == ("live one" if kind == "chunks" else source_one)
    assert alias.is_symlink()
    await complete(case, await case.commands.rollback(accepted["restoration_id"], 1))
    for path in files:
        assert chunk_value(path, 0) == "live zero"
        assert chunk_value(path, 1) == "live one"
    assert alias.is_symlink()


@pytest.mark.parametrize("ignored_name", ["world", "world_alias"])
async def test_alias_chunk_restore_processes_selected_entries_regardless_of_rules(
    world_case, ignored_name,
):
    case = world_case
    alias = case.data / "world_alias"
    alias.symlink_to(case.region.parent, target_is_directory=True)
    selected = WorldScope(
        server_id="survival",
        selection=RestorationSelection(
            type=RestorationType.CHUNKS,
            region_dir_relpath="world_alias/region",
            chunks=[(0, 0), (1, 0)],
        ),
    )
    source = await complete(
        case, await case.commands.create(scope("dimension", "world_alias"), 1)
    )
    mca = case.region / "r.0.0.mca"
    mca.write_bytes(region_bytes(["live zero", "live one"]))
    case.config.snapshots.ignored_paths = [f"{ignored_name}/region/c.0.0.mcc"]

    accepted = await case.commands.restore(selected, source["snapshot"]["id"], 1)
    await complete(case, accepted)

    assert chunk_value(mca, 0) == "source zero"
    assert chunk_value(mca, 1) == "source one"
    await complete(case, await case.commands.rollback(accepted["restoration_id"], 1))
    assert chunk_value(mca, 0) == "live zero"
    assert chunk_value(mca, 1) == "live one"
    assert alias.is_symlink()


@pytest.mark.parametrize("kind", ["regions", "chunks"])
@pytest.mark.parametrize("ignored_name", ["world", "world_alias"])
async def test_alias_map_preview_processes_selected_mcc_and_preserves_live_data(
    world_case, kind, ignored_name,
):
    case = world_case
    (case.data / "world_alias").symlink_to(
        case.region.parent, target_is_directory=True
    )
    header = bytearray(8192)
    for chunk in range(3):
        header[chunk * 4 : chunk * 4 + 4] = ((chunk + 2) << 8 | 1).to_bytes(4)
    mca = case.region / "r.0.0.mca"
    mca.write_bytes(bytes(header) + b"\x00\x00\x00\x01\x82".ljust(4096, b"\0") * 3)
    for chunk in range(3):
        (case.region / f"c.{chunk}.0.mcc").write_bytes(
            zlib.compress(f"source {chunk}".encode())
        )
    selected = WorldScope(
        server_id="survival",
        selection=RestorationSelection(
            type=RestorationType(kind),
            region_dir_relpath="world_alias/region",
            regions=[(0, 0)] if kind == "regions" else [],
            chunks=[(0, 0), (1, 0)] if kind == "chunks" else [],
        ),
    )
    source = await complete(
        case, await case.commands.create(scope("dimension", "world_alias"), 1)
    )
    for chunk in range(3):
        (case.region / f"c.{chunk}.0.mcc").write_bytes(
            zlib.compress(f"live {chunk}".encode())
        )
    live_mca = mca.read_bytes()
    case.config.snapshots.ignored_paths = [
        ".mcmap", f"{ignored_name}/region/c.0.0.mcc"
    ]
    cache = case.data / ".mcmap"
    cache.mkdir()
    (cache / "palette.json").write_text("{}")
    previews = current_runtime().snapshot_previews
    assert previews is not None

    result = await complete(
        case, await previews.submit(selected, source["snapshot"]["id"], 1)
    )

    directory = previews.manager.get_session_dir(result["preview_id"])
    assert directory is not None
    staged = case.snapshots.stage_destination(
        directory / ("preview" if kind == "chunks" else "source"), case.region
    )
    assert zlib.decompress((staged / "c.0.0.mcc").read_bytes()) == b"source 0"
    assert zlib.decompress((staged / "c.1.0.mcc").read_bytes()) == b"source 1"
    assert zlib.decompress((staged / "c.2.0.mcc").read_bytes()) == (
        b"live 2" if kind == "chunks" else b"source 2"
    )
    assert mca.read_bytes() == live_mca
    for chunk in range(3):
        assert zlib.decompress((case.region / f"c.{chunk}.0.mcc").read_bytes()) == (
            f"live {chunk}".encode()
        )
    await complete(case, await previews.end(result["preview_id"], 1))
    assert not directory.exists()
