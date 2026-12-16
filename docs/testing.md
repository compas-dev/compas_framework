# Testing Strategy

The `build` workflow runs on pull requests to `main` and is called by the
release workflow. It builds and checks one source distribution and one
Framework wheel built from that source distribution. It also builds the
documentation with strict MkDocs settings.

For CPython 3.12–3.14 on Linux x86-64, macOS Apple Silicon, and Windows x86-64,
the workflow runs the tooling-only checks, then installs that same Framework
wheel into a fresh environment with published PyPI wheels. It checks dependency
consistency and records the resolved versions. The installed-wheel test uses
COMPAS to construct and tessellate an OCCT solid, slice the tessellation with
CGAL, and calculate its vertex masses with libigl.

Run **build** from the Actions tab to repeat the full check on demand. See
[Contributing](contributing.md) for local checks.

Initiative branches run the tests needed for the contracts they change. An
admission PR adds the package's published version and the relevant integration
check to the release set.

## Initiative qualification

The candidate-artifact, BRep interchange, and Scene workflows on this branch
continue to exercise their targeted contracts. Their inputs and results are
recorded in the
[initiative candidate guide](https://github.com/compas-dev/compas_framework/blob/c3-upgrade/.github/candidates/README.md).
