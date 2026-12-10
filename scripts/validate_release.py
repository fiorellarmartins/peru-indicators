"""Verify existing GitHub release distributions without rebuilding or publishing."""

from __future__ import annotations

import argparse
import ast
from email.parser import BytesParser
import hashlib
import json
from pathlib import Path
import re
import tarfile
import tomllib
import zipfile


def release_version(tag: str) -> str:
    match = re.fullmatch(r"v((?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))", tag)
    if not match:
        raise ValueError("Release tag must be a stable vMAJOR.MINOR.PATCH version, such as v0.1.0.")
    return match[1]


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def _metadata(payload: bytes, version: str, label: str) -> None:
    metadata = BytesParser().parsebytes(payload)
    names, versions = metadata.get_all("Name", []), metadata.get_all("Version", [])
    _require(len(names) == 1 and _name(names[0]) == "peru-indicators", f"{label}: package Name must be peru-indicators.")
    _require(versions == [version], f"{label}: package Version must match {version}.")


def _runtime_version(payload: bytes, version: str, label: str) -> None:
    values = []
    for statement in ast.parse(payload).body:
        targets = statement.targets if isinstance(statement, ast.Assign) else (
            [statement.target] if isinstance(statement, ast.AnnAssign) else [])
        if any(isinstance(target, ast.Name) and target.id == "__version__" for target in targets):
            values.append(ast.literal_eval(statement.value))
    _require(values == [version], f"{label}: __version__ must be the literal {version!r}.")


def validate_release_info(path: Path, tag: str) -> None:
    release_version(tag)
    info = json.loads(Path(path).read_text(encoding="utf-8"))
    _require(info.get("tagName") == tag, "GitHub release tag differs from the requested tag.")
    _require(info.get("isDraft") is False and info.get("isPrerelease") is False,
             "Only published, non-prerelease GitHub releases are eligible.")


def validate_release(directory: Path, tag: str) -> tuple[Path, Path]:
    """Validate exact expected filenames, checksum manifest and archive identities."""
    version = release_version(tag)
    directory = Path(directory)
    wheel_name = f"peru_indicators-{version}-py3-none-any.whl"
    sdist_name = f"peru_indicators-{version}.tar.gz"
    expected = {wheel_name, sdist_name}
    for name in (*sorted(expected), "SHA256SUMS.txt"):
        _require((directory / name).is_file(), f"Missing release file: {name}.")
    sums = {}
    for line in (directory / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"([a-fA-F0-9]{64}) [ *](\S+)", line)
        _require(match is not None, "Malformed SHA256SUMS.txt entry.")
        digest, name = match.groups()
        _require(name in expected and name not in sums, "Unexpected or duplicate checksum filename.")
        sums[name] = digest.lower()
    _require(set(sums) == expected, "SHA256SUMS.txt must cover exactly the expected wheel and source distribution.")
    for name, digest in sums.items():
        actual = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        _require(actual == digest, f"SHA-256 mismatch: {name}.")

    wheel, sdist = directory / wheel_name, directory / sdist_name
    with zipfile.ZipFile(wheel) as archive:
        def wheel_read(name: str) -> bytes:
            _require(archive.namelist().count(name) == 1, f"Wheel requires exactly one {name}.")
            return archive.read(name)

        _metadata(wheel_read(f"peru_indicators-{version}.dist-info/METADATA"), version, "Wheel")
        _runtime_version(wheel_read("peru_indicators/__init__.py"), version, "Wheel")
    with tarfile.open(sdist, "r:gz") as archive:
        prefix = f"peru_indicators-{version}/"

        def source_read(name: str) -> bytes:
            full_name = prefix + name
            members = [member for member in archive.getmembers() if member.name == full_name]
            _require(len(members) == 1 and members[0].isfile(), f"Source distribution requires exactly one regular {name}.")
            return archive.extractfile(members[0]).read()

        _metadata(source_read("PKG-INFO"), version, "Source distribution")
        project = tomllib.loads(source_read("pyproject.toml").decode("utf-8"))["project"]
        _require(_name(project.get("name", "")) == "peru-indicators", "Source project name differs from peru-indicators.")
        _require(project.get("version") == version, "Source project version differs from the release tag.")
        _runtime_version(source_read("src/peru_indicators/__init__.py"), version, "Source distribution")
    return wheel, sdist


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--release-info", type=Path)
    parser.add_argument("--version-only", action="store_true")
    arguments = parser.parse_args()
    try:
        version = release_version(arguments.tag)
        if arguments.version_only:
            print(version)
            return
        if arguments.release_info:
            validate_release_info(arguments.release_info, arguments.tag)
        if arguments.directory:
            for path in validate_release(arguments.directory, arguments.tag):
                print(f"Verified {path.name}: {hashlib.sha256(path.read_bytes()).hexdigest()}")
        elif not arguments.release_info:
            raise ValueError("Provide --directory, --release-info, or --version-only.")
    except (OSError, ValueError, KeyError, SyntaxError, tarfile.TarError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Release validation failed: {error}\n")


if __name__ == "__main__":
    main()
