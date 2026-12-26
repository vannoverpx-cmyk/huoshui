# Contributing

Use synthetic inputs only. Describe expected behavior, operating system, Python version and a minimal reproducer. Never paste production paths, account IDs, snapshots or credentials.

The loopback HTTPS tests use OpenSSL to generate temporary certificates. Install the OpenSSL command line tool to run them. The published application does not require the tool.

From a clean checkout in an activated Python 3.12+ virtual environment:

```sh
python -m pip install . build ruff==0.17.8
python -m unittest discover -s tests -v
ruff check .
ruff format --check .
python -m build
python tools/zipapp.py huoshui.pyz
python -I huoshui.pyz demo smoke
```

Reinstall after source edits or use an editable installation. Keep runtime dependencies empty. Test failure paths, including interruption before publication, same-size changes, disappeared sources and actual restores. Do not weaken a safety check to make an example pass.

The repository ignores unrecognized files by default. Review the staged diff and explicitly extend the allowlist for new public file types. Contributions are offered under Apache-2.0.

## Release checklist

Build from a clean tag. Inspect wheel, source distribution and zipapp member lists and file contents for private information. Run tests against the installed wheel outside the checkout, smoke-test the zipapp and verify checksums. Publish the artifacts and SHA256SUMS through GitHub Releases only after CI passes.

## Triage and review

Read [the maintainer guide](MAINTAINERS.md). Use the issue forms for reproducible bugs or proposals. Use Discussions for support. Please disclose significant AI assistance and check generated code before submitting. Keep identifying information out of examples.

The manual PyPI workflow is limited to checksum-pinned v0.2.0 packages. Run with publishing disabled to verify the artifacts. A publication needs an authorized project maintainer and a configured trusted publisher. Do not upload development builds or add credentials to this repository.
