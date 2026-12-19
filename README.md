# xml-fmt

See the [changelog](CHANGELOG.md) for released changes and the [contributing guide](CONTRIBUTING.md) for release-note
fragments and the `skip news` label.

[![PyPI](https://img.shields.io/pypi/v/xml-fmt?style=flat-square)](https://pypi.org/project/xml-fmt)
[![PyPI - Implementation](https://img.shields.io/pypi/implementation/xml-fmt?style=flat-square)](https://pypi.org/project/xml-fmt)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/xml-fmt?style=flat-square)](https://pypi.org/project/xml-fmt)
[![Downloads](https://static.pepy.tech/badge/xml-fmt/month)](https://pepy.tech/project/xml-fmt)
[![PyPI - License](https://img.shields.io/pypi/l/xml-fmt?style=flat-square)](https://opensource.org/licenses/MIT)
[![check](https://github.com/tox-dev/xml-fmt/actions/workflows/check.yaml/badge.svg)](https://github.com/tox-dev/xml-fmt/actions/workflows/check.yaml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/tox-dev/xml-fmt/badge)](https://scorecard.dev/viewer/?uri=github.com/tox-dev/xml-fmt)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/16265/badge)](https://www.bestpractices.dev/projects/16265)

### Document type declarations

`xml-fmt` keeps `SYSTEM` and `PUBLIC` references to external document type definitions (DTDs) without fetching them. It
normalizes whitespace in public identifiers.

A bare `<!DOCTYPE root>` and declarations inside an internal subset are omitted. If your file relies on an internal
subset, use `xml-fmt --stdout file.xml` to inspect the result before replacing the file. Entity declarations still cause
an error.

### Using `xml-fmt` with pre-commit

Add it to your `.pre-commit-config.yaml`:

```yaml
  - repo: https://github.com/tox-dev/xml-fmt
    rev: '' # Use the sha / tag you want to point at
    hooks:
      - id: xml-fmt
```

### Building a wheel without a software bill of materials

Wheels include a [software bill of materials](https://peps.python.org/pep-0770/) (SBOM) by default. To build without
[python-sbom](https://pypi.org/project/python-sbom/), install [build](https://build.pypa.io/) and the packages in
`[build-system].requires`. This includes [python-sbom-backend](https://pypi.org/project/python-sbom-backend/), which
`build` imports even when you skip SBOM generation.

Run this command in the unpacked source distribution.

```console
$ PYTHON_SBOM_DISABLE=1 python3 -m build --wheel --no-isolation
```
