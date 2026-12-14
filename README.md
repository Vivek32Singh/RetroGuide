# RetroGuide — Phase 1

A standalone, bounded-batch molecular ingestion and representation package for pharmaceutical research prototypes. Data provider: [USearchMolecules](https://github.com/unum-science/USearchMolecules). No model training, ANN index, frontend, agent or retrosynthesis is included yet.

## Quick start (macOS/Linux; Windows PowerShell commands are equivalent with paths on one line)

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first. From this directory:

```sh
uv python install 3.12
uv sync --python 3.12
uv run pytest -q
uv run retroguide --help
```

`uv sync` generates `uv.lock` locally; commit it for subsequent reproducible installs with `uv sync --locked`. The archive has dependency bounds, not a resolved lockfile, because dependencies could not be fetched in the authoring environment.

### 1. Optional offline smoke test

After dependencies are installed, generate a tiny synthetic Parquet fixture (not actual USearchMolecules data), then inspect and ingest it:

```sh
uv run python scripts/make_fixture.py
uv run retroguide inspect data/fixture/0000000000-0001000000.parquet
uv run retroguide ingest --collection example --shard data/fixture/0000000000-0001000000.parquet --output artifacts/fixture --sample-size 4 --batch-size 2 --verify-rows-per-shard -1
```

Expected fixture counts: four rows scanned, three unique molecules, one duplicate; no rejects. These are fixture design expectations, not measured production results. Local fixture provenance is declared by the caller and is not verified catalogue membership.

### 2. Real development data

```sh
uv run retroguide download --collection example --shard 0
uv run retroguide inspect data/raw/example/parquet/0000000000-0001000000.parquet
uv run retroguide ingest --collection example --shard data/raw/example/parquet/0000000000-0001000000.parquet --output artifacts/example-10k --sample-size 10000 --batch-size 4096 --verify-rows-per-shard 128
```

The downloader fetches **one full 2D shard**, even when ingesting just 10,000 rows. No AWS account, AWS CLI, GPU or upstream package installation is required. Downloads are capped at 1 GiB per shard by default. Only explicit shard indices are accepted; there is no bulk download command. Confirm disk capacity and applicable data terms first. `--sample-size` counts input rows scanned, not accepted unique molecules; this is a deterministic prefix of selected shards, not a random or stratified sample. Start with a 10k smoke run before increasing to 100k or 1M.

```sh
uv run retroguide ingest --collection example --shard data/raw/example/parquet/0000000000-0001000000.parquet --output artifacts/example-100k --sample-size 100000
uv run retroguide ingest --collection example --shard data/raw/example/parquet/0000000000-0001000000.parquet --output artifacts/example-1m --sample-size 1000000
```

For `pubchem` or `real`, change both the collection and shard path. Use distinct immutable output directories. Shard names follow the documented million-row convention; final irregular shards are accepted locally if explicitly supplied and named as upstream. A nonexistent generated shard URL fails; there is no automatic bucket listing.

### 3. Inspect output

```sh
uv run python scripts/inspect_artifacts.py artifacts/example-10k
```

The manifest records timings, sampled RSS, counts, dependency versions, source hashes, declared/verified-download provenance, and artifact hashes. `--verify-rows-per-shard 128` compares the first 128 accepted fingerprint records in each shard with locally regenerated fingerprints. All rows undergo length/type and padding checks, but unsampled rows have not been regenerated. Use `--verify-rows-per-shard -1` for exhaustive compatibility checks. Mismatches in checked rows abort the run. Real shards may reveal RDKit/version or upstream representation incompatibilities: do not bypass checks to force ingestion.

## Design

`cli.py` routes commands. `ingestion/sources.py` maps dataset names; `download.py` streams public S3 objects; `pipeline.py` validates/reads batches, calls `chemistry/identity.py` and `fingerprints.py`, tracks duplicates with SQLite and writes outputs; `reader.py` exposes bounded metadata batches and read-only memmapped fingerprints. `retrieval/`, `ranking/` and `api/` are intentionally empty namespaces for later phases.

Read [artifact schema](docs/schema.md), [upstream notes](docs/upstream.md) and [verification status](docs/verification.md).

## Limitations and attribution

This is an independent research prototype, not a validated pharmaceutical production system. Canonical CXSMILES plus the upstream key is a conservative identity strategy, not a validated universal chemical registry. Fingerprints may be identical for different stereoisomers. Local source declarations are unverified unless a matching download sidecar is present; the sidecar records a locally calculated SHA-256, not an externally signed checksum. Mixed example rows are not classified as PubChem or REAL. REAL membership is make-on-demand catalogue provenance, not actual inventory, price or lead time. Check upstream and source-specific data terms before redistribution; no raw dataset is included here. Do not expose proprietary structures.

Credit: Ash Vardanian, USearchMolecules, https://github.com/unum-science/USearchMolecules, DOI 10.5281/zenodo.21613663. Upstream code is Apache-2.0; this repository does not bundle it or its data.
