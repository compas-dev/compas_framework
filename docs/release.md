# Release Process

The package list and exact released versions are tracked in `pyproject.toml`.
Merge dependency changes, their integration checks, and the changelog entry
before preparing a Framework release.

1. In GitHub Actions, select **prepare-release**, run it on `main`, and choose
   the version increment.
2. Review the generated `release/vX.Y.Z` pull request and its checks. Approve
   the workflow runs if GitHub requests approval, then merge the release PR.
3. The **release** workflow detects the version change. It builds the sdist and
   wheel once and verifies the wheel with its published dependencies on the
   full [test matrix](testing.md).
4. After verification passes, the workflow publishes those files to PyPI,
   attaches them to the GitHub release, and deploys the versioned documentation.

The configured PyPI Trusted Publisher uses owner `compas-dev`, repository
`compas_framework`, workflow `release.yml`, and environment `pypi`.
