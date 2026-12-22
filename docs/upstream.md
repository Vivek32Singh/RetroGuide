# Standalone data ingestion

The target dashboard and `retroguide target` work offline from a SMILES string. They have no shard or inventory prerequisite.

The optional downloader reads the PubChem collection from [USearchMolecules](https://github.com/unum-science/USearchMolecules) by Ash Vardanian ([DOI 10.5281/zenodo.21613663](https://doi.org/10.5281/zenodo.21613663)) on [AWS Open Data](https://registry.opendata.aws/usearch-molecules/). The first 2D file is `s3://usearch-molecules/data/pubchem/parquet/0000000000-0001000000.parquet`. Use the Parquet footer to determine its actual row count.

Ingestion reads `smiles`, a 16-byte UUID key, packed 256-byte ECFP4 and FCFP4 fingerprints and 21-byte MACCS. The `pubchem` fingerprint column alone cannot establish the origin of a record.

The downloader saves an adjacent `.parquet.source.json` with source and checksum information. Keep it beside the file. Older mixed-source downloads are excluded from the supported collection list. Do not relabel them as PubChem. When supplying a local file without metadata, verify its provenance independently.

The chemical structure data terms are separate from the upstream code license. Preserve attribution and review the applicable terms before redistribution.

## Validate a reference shard

Run these commands from the project root if you need the [versioned artifacts](schema.md). The first command downloads a full shard and reuses a verified local copy when present.

```sh
SHARD=data/raw/pubchem/parquet/0000000000-0001000000.parquet
OUT="artifacts/pubchem-10k-$(date +%Y%m%d-%H%M%S)"
uv run retroguide download --collection pubchem --shard 0
uv run retroguide inspect "$SHARD"
uv run retroguide ingest --collection pubchem --shard "$SHARD" --output "$OUT" --sample-size 10000 --batch-size 4096 --verify-rows-per-shard 128
uv run python -m json.tool "$OUT/manifest.json"
```

This scans the first 10,000 records and regenerates fingerprints for the first 128 valid rows. Set `--verify-rows-per-shard -1` for exhaustive regeneration. Use a new output directory each time.
