"""Release validation uses synthetic archives, never published package mutations."""

import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import zipfile

import pytest


_spec = importlib.util.spec_from_file_location(
    "validate_release", Path(__file__).parents[1] / "scripts" / "validate_release.py"
)
validator = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(validator)


def distributions(directory, *, metadata_version="0.1.0", runtime_version="0.1.0"):
    wheel = directory / "peru_indicators-0.1.0-py3-none-any.whl"
    sdist = directory / "peru_indicators-0.1.0.tar.gz"
    metadata = f"Metadata-Version: 2.1\nName: peru-indicators\nVersion: {metadata_version}\n"
    runtime = f'__version__ = "{runtime_version}"\n'
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("peru_indicators-0.1.0.dist-info/METADATA", metadata)
        archive.writestr("peru_indicators/__init__.py", runtime)
    with tarfile.open(sdist, "w:gz") as archive:
        for name, content in {
            "PKG-INFO": metadata,
            "pyproject.toml": '[project]\nname = "peru-indicators"\nversion = "0.1.0"\n',
            "src/peru_indicators/__init__.py": runtime,
        }.items():
            payload = content.encode()
            member = tarfile.TarInfo("peru_indicators-0.1.0/" + name)
            member.size = len(payload)
            archive.addfile(member, io.BytesIO(payload))
    (directory / "SHA256SUMS.txt").write_text("".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
        for path in (wheel, sdist)
    ))
    return wheel, sdist


def test_valid_distributions(tmp_path):
    expected = distributions(tmp_path)
    assert validator.validate_release(tmp_path, "v0.1.0") == expected


@pytest.mark.parametrize("tag", ["data-2026.1", "v0.1.0rc1", "v01.1.0", "0.1.0", "v0.1.0;echo bad"])
def test_only_stable_version_tags(tag):
    with pytest.raises(ValueError, match="stable"):
        validator.release_version(tag)


@pytest.mark.parametrize("damage, message", [
    ("corrupt", "SHA-256 mismatch"),
    ("missing", "Missing release file"),
    ("duplicate_checksum", "duplicate checksum"),
    ("wrong_checksum_file", "Unexpected"),
])
def test_damaged_release_is_rejected(tmp_path, damage, message):
    wheel, _ = distributions(tmp_path)
    manifest = tmp_path / "SHA256SUMS.txt"
    if damage == "corrupt":
        wheel.write_bytes(wheel.read_bytes() + b"corruption")
    elif damage == "missing":
        wheel.unlink()
    elif damage == "duplicate_checksum":
        manifest.write_text(manifest.read_text() * 2)
    else:
        manifest.write_text(manifest.read_text().replace(wheel.name, "../other.whl"))
    with pytest.raises(ValueError, match=message):
        validator.validate_release(tmp_path, "v0.1.0")


@pytest.mark.parametrize("override, message", [
    ({"metadata_version": "0.2.0"}, "Version must match"),
    ({"runtime_version": "0.2.0"}, "__version__"),
])
def test_correct_checksums_do_not_hide_wrong_package_version(tmp_path, override, message):
    distributions(tmp_path, **override)
    with pytest.raises(ValueError, match=message):
        validator.validate_release(tmp_path, "v0.1.0")


@pytest.mark.parametrize("changes", [
    {"tagName": "v0.2.0"}, {"isDraft": True}, {"isPrerelease": True},
])
def test_only_requested_published_stable_release(tmp_path, changes):
    info = {"tagName": "v0.1.0", "isDraft": False, "isPrerelease": False}
    path = tmp_path / "release.json"
    path.write_text(json.dumps(info))
    validator.validate_release_info(path, "v0.1.0")
    path.write_text(json.dumps(info | changes))
    with pytest.raises(ValueError):
        validator.validate_release_info(path, "v0.1.0")
