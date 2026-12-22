# RetroGuide

RetroGuide is a retrosynthesis platform in development for researchers exploring how to synthesize a selected drug candidate. The goal is to start with the candidate’s SMILES, compare possible synthesis routes and simulate a chosen route in a virtual wet lab.

## Project overview

```mermaid
flowchart TD
    A["Drug candidate · SMILES"] --> B["Verify molecular structure"]
    B --> C["Predict molecular properties"]
    B --> D["Predict reactants and plan multi-step routes"]
    D --> E["Rank routes and review evidence for each step"]
    E --> F["Estimate quantities, temperature and reaction time"]
    C --> G["Virtual wet lab"]
    F --> G
    G --> H["Compare simulated outcomes and uncertainty"]
```

**Available today.** The local dashboard displays molecular structures, calculates formula and molecular weight, and highlights bond changes in supplied reactions. For simple acyclic alcohols, one rule suggests reactants. When the rule finds no match, the dashboard checks the optional USPTO-50K training data for the exact product.

**Planned.** Machine learning models will propose reactants for unseen targets and predict molecular properties. The route planner will work backward toward starting materials. The virtual wet lab will let users vary conditions and compare predicted outcomes for reactions supported by experimental data.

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
