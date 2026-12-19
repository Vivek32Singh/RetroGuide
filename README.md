# RetroX

**Find structurally similar molecules from a SMILES string.** Search a local [USearchMolecules](https://github.com/unum-science/USearchMolecules) Parquet file, compare 2D structures, and export the closest matches. The web dashboard, terminal command and HTTP API all use the same exact search.

[Quick start](#quick-start) · [Dashboard](#dashboard-walkthrough) · [Terminal](#terminal-search) · [Datasets](#choose-a-dataset) · [API](#http-api) · [Ingestion](#optional-ingestion) · [Docker](#docker) · [Roadmap](#research-roadmap)

![RetroX dashboard showing aspirin, its 2D structure, molecular formula and weight, and ranked matches from one million records](docs/images/aspirin-search.png)

*An aspirin search against one million records from the mixed Example collection. The highest-scoring record includes aspirin and two additional components. [See how to interpret the score](#how-to-read-a-score).*

## Quick start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and open a terminal in the repository root. The application is called **RetroX** and its command is `retroguide`. The examples use macOS or Linux shell syntax.

```sh
uv python install 3.12
uv sync --locked --python 3.12
uv run retroguide download --collection example --shard 0
uv run retroguide dashboard
```

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)**. The page runs an aspirin search automatically. Press **Ctrl+C** in the server terminal to stop it. Next time, run just `uv run retroguide dashboard`.

The first download saves one Parquet file (a **shard**) and its source metadata under `data/raw/example/parquet/`. The shard used here is about 177 MiB. The downloader checks the local copy before downloading again. Once dependencies and data are present, searches run locally.

> If port 8000 is busy, first check whether the dashboard is already open. To run another instance, use `uv run retroguide dashboard --port 8001` and open [port 8001](http://127.0.0.1:8001).

## Two ways to use the data

```mermaid
flowchart LR
    A["USearchMolecules"] -->|download| B[("Local Parquet shard")]
    B -->|search| C["Rank by similarity"]
    C --> D["Terminal table"]
    C --> E["Dashboard and API"]
    E --> F["CSV export"]
    B -->|ingest| G["Validate and deduplicate"]
    G --> H[("Versioned artifacts")]
```

**Search** reads every row in one raw shard. **Ingestion** creates a separate, validated dataset for later analysis. You can search all one million records even if you have only ingested the first 10,000. The current search engine reads the Parquet shard directly.

## Dashboard walkthrough

1. **Choose a query.** Paste a SMILES string or select Aspirin, Caffeine, Ibuprofen or Paracetamol.
2. **Choose the result count.** Select Top 5, 10, 20 or 50 and click **Search**. The record count in the header shows the size of the selected shard.
3. **Inspect a match.** Click a row to enlarge its structure and check its complete SMILES, formula and molecular weight. Use the moon icon for dark mode.
4. **Explore a nearby structure.** Click **Search this molecule** to use that record as the next query.
5. **Save the ranking.** **Export CSV** downloads `retrox-matches.csv` with rank, molecular formula, similarity score and SMILES.

<table>
  <tr>
    <th>Inspecting the top aspirin match in dark mode</th>
    <th>Mobile search</th>
  </tr>
  <tr>
    <td><img src="docs/images/match-detail.png" width="660" alt="Dark mode detail showing the 92.31 percent match, its components, and the Search this molecule button"></td>
    <td><img src="docs/images/caffeine-mobile.png" width="156" alt="Mobile view of caffeine and its top five matches"></td>
  </tr>
</table>

## Terminal search

Quote SMILES strings so the shell preserves parentheses and other special characters.

```sh
# Show the five closest records to aspirin
uv run retroguide search 'CC(=O)Oc1ccccc1C(=O)O' --top-k 5
```

| Rank | Molecular formula | Similarity score |
| ---: | --- | ---: |
| 1 | C₉H₁₀AlO₅ | **92.31%** |
| 2 | C₁₁H₁₂O₅ | **82.76%** |
| 3 | C₁₀H₉NO₃ | **62.50%** |
| 4 | C₁₁H₁₂O₅ | **62.50%** |
| 5 | C₁₇H₁₉NO₅ | **60.00%** |

These results come from Example shard 0. Ranks 2 and 4 illustrate why it helps to inspect the structures. They share a molecular formula but have different fingerprints.

```sh
# Enter a SMILES string at the prompt and get ten matches
uv run retroguide search

# Run the other dashboard examples from the terminal
uv run retroguide search 'Cn1c(=O)c2c(ncn2C)n(C)c1=O' --top-k 5
uv run retroguide search 'CC(C)Cc1ccc(C(C)C(=O)O)cc1' --top-k 10
uv run retroguide search 'CC(=O)Nc1ccc(O)cc1' --top-k 20

# Print the query fingerprint as 512 hexadecimal characters
uv run retroguide fingerprint 'CC(=O)Oc1ccccc1C(=O)O'
```

### How to read a score

```mermaid
flowchart TD
    A["SMILES query"] --> B["RDKit parses the structure"]
    B --> C["2,048-bit ECFP4 fingerprint"]
    D[("Parquet shard")] --> E["Read SMILES and ECFP4 in batches of 4,096"]
    C --> F["Compare the query with each record"]
    E --> F
    F --> G["Keep the highest Tanimoto scores"]
    G --> H["Calculate formulas for the selected matches"]
```

**Tanimoto similarity** is the number of fingerprint bits active in both structures divided by the number active in either. In the first aspirin match, 24 bits overlap out of 26 active bits in total. That gives **24 ÷ 26 = 92.31%**. Ties follow the original file order.

The first hit has SMILES `CC(=O)OC1=CC=CC=C1C(=O)O.O.[Al]`. The dots separate disconnected components. RetroX compares the whole record, which explains the extra atoms in the formula.

The fingerprint uses Morgan radius 2 with chirality disabled. Different stereoisomers can score 100%. A high score alone cannot establish molecular identity, biological activity or synthesis feasibility.

## Choose a dataset

| Collection | Intended use | How to select it |
| --- | --- | --- |
| `example` | Explore a mixed collection and reproduce the screenshots | Shard 0 is the default |
| `real` | Search a USearchMolecules shard of Enamine REAL make-on-demand compounds | Pass the downloaded REAL shard path |
| `pubchem` | Explore structures from PubChem | Pass the downloaded PubChem shard path |

**Each search covers one file.** A REAL shard covers a subset of the catalogue. The mixed Example file does not identify the original catalogue of each row. REAL membership alone does not establish stock, price, delivery time or successful synthesis.

### Inspect the default file

```sh
uv run retroguide inspect data/raw/example/parquet/0000000000-0001000000.parquet
```

`inspect` prints the input schema and row count. Search needs the `smiles` and `ecfp4` columns. The adjacent `.parquet.source.json` file records the download URL, collection, size and locally computed SHA-256 checksum.

### Search a REAL or PubChem shard

Set `COLLECTION=pubchem` instead of `real` to use PubChem. Run this block in one terminal. The dashboard uses port 8001 so you can leave the Example dashboard running on port 8000.

```sh
COLLECTION=real
SHARD="data/raw/$COLLECTION/parquet/0000000000-0001000000.parquet"
uv run retroguide download --collection "$COLLECTION" --shard 0
uv run retroguide inspect "$SHARD"
uv run retroguide search 'CC(=O)Oc1ccccc1C(=O)O' --shard "$SHARD" --top-k 10
uv run retroguide dashboard --shard "$SHARD" --port 8001
```

For `download`, `--shard` takes a **numeric index**. For `search`, `dashboard` and `ingest`, it takes a **local file path**. Downloading a new collection leaves the default unchanged.

## HTTP API

The dashboard runs on FastAPI. With the server running, use a second terminal to send the same search to `POST /api/search`. This example prints the formula and score for each hit and omits the large structure images.

```sh
curl -fsS http://127.0.0.1:8000/api/search \
  -H 'Content-Type: application/json' \
  -d '{"smiles":"CC(=O)Oc1ccccc1C(=O)O","top_k":5}' |
  uv run python -c '
import json, sys
data = json.load(sys.stdin)
print("Records searched", data["count"])
for rank, hit in enumerate(data["matches"], 1):
    print(rank, hit["formula"], format(hit["score"], ".2%"))
'
```

The API accepts `top_k` from 1 to 50, with a default of 10. The response contains `query`, `count` and `matches`. Each molecule includes its SMILES, formula, weight in g/mol and a 2D SVG image. Each match adds a score between 0 and 1.

## Optional ingestion

Use ingestion when you need validated identities, duplicate history and reusable fingerprint files. Run this example from the project root with the Example shard downloaded.

```mermaid
flowchart TD
    A[("Raw Parquet")] --> B["Read a batch and validate each record"]
    B -->|Invalid record| C["Log the rejection"]
    B -->|Valid record| D["Verify sampled fingerprints"]
    D -->|Mismatch| E["Stop before publishing"]
    D -->|Pass| F["Track canonical structure and source key in SQLite"]
    F -->|Every accepted row| G["Record occurrence and duplicate flag"]
    F -->|First occurrence| H["Write metadata and ECFP4 bytes"]
    G --> I["Check row alignment and publish the manifest"]
    H --> I
```

```sh
SHARD=data/raw/example/parquet/0000000000-0001000000.parquet
OUT="artifacts/example-10k-$(date +%Y%m%d-%H%M%S)"
uv run retroguide ingest \
  --collection example \
  --shard "$SHARD" \
  --output "$OUT" \
  --sample-size 10000 \
  --batch-size 4096 \
  --verify-rows-per-shard 128

uv run python -m json.tool "$OUT/manifest.json"
```

| Option | What changes |
| --- | --- |
| `--sample-size` | Number of input rows scanned from the beginning. Use `100000` or `1000000` for a larger run and change the output name accordingly. |
| `--batch-size` | Number of records read together. A smaller batch reduces the amount of data handled at once. |
| `--verify-rows-per-shard` | Regenerate fingerprints for the first 128 valid rows per file in this example. Use `-1` to verify all valid rows. |
| `--output` | A new directory for every run. Existing results are preserved. |

The downloader retrieves a full shard even for a small ingestion run. A 10K run and a 100K run on the same file overlap because both start at the first row.

### What gets saved

| Output | What to look for |
| --- | --- |
| `molecules.parquet` | Unique identities with original and canonical structures. Different source keys stay separate. |
| `occurrences.parquet` | Every accepted source row, its `row_id` and its duplicate flag. |
| `ecfp4.bin` | Packed fingerprints, 256 bytes per unique record. The vector at `row_id` corresponds to the metadata row with that ID. |
| `rejects.jsonl` | Invalid rows with reasons. An empty file means there were no rejects. |
| `manifest.json` | Counts, versions, runtime, memory use and checksums. |

In the recorded Example runs, 10,000 unique records produced **2.56 MB** of packed ECFP4 data and 100,000 produced **25.6 MB**. See the [artifact schema](docs/schema.md) for the full format.

## Docker

Build from the repository root with Docker running. The file is named `DockerFile`, so the command specifies its capitalization explicitly.

```sh
docker build -f DockerFile -t retroguide:dashboard .
docker run --rm retroguide:dashboard --help
```

The image contains the application and dependencies. Mount the existing dataset read-only at `/app/data` for search.

```sh
docker run --rm -v "$(pwd)/data:/app/data:ro" \
  retroguide:dashboard search 'CC(=O)Oc1ccccc1C(=O)O' --top-k 5
```

Start the containerized dashboard at [localhost on port 8000](http://127.0.0.1:8000). Stop any previous server on this port first.

```sh
docker run --rm -p 127.0.0.1:8000:8000 \
  -v "$(pwd)/data:/app/data:ro" \
  retroguide:dashboard dashboard --host 0.0.0.0
```

For ingestion, add a writable mount so the results stay on your computer when the container exits.

```sh
mkdir -p artifacts
docker run --rm \
  -v "$(pwd)/data:/app/data:ro" \
  -v "$(pwd)/artifacts:/app/artifacts" \
  retroguide:dashboard ingest --collection example \
  --shard data/raw/example/parquet/0000000000-0001000000.parquet \
  --output "artifacts/docker-10k-$(date +%Y%m%d-%H%M%S)" \
  --sample-size 10000 --batch-size 4096 --verify-rows-per-shard 128
```

## Research roadmap

**RetroX ends at a simulated experiment.** The entire workflow runs in software using public datasets and published measurements. Checked tasks are available today. Open tasks describe planned work.

```mermaid
flowchart TD
    A["User enters SMILES"] --> B["Molecular analysis"]
    B --> C["Similarity search"]
    B --> D["Property prediction"]
    B --> E["Retrosynthesis planning"]
    C --> F["Enamine REAL matches"]
    D --> G["ML model estimates"]
    E --> H["Routes from reaction data"]
    F --> I["Virtual wet lab"]
    G --> I
    H --> I
    I --> J["Simulated experiment"]
```

### 1. Enter a molecule

- [x] Accept a SMILES string in the terminal or dashboard.
- [x] Offer example molecules and explain invalid input.
- [x] Let the user select a search result as the next query.

### 2. Analyze the structure

- [x] Parse the structure with RDKit and draw it in 2D.
- [x] Calculate the molecular formula and molecular weight.
- [x] Generate the 2,048-bit ECFP4 fingerprint.
- [ ] Add hydrogen bond counts, rotatable bonds and polar surface area to the molecule card.

### 3A. Find similar molecules in Enamine REAL

- [x] Rank one local shard by Tanimoto similarity and export matches as CSV.
- [x] Support choosing a shard with `--shard`. The dashboard defaults to the mixed Example collection.
- [ ] [Download and inspect a REAL shard](#search-a-real-or-pubchem-shard), then run the aspirin query against it.
- [ ] Show the active collection, shard and record count alongside the ranking.
- [ ] Let users switch between downloaded collections in the dashboard.
- [ ] Pass the selected target and its ranked matches to the virtual wet lab as separate records.

### 3B. Predict a molecular property

- [ ] Start with aqueous solubility. Select a public dataset with measured values and documented conditions.
- [ ] Standardize units and separate measurements made under incompatible conditions.
- [ ] Split compounds by molecular scaffold so closely related structures stay in the same group.
- [ ] Train a baseline model using RDKit descriptors and evaluate its error on held-out scaffolds.
- [ ] Display the estimate, units, uncertainty and model version separately from calculated properties.

### 3C. Plan routes to the selected target

- [ ] Choose a public reaction dataset and retain a source reference for each record.
- [ ] Normalize reactant and product structures and flag incomplete records.
- [ ] Retrieve reaction precedents for the selected target and propose one-step disconnections.
- [ ] Link supported steps into candidate routes and check that each route leads to the exact target.
- [ ] Draw the route tree and show which steps have supporting data.

### 4. Set up the virtual wet lab

- [ ] Start with one benchmark reaction family that has published concentration measurements over time.
- [ ] Select a supported route step and show the target, similar compounds and property estimates for context.
- [ ] Define the kinetic model, required parameters, units and valid input ranges for that step.
- [ ] Fit the model to published data and reserve separate runs for evaluation.
- [ ] Show which data are missing when a route step falls outside the model's scope.

### 5. Run a simulated experiment

- [ ] Save the chosen model, input values and data sources as a reproducible scenario.
- [ ] Solve the model and plot simulated reactant and product concentrations over time.
- [ ] Overlay held-out published measurements and report prediction error where available.
- [ ] Let the user change one input within its supported range and compare the two runs.
- [ ] Export a simulation report with the plots, assumptions, uncertainty and model limits.

## Project guide

| Area | Entry point |
| --- | --- |
| Commands and options | [cli.py](src/retroguide/cli.py) · `uv run retroguide --help` |
| Web app | [FastAPI routes](src/retroguide/api/dashboard.py) · [Dashboard files](src/retroguide/api/static/) |
| Similarity and chemistry | [Search](src/retroguide/retrieval/search.py) · [Fingerprints](src/retroguide/chemistry/fingerprints.py) · [Identity](src/retroguide/chemistry/identity.py) |
| Data handling | [Download](src/retroguide/ingestion/download.py) · [Ingestion](src/retroguide/ingestion/pipeline.py) · [Artifact reader](src/retroguide/ingestion/reader.py) |

Run the automated checks with `uv run pytest -q`.

## Data and attribution

RetroX is an independent research prototype. It uses [USearchMolecules](https://github.com/unum-science/USearchMolecules) by Ash Vardanian, [DOI 10.5281/zenodo.21613663](https://doi.org/10.5281/zenodo.21613663). The upstream code uses Apache-2.0. Download data separately and check the applicable collection terms before redistribution. Keep proprietary structures out of public exports. See [upstream notes](docs/upstream.md).
