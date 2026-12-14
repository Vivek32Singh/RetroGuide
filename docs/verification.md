# Verification in the authoring environment

Python 3.13.5, RDKit 2025.09.4, NumPy 2.3.5. The intended user runtime is Python 3.12. `uv` is available but Python 3.12 and PyArrow are absent. A PyArrow installation attempt failed because no distribution was available from the configured environment. No live dataset was downloaded.

Command: `PYTHONPATH=src python -m pytest -q`

```text
......................                                                   [100%]
=========================== short test summary info ============================
SKIPPED [1] tests/test_pipeline.py:5: could not import 'pyarrow': No module named 'pyarrow'
22 passed, 1 skipped in 0.18s
```

The skipped item is the entire PyArrow integration test module (three test functions), not one completed integration test. All source files compile. CLI help works. The test suite exercised source paths, mock HTTP/cache failures, published fingerprint example, chemical identity distinctions, and memory-mapped byte alignment/checksum. No full ingestion, Python 3.12 environment sync, live S3 download, CI run, benchmark or production validation is claimed. Run the complete suite locally before using actual data, and record the first 10k run manifest.
