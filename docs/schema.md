# Artifact contract v1.0

A successful ingestion publishes a new directory only after checking row counts and vector alignment. Existing outputs are not overwritten. Partial staging outputs are removed on failure (ordinary single-writer use; not a crash-proof concurrent transaction system).

| File | Purpose |
|---|---|
| `molecules.parquet` | One row per conservative unique molecular identity |
| `occurrences.parquet` | Every accepted input occurrence, including duplicate provenance |
| `ecfp4.bin` | Row-major packed uint8 ECFP4 matrix: N x 256 |
| `rejects.jsonl` | Source row, category and error for each rejected record |
| `manifest.json` | Source metadata, version, row counts, timing, memory and file SHA-256 |

## Metadata fields

`row_id` is a zero-based dense int64 index into `ecfp4.bin`, valid only within that artifact. `molecule_id` is SHA-256 of structure identity and upstream UUID, not a supplier ID. `structure_id` is SHA-256 of versioned canonical CXSMILES. `upstream_key` is the string form of source UUIDv8. `original_smiles` is the original text, `canonical_cxsmiles` the conservative RDKit canonical serialization, and `inchikey` the optional standard InChIKey (not used alone for deduplication). `collection`, `catalogue_status`, `availability_status`, `source_shard`, `source_row` track first accepted occurrence and collection classification; `availability_status` always starts unknown. `fcfp4` and `maccs` are fixed-size binary fields (256 and 21 bytes). Occurrences preserve original text and source row for each accepted record; `is_duplicate` flags repeated identity. Source positions are zero-based within a shard.

Identity preserves salts, charges, isotopes, stereochemistry and tautomer distinctions; it does not normalize parent fragments or protonation. RDKit parsing can normalize representations (e.g. aromaticity); original text is always retained. Different upstream keys never merge even if canonical representations match. Cross-collection datasets are ingested separately. The hash version, RDKit version and source checksums are recorded; compare identities across software versions cautiously.

## Fingerprint contract

ECFP4 = Morgan radius 2, 2048 binary bits, chirality off, MSB-first packing. FCFP4 uses feature atom invariants with the same size. MACCS uses RDKit's 167 positions including unused bit zero, then one zero padding bit. The representation is not a unique molecular identifier. At 100,000 accepted unique records, raw ECFP4 is 25.6 MB (decimal), excluding metadata and indexes.

`reader.open_fingerprints` returns a read-only NumPy memmap; `reader.iter_metadata` yields Arrow record batches. Retrieval should use `row_id`, not positional assumptions after filtering/reordering metadata. `dataset_version` is a deterministic hash of content inputs and representation settings, not of exact output Parquet bytes; row-group layout can vary with batch size. Each artifact has its own checksum. Counts partition scanned rows into unique, duplicate and reject categories. Ingestion timing excludes download; RSS is sampled at 50ms and may miss short peaks (lifetime OS peak is also reported where available).
