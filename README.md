# RetroX

**Prepare an exact molecular target for retrosynthesis research.** Paste a SMILES string, inspect its structure, check its identity and export a target record. The dashboard runs locally without downloading a compound library.

[Quick start](#quick-start) · [Target workflow](#target-workflow) · [Precursor suggestions](#precursor-suggestions) · [Reaction inspection](#reaction-inspection) · [USPTO-50K](#uspto-50k) · [API](#http-api) · [Docker](#docker) · [Route planning](#retrosynthesis-roadmap)

![RetroX displaying the aspirin target, structure, molecular weight, canonical CXSMILES and InChIKey](docs/images/aspirin-target.png)

The dashboard and CLI prepare molecular targets. The CLI also suggests precursors for simple alcohols and inspects reaction records. A trained predictor, multi-step route search and simulation are planned. See the [RetroChimera analysis and design decisions](docs/retrochimera.md) for the proposed route planner.

## Quick start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and open a terminal in the repository root. The application is called **RetroX** and its command is `retroguide`. The examples use macOS or Linux shell syntax.

```sh
uv python install 3.12
uv sync --locked --python 3.12
uv run retroguide dashboard
```

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)**. The page starts with aspirin. Press **Ctrl+C** in the server terminal to stop it. To use another port, run `uv run retroguide dashboard --port 8001` and open [port 8001](http://127.0.0.1:8001).

## Target workflow

```mermaid
flowchart LR
    A["Enter SMILES"] --> B["Parse with RDKit"]
    B --> C["Inspect 2D structure"]
    B --> D["Check identity and components"]
    C --> E["Review exact target"]
    D --> E
    E --> F["Export JSON"]
```

1. **Select a target.** Paste a SMILES string or pick aspirin, caffeine, ibuprofen or paracetamol. Click **Analyze**.
2. **Inspect the structure.** Expand the drawing and check the intended stereochemistry. The molecular formula and weight are calculated from the submitted structure.
3. **Review components.** A dot in SMILES can separate a compound and a counterion or another fragment. The dashboard flags disconnected components and preserves them for review.
4. **Export the record.** Click **Export JSON** to save `retrox-target.json`. The file contains identifiers and calculated properties, with no proposed reaction steps.

<table>
  <tr><th>Inspect a structure in dark mode</th><th>Mobile view</th></tr>
  <tr>
    <td><img src="docs/images/target-detail.png" width="660" alt="Expanded caffeine structure in dark mode"></td>
    <td><img src="docs/images/caffeine-mobile.png" width="156" alt="Caffeine target identity on a phone-sized display"></td>
  </tr>
</table>

### Terminal

Quote SMILES strings so the shell preserves parentheses and other special characters.

```sh
uv run retroguide target 'CC(=O)Oc1ccccc1C(=O)O'
```

```json
{
  "smiles": "CC(=O)Oc1ccccc1C(=O)O",
  "canonical_cxsmiles": "CC(=O)Oc1ccccc1C(=O)O",
  "inchikey": "BSYNRYMUTXBXSQ-UHFFFAOYSA-N",
  "components": 1,
  "formula": "C₉H₈O₄",
  "weight": 180.16
}
```

The original SMILES preserves the input. Canonical CXSMILES provides a consistent structure representation. The InChIKey can be absent if RDKit cannot generate one. Weight is in g/mol.

## Precursor suggestions

Give `predict` a single target molecule. It uses a local RDKit rule and requires no model or dataset.

```sh
uv run retroguide predict 'CCO'
```

```text
Target: CCO
Method: rule-based (alkene-hydration-v1)
Proposed precursors: C=C + O
Reaction: C=C.O>>CCO
Structural hypotheses only. Selectivity and experimental feasibility are unverified.
```

The rule works backwards from [alkene hydration](https://openstax.org/books/organic-chemistry/pages/8-4-hydration-of-alkenes-addition-of-h2o-by-oxymercuration). It finds a carbon bearing an OH group next to a carbon bearing hydrogen. It disconnects the oxygen and turns the bond between the carbons into a double bond. RDKit recalculates implicit hydrogens, giving an alkene and water. Identical precursor sets appear once.

```mermaid
flowchart LR
    A["Ethanol · CCO"] --> B["Apply reverse hydration rule"]
    B --> C["Ethene + water · C=C.O"]
    C --> D["Inspect C=C.O>>CCO"]
    D --> E["Compare mapped bonds"]
```

The rule covers neutral, saturated, acyclic monoalcohols with carbon, hydrogen and oxygen only. Isotope labels and specified stereochemistry are outside its scope. Suggestions are unranked. The rule cannot determine which product would predominate or whether the proposed reaction is practical. An empty list only means the rule found no match.

```sh
uv run retroguide predict 'CCC(C)O' --json  # Two distinct candidate sets with atom maps
uv run retroguide predict 'CC(=O)Oc1ccccc1C(=O)O'  # Aspirin is outside this rule
```

## Reaction inspection

Run these commands in the project directory. Keep the single quotes so the shell passes `>` to RetroX. No server, dataset or model is needed.

```sh
uv run retroguide reaction 'C=C.O>>CCO'
uv run retroguide reaction '[CH2:1]=[CH2:2].[OH2:3]>>[CH3:1][CH2:2][OH:3]'
```

Both examples describe ethene and water forming ethanol. The format is `reactants>agents>products`. A dot separates components and `>>` leaves the agents field empty. In the first example RetroX infers a mapping because the full reaction matches the rule. The second example supplies the labels directly.

```text
Reactants: C=C + O
Agents: none listed
Products: CCO
Atom mapping: complete
Inferred by: alkene-hydration-v1
Mapped reaction: [CH2:1]=[CH2:2].[OH2:3]>>[CH3:1][CH2:2][OH:3]
Bond changes (reactants -> products):
  C:1 - C:2  double -> single (order changed)
  C:2 - O:3  none -> single (formed)
```

RDKit parses each field. RetroX keeps the original record and compares bond types between shared atom numbers. Agents are excluded. Automatic mapping recognizes the hydration rule in either direction and assigns one representative numbering when atoms are equivalent. It leaves supplied labels intact. Use `--no-auto-map` to inspect only supplied labels. Partial mappings can hide changes and unsupported unmapped reactions show unavailable bond changes.

Add `--json` to get a structured record. In JSON, `bond_changes: null` means comparison was unavailable and `bond_changes: []` means the compared pairs had no bond changes. The comparison covers explicit bonds and their orders. It does not check stereochemical changes, predict precursors or establish that the reaction will work in a lab.

## USPTO-50K

Use the CLI to explore recorded reactions from [GraphRetro’s original USPTO-50K files](https://github.com/vsomnath/graphretro/tree/971712b3874c178fe511daacabf3310f9340e061/datasets/uspto-50k). The download keeps the original atom labels and split assignments. It has no effect on the rule used by `predict`.

```sh
uv run retroguide dataset download --name uspto50k
uv run retroguide dataset inspect --name uspto50k
uv run retroguide dataset sample --name uspto50k --rows 10
```

```mermaid
flowchart LR
    A["GraphRetro CSV files"] --> B["Verify hashes and CSV structure"]
    B --> C["Save files and manifest"]
    C --> D["Inspect split and class counts"]
    C --> E["Sample recorded products and reactants"]
    C --> F["Optional RDKit check of supplied maps"]
```

| CLI split | Source file | Reaction records | Intended use |
| --- | --- | ---: | --- |
| `train` | `train.csv` | 40,008 | Learn patterns |
| `val` | `eval.csv` | 5,001 | Compare approaches during development |
| `test` | `test.csv` | 5,007 | Reserve for final evaluation |

The three CSVs total about 20.5 MB. RetroX checks their SHA-256 digests against a pinned revision and verifies the headers, reaction fields, class labels and counts before publishing them in `data/reactions/uspto50k/raw/`. The adjacent `manifest.json` records the source URLs, checksums and per-class counts. A repeated download verifies and reuses the local snapshot. Both `inspect` and `sample` work offline. To use a different location, pass the same `--root PATH` to each command.

`sample` reads the first requested rows of one split in file order. The default view shows the product and recorded reactants without map numbers. The patent ID can repeat, so identify a reaction by its split and one-based row number. JSON preserves the original mapped reaction string in `reaction_smiles`. Each split contains class labels 1 through 10.

```sh
uv run retroguide dataset sample --split val --rows 1 --json
uv run retroguide dataset inspect --json
uv run retroguide dataset inspect --check-maps
```

The optional map check parses all 50,016 reactions with RDKit and disables automatic mapping. A complete record has a matching label for every explicit atom on both sides. A partial record has some shared labels and can still be useful. Bond comparisons cover only pairs with shared labels. A rejected record failed parsing or map checks. Add `--json` to see up to five rejection examples per split.

## HTTP API

With the dashboard running, use a second terminal. The API accepts up to 2,048 characters and includes an SVG depiction in the `image` field. The example omits that field when printing.

```sh
curl -fsS http://127.0.0.1:8000/api/target \
  -H 'Content-Type: application/json' \
  -d '{"smiles":"CC(=O)Oc1ccccc1C(=O)O"}' |
  uv run python -c 'import json, sys; d = json.load(sys.stdin); d.pop("image"); print(json.dumps(d, ensure_ascii=False, indent=2))'
```

## Docker

Build from the repository root with Docker running. The file is named `DockerFile`. Target analysis needs no data mounts.

```sh
docker build -f DockerFile -t retroguide:target .
docker run --rm retroguide:target target 'CC(=O)Oc1ccccc1C(=O)O'
docker run --rm -p 127.0.0.1:8001:8000 retroguide:target dashboard --host 0.0.0.0
```

Open [the containerized dashboard](http://127.0.0.1:8001). The host port is 8001 so it can run alongside the local dashboard on port 8000.

## Retrosynthesis roadmap

The next milestone is a ranked list of precursor sets for the **exact target**. The [RetroChimera analysis](docs/retrochimera.md) explains the difference between a single-step predictor, a route planner and a route evaluator.

```mermaid
flowchart TD
    A["Prepared target"] --> B["Predict precursor sets"]
    B --> C["Filter invalid and repeated steps"]
    C --> D["Build alternative route trees"]
    D --> E["Check starting materials and unresolved branches"]
    E --> F["Review evidence for each step"]
    F --> G["Simulate supported cases"]
```

### 1. Target preparation

- [x] Accept SMILES in the CLI and dashboard without a dataset.
- [x] Preserve molecular identity and show disconnected components.
- [x] Export the target record for downstream analysis.

### 2. Single-step prediction

- [x] Inspect recorded reaction SMILES and compare bonds between mapped atoms in the CLI.
- [x] Suggest precursors and infer atom maps for the alkene hydration example offline.
- [x] Load the original USPTO-50K splits and inspect reaction labels and atom mapping coverage.
- [ ] Define a common output format for precursor sets, model versions, ranks and evidence.
- [ ] Build an offline baseline from a small set of documented reactions.
- [ ] Evaluate a pretrained model separately from the web application.
- [ ] Measure top-k recovery, invalid predictions, runtime and peak memory.

### 3. Multi-step route planning

- [ ] Represent alternative reactions and the full set of inputs required for each.
- [ ] Track repeated structures and cycles. Bound search by time, depth and model calls.
- [ ] Compare route endpoints with a small, explicit starting-material list.
- [ ] Display complete and partial route trees with unresolved branches.

### 4. Evidence and simulation

- [ ] Link reaction precedents to individual steps and expose unsupported predictions.
- [ ] Keep any property estimates separate from measured values and model scores.
- [ ] Choose one reaction family with published time-series data.
- [ ] Compare a simulation with held-out measurements and export assumptions and uncertainty.

## Project guide

| Area | Entry point |
| --- | --- |
| Commands | [CLI](src/retroguide/cli.py) · `uv run retroguide --help` |
| Target preparation | [Target](src/retroguide/chemistry/target.py) · [Identity](src/retroguide/chemistry/identity.py) |
| Precursor suggestions | [Local hydration rule and atom mapping](src/retroguide/chemistry/prediction.py) |
| Reaction inspection | [Reaction parser and bond comparison](src/retroguide/chemistry/reaction.py) |
| Reaction dataset | [USPTO-50K loader](src/retroguide/datasets/uspto50k.py) · [Commands](src/retroguide/datasets/commands.py) |
| Web app | [FastAPI routes](src/retroguide/api/dashboard.py) · [Dashboard files](src/retroguide/api/static/) |
| Data handling | [Download](src/retroguide/ingestion/download.py) · [Ingestion](src/retroguide/ingestion/pipeline.py) · [Artifact reader](src/retroguide/ingestion/reader.py) |

Run automated checks with `uv run pytest -q`.

The [standalone ingestion tools](docs/upstream.md) can validate previously downloaded reference data. The CLI target command and dashboard run independently of these tools.
