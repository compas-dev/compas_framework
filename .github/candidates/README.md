# Native candidate manifest

`native-linux-py312.json` is the sole authority for the coordinated COMPAS,
OCC, CGAL, and libigl candidate set on Ubuntu 24.04, x86-64, and Python 3.12.
[`schema-v1.json`](schema-v1.json) documents its machine-readable structure;
the verifier additionally enforces normalized identities, graph constraints,
wheel metadata, and the exact live package/repository set.

The live manifest records successful, reviewed producer artifacts for all four
packages. Its schema, semantic contract, selected wheel hashes, and wheel
metadata have been validated locally. The exact wheels also pass offline-bundle
revalidation, no-index/no-dependency Linux-target staging, installed
distribution and plugin discovery checks, the strict external typing consumer,
and the OCC wrapper contract. Protected hosted run `42299118381` at
`d0c9d4ef939ebbd4da4e14446e2e11f83a8a97b0` executes the
selected Linux x86-64 CGAL/libigl extensions and OCC wrapper outside all
checkouts: all four required tests pass with no skips, and the external typing
consumer reports zero errors and warnings.
Run IDs, artifact IDs, filenames, and hashes must never be fabricated or
represented by placeholders. Unit and negative security tests continue to use
generated temporary fixtures rather than modifying the live evidence.

The protected non-main framework integration ref and read-only GitHub App
environment admit the manifest through a credentialed retrieval job. Candidate
execution happens in a separate job with no secrets or repository permission.
The successful hosted result is integration evidence only: it does not merge
an initiative branch, publish a package, create a release, or deploy
documentation. Main remains untouched.

To create or update the manifest:

1. obtain a successful protected workflow run from each owning repository;
2. record the exact commit, workflow path, run attempt, pull request and base;
3. download the selected one-wheel artifact and compute the archive and wheel
   SHA-256 digests;
4. run `python .github/scripts/candidate_artifacts.py validate-manifest
   .github/candidates/native-linux-py312.json --live`;
5. request review of the manifest and producer runs; and
6. after the `candidate-artifact-retrieval` environment is configured, push
   the reviewed manifest to the protected candidate-integration branch; its
   branch-scoped trigger runs the trusted workflow. Manual dispatch becomes
   available only when GitHub can resolve the workflow from the default branch.

The manifest must contain only candidate packages. Third-party runtime pins
live in `runtime-linux-py312.txt` and
`environment-native-linux-py312.yml`; the Python set is complete enough to be
installed with `--no-deps` and therefore performs no implicit resolution.
The Conda file fixes the Python patch and OCC/OCCT API versions; Conda build
identifiers and their transitive system libraries remain solver-selected and
are recorded by the hosted job rather than claimed as bit-reproducible inputs.

## Trusted retrieval

Organization owners configure a GitHub App with read-only Actions access to
only `compas`, `compas_occ`, `compas_cgal`, and `compas_libigl`. Store its App
ID and private key as `CANDIDATE_ARTIFACT_APP_ID` and
`CANDIDATE_ARTIFACT_PRIVATE_KEY` in the protected
`candidate-artifact-retrieval` environment. Ordinary pull requests never use
that environment or those secrets. The trusted workflow also refuses to run
outside `compas-dev/compas_framework` or from an unprotected ref.

The retrieval job checks the owning non-fork pull request, workflow run,
artifact ID, GitHub archive digest, safe one-wheel archive layout, wheel hash,
metadata, target tags, and declared candidate dependencies. It emits a
one-day, credential-free bundle. A separate job with no repository permission,
checkout, or secret revalidates the bundle, installs every selected wheel in
dependency order with `--no-index --no-deps`, and runs installed plugin,
runtime, and typing contracts.

The workflow fails closed for missing or expired artifacts, unsuccessful or
fork-origin runs, changed digests, extra archive members, incompatible tags,
dependency drift, any skipped/failed/errored native test, an empty test suite,
or a missing required test ID.

The read-only Actions API does not expose repository branch-protection rules.
Manifest review must therefore confirm that every recorded PR base is
protected and that `.github/workflows/build.yml` is the approved producer
workflow. The live verifier rejects other workflow paths and events, but this
repository-settings check remains an explicit human trust boundary.

## BRep JSON qualification

