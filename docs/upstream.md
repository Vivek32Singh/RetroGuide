# Upstream reference

- README and dataset schema: https://github.com/unum-science/USearchMolecules
- Package metadata: https://github.com/unum-science/USearchMolecules/blob/main/pyproject.toml
- AWS Open Data registry: https://registry.opendata.aws/usearch-molecules/

Current README documents the Example (mixed), PubChem and REAL collections in `s3://usearch-molecules/data/{collection}/parquet/`, with 2D shards such as `0000000000-0001000000.parquet`. The 2D input uses binary UUIDv8 `key`, UTF-8 `smiles`, ECFP4/FCFP4 (256 bytes each), MACCS (21 bytes), PubChem (111 bytes). RetroGuide consumes the first five fields; PubChem fingerprint generation and 3D are intentionally excluded. The README's example SMILES and fingerprint byte prefixes/full MACCS bytes are used as an independent regression test. No full upstream package installation is needed for ingestion. Actual live schema and fingerprint equivalence must still be checked on downloaded data. Preserve source attribution and consult terms before reuse or redistribution.
