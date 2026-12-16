# Contributing

Install [uv](https://docs.astral.sh/uv/) and run the tooling-only checks from
the canonical checkout.

```bash
uv sync --locked --only-group dev --no-install-project
uv run --no-sync invoke check typecheck test docs
```

Base ordinary changes and package-integration branches on `main`. Keep
initiatives in their own branches and coordinate the work in COMPAS Hub.
Use the owning package's documented environment for native development.
Once a package publishes its compatible release, open a Framework pull
request with the version and a focused integration check.
