# RetroGuide

A Python CLI for molecular ingestion and exact similarity search over [USearchMolecules](https://github.com/unum-science/USearchMolecules) data.

## Quick start (macOS/Linux; Windows PowerShell commands are equivalent with paths on one line)

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first. From this directory:

```sh
uv python install 3.12
uv sync --python 3.12
uv run pytest -q
uv run retroguide --help
```

## RetroX dashboard

With the first example shard in `data/raw/example/parquet/`, start the local web app from the project root. If needed, download the shard once with `uv run retroguide download --collection example --shard 0`.

```sh
uv run retroguide dashboard
```

Open [RetroX](http://127.0.0.1:8000) in your browser. The page starts with aspirin. Enter a SMILES string or choose an example, then select any match to see its structure, copy its SMILES or search again. **Export CSV** downloads the displayed results. The dashboard reads the raw shard directly and uses the same ranking as the CLI.

Use `--port 8001` to change the port or `--shard path/to/file.parquet` to choose a different raw shard. Press Ctrl+C to stop the server.

To run the dashboard in Docker, rebuild the image with the dashboard included and mount your data read-only.

```sh
docker build -f DockerFile -t retroguide:dashboard .
docker run --rm -p 127.0.0.1:8000:8000 -v "$(pwd)/data:/app/data:ro" retroguide:dashboard dashboard --host 0.0.0.0
```

## Search by SMILES

From the project root, run the following command to find the ten closest matches to aspirin in the first example shard. If the file is missing, download it once with `uv run retroguide download --collection example --shard 0`. Search reads the raw file directly, so ingestion is optional.

```sh
uv run retroguide search 'CC(=O)Oc1ccccc1C(=O)O'
```

Run `uv run retroguide search` for an interactive SMILES prompt. Pass `--top-k 5` for five results or `--shard path/to/file.parquet` to search a different raw shard.

The table shows rank, molecular formula and Tanimoto similarity as a percentage. Search compares the query's ECFP4 fingerprint against every record in batches, using source order to break ties. Each row represents the full record, including any disconnected components. Different structures can share a formula or fingerprint.

## Ingestion

### 1. Download and ingest real molecular data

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

### 2. Review the ingestion report

Open `manifest.json` in the output directory (for example, `artifacts/example-10k/manifest.json`) to review the results.

The manifest records timings, sampled RSS, counts, dependency versions, source hashes, declared/verified-download provenance, and artifact hashes. `--verify-rows-per-shard 128` compares the first 128 accepted fingerprint records in each shard with locally regenerated fingerprints. All rows undergo length/type and padding checks, but unsampled rows have not been regenerated. Use `--verify-rows-per-shard -1` for exhaustive compatibility checks. Mismatches in checked rows abort the run. Real shards may reveal RDKit/version or upstream representation incompatibilities: do not bypass checks to force ingestion.

## Design

`cli.py` routes commands. `ingestion/sources.py` maps dataset names and `download.py` streams public S3 objects. `pipeline.py` validates batches, calls `chemistry/identity.py` and `fingerprints.py`, tracks duplicates with SQLite and writes outputs. `reader.py` exposes metadata batches and read-only memory-mapped fingerprints. `retrieval/search.py` ranks records in a raw Parquet shard.

Read [artifact schema](docs/schema.md), [upstream notes](docs/upstream.md) and [verification status](docs/verification.md).

## Limitations and attribution

This is an independent research prototype, not a validated pharmaceutical production system. Canonical CXSMILES plus the upstream key is a conservative identity strategy, not a validated universal chemical registry. Fingerprints may be identical for different stereoisomers. Local source declarations are unverified unless a matching download sidecar is present; the sidecar records a locally calculated SHA-256, not an externally signed checksum. Mixed example rows are not classified as PubChem or REAL. REAL membership is make-on-demand catalogue provenance, not actual inventory, price or lead time. Check upstream and source-specific data terms before redistribution; no raw dataset is included here. Do not expose proprietary structures.

Credit: Ash Vardanian, USearchMolecules, https://github.com/unum-science/USearchMolecules, DOI 10.5281/zenodo.21613663. Upstream code is Apache-2.0; this repository does not bundle it or its data.