Use `brep-linux-py312.json` for the protected BRep qualification. It
contains exactly the reviewed Core and `compas_occ` wheels used by the
Rhino matrix. The BRep path uses the same repository, workflow, PR,
archive, wheel hash, and metadata checks as the four-package native
integration path.

Validate the BRep manifest with the repository verifier.

```sh
python .github/scripts/candidate_artifacts.py validate-manifest \
  .github/candidates/brep-linux-py312.json --brep
```

Set `brep_json: true` when calling or dispatching the native candidate
workflow with this manifest. The Linux job runs four required checks
outside the checkouts with the installed candidate wheels.

- Standalone Core BRep JSON uses the shared schema and preserves the native solid, units, name, and GUID.
- Nested COMPAS JSON preserves BReps and other COMPAS objects.
- A BRep with unknown units raises an error through the standard writer.
- A native analytic sphere round-trips through the shared schema, including its pole trims.

The Rhino workflow first requires those Linux checks. A reviewed manifest
at `.github/candidates/brep-linux-py312.json` triggers the workflow when
pushed to the protected BRep initiative branch. GitHub also permits a
manual run once the workflow is present on the default branch.
[GitHub workflow triggers](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch)

The workflow downloads the verified candidates and runs on a dedicated
self-hosted macOS runner in the `compas-rhino8` group with label `rhino8`.
Restrict that runner group to this reviewed framework workflow on protected
refs. The runner account needs an open Rhino 8 session with
RhinoCode enabled and Python 3.9 available in the host. Set
`RHINO8_OCC_PYTHON` to the absolute path of the runner's Python 3.12
environment with `pythonocc-core`, `packaging`, and `jsonschema` available.
Set `RHINO8_BREP_CODEC_ZIP` to the runner-local path of the Rhino package's
verified bundle and `RHINO8_BREP_CODEC_SHA256` to its reviewed SHA-256.
The harness checks the archive hash and the hashes of
the codec modules that were loaded in Rhino. This job runs on a protected
framework ref and receives the candidate artifacts without repository
permissions.
[Rhino workflow](../workflows/rhino-brep-integration.yml) · [Runner group access](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/manage-access)

All thirteen fixtures travel OCC → Rhino 8 → OCC and Rhino 8 → OCC →
Rhino 8. They cover the original nine fixtures and native spherical,
capped cylindrical, capped conical, and toroidal solids. The returning
host reads the intermediate kernel's re-export. The verifier checks each
handoff, native validity, geometry, topology, and cavity membership. For
analytic solids it checks native surface types, shared seam edges, singular
trims, area, volume, and point containment. It also checks both orders of
the native Rhino compound tuple.

The box and periodic NURBS seam fixtures verify element UUIDs and attributes
with metadata-capable Core and OCC wheels and the Rhino codec. Checks locate
the two equal-area box faces by their X coordinates and identify the
vertices, edge, and shared seam by geometry. Each direction has distinct UUIDs.
The checks compare complete attribute dictionaries, including nested JSON
with a literal `dtype` key. Hosted metadata qualification requires a
reviewed manifest and bundle with this schema.

For a local run from the framework checkout, use the OCC environment and
provide the exact wheels and Rhino ZIP.

```sh
work=$(mktemp -d)
python .github/scripts/run_rhino_brep_candidate.py \
  --wheels /absolute/path/to/compas.whl /absolute/path/to/compas_occ.whl \
  --bundle /absolute/path/to/compas-rhino8-brep-codec-1.2.0.zip \
  --bundle-sha256 '<reviewed bundle SHA-256>' \
  --output "$work/results"
```

The runner installs both wheels without dependency resolution into the
temporary output and checks their import locations. It records the
artifact hashes and the reports for both closed loops there.

## Promotion

Before a dependent package is promoted, run `verify-public-candidates.yml`
with `before` set to that distribution. The verifier requires every transitive
upstream version, filename, and SHA-256 from the manifest to exist as a
non-yanked PyPI file. With no `before` value it checks all four packages before
the framework can be published. Promotion reuses the selected wheels; it does
not rebuild them.

The existing protected native gate passed for the admitted manifest above.
Hosted BRep qualification requires its own reviewed manifest and Rhino runner.
The repository has no publication job, so framework publishing remains structurally
disabled and still requires separate explicit approval and implementation.

