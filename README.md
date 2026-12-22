# RetroGuide

RetroGuide is a local retrosynthesis dashboard. Enter a molecule’s SMILES to view its structure, formula and molecular weight, or paste a reaction to inspect bond changes.

**Prediction coverage is limited to one rule for simple acyclic alcohols.** If the rule finds no match, the dashboard checks for the exact product in the optional USPTO-50K training data. No trained model is connected yet.

## Run locally

From the project directory with [uv](https://docs.astral.sh/uv/) installed, run

```sh
uv sync --locked --python 3.12
uv run retroguide dashboard
```

Open [localhost:8000](http://127.0.0.1:8000) and enter `CCO` for ethanol. Select **Analyze** to see ethene and water as proposed reactants. Press **Ctrl+C** in the terminal to stop the server.

## Try the CLI

```sh
uv run retroguide target 'CC(=O)Oc1ccccc1C(=O)O'  # Inspect aspirin
uv run retroguide predict 'CCO'                 # Suggest precursors
uv run retroguide reaction 'C=C.O>>CCO'         # Show bond changes
```

## Optional reaction dataset

Download and verify [USPTO-50K](https://github.com/vsomnath/graphretro/tree/971712b3874c178fe511daacabf3310f9340e061/datasets/uspto-50k), then select **Browse dataset** in the dashboard.

```sh
uv run retroguide dataset download --name uspto50k
uv run retroguide dataset inspect --name uspto50k
```

## Run with Docker

```sh
docker build -f DockerFile -t retroguide .
docker run --rm -p 127.0.0.1:8001:8000 -v "$PWD/data:/app/data:ro" retroguide dashboard --host 0.0.0.0
```

Open [localhost:8001](http://127.0.0.1:8001).
