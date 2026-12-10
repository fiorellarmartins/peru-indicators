# Publish an existing library release to PyPI

The publishing workflow transfers the **existing GitHub release distributions**
to PyPI. It does not rebuild them. In particular, the wheel and source archive
already published for `v0.1.0` retain their original bytes and SHA-256 hashes.
Dataset releases (`data/...`) are never package-publishing triggers.

## One-time Trusted Publisher configuration

Configure a PyPI Trusted Publisher, or a pending publisher when creating the
project, with these exact values:

| Field | Value |
|---|---|
| PyPI project | `peru-indicators` |
| GitHub owner | `fiorellarmartins` |
| Repository | `peru-indicators` |
| Workflow filename | `publish.yml` |
| GitHub environment | `pypi` |

Create the `pypi` environment in the GitHub repository and configure its allowed
branches/tags and reviewers for the intended release process. Manual publishing
of `v0.1.0` runs the workflow from `main`; future release-triggered runs use the
release tag. The environment rules must permit the intended ref.

No PyPI username, password, API token or repository secret is needed. Only the
publish job receives `id-token: write`, which the official PyPA action exchanges
through the configured Trusted Publisher. The validation job has only repository
contents read permission and cannot request a publishing identity.

## Validate without publishing

In GitHub Actions, run **Publish library to PyPI** from `main` with tag `v0.1.0`
and leave **publish** unchecked. This does not need a PyPI account or configured
publisher. It verifies:

- A published stable tag in the exact `vMAJOR.MINOR.PATCH` format.
- The expected wheel, source archive and `SHA256SUMS.txt` from that release.
- Both archive checksums, package names and version metadata, source project
  version, and `__version__` in both archives.
- Strict Twine metadata checks and the installed wheel's runtime version.

Only the two validated distributions enter the workflow artifact used by the
separate publishing job. The validation script can also run offline:

```bash
python scripts/validate_release.py --tag v0.1.0 --directory /path/to/release-files
```

The directory must contain the two original distributions and checksum file.
The script reads archives without extracting or executing their contents.

## Publish after configuration

Run the same workflow with **publish** checked after the Trusted Publisher and
GitHub environment are configured. Validation runs again before publication.
Future published stable GitHub releases trigger the same validation and
publishing flow automatically; drafts, prereleases and data releases do not.

The workflow does not skip existing PyPI files or replace a failed upload with a
rebuilt archive. Investigate an existing-version or partial-upload error before
retrying. Changes to code or metadata belong in a new library version, not a
replacement `0.1.0` archive.

Official references: [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/using-a-publisher/),
[GitHub OIDC configuration](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-pypi),
and the [PyPA publishing action](https://github.com/pypa/gh-action-pypi-publish).
