# RetroChimera and the RetroGuide route planner

## Decision

Keep the exact molecule selected by the user as the root of the route. Make the single-step predictor replaceable. Use a separate search algorithm to assemble routes and a separate check to decide whether a route terminates in the chosen starting materials.

RetroGuide currently prepares the target locally. The rest of this document is a design proposal. No model checkpoint, external prediction service or vendor inventory is connected.

## What the published systems do

[Microsoft’s RetroChimera](https://github.com/microsoft/retrochimera) predicts ranked sets of precursors for a product. Its [Nature paper](https://www.nature.com/articles/s41586-026-11160-9) evaluates both single-step predictions and their use in multi-step search. [Insilico Medicine’s URSA](https://github.com/insilicomedicine/URSA) evaluates proposed routes. These tools answer different questions.

| Component | Role | Implication for RetroGuide |
| --- | --- | --- |
| R-SMILES 2 | A Transformer generates precursor strings directly. This gives it flexibility, with a risk of implausible proposals. | Parse each candidate and retain the input and raw output for review. |
| NeuralLoc | A graph model selects a reaction template and where to apply it. Its options depend on template coverage. | Record which method proposed a step, plus the template identifier when available. |
| Learned ensemble | A proposal gets a vote based on the source model and its rank. Agreement adds votes. | Preserve individual ranks. Treat the combined score as a ranking signal. A claim about experimental yield would require separate evidence. |
| Multi-step search | The authors benchmarked the predictor inside [Syntheseus](https://github.com/microsoft/syntheseus) and examined forward and feasibility filters. | Compare models with the same targets, starting materials and search budget. |
| Route evaluation | URSA checks tree consistency, whether leaves are in the supplied inventory and whether steps have supporting precedent. | Report separate indicators for completeness, precedent and unresolved steps. |

Sources for model behavior include [Microsoft’s architecture overview](https://www.microsoft.com/en-us/research/blog/improving-synthesis-prediction-of-small-molecules-at-scale-with-retrochimera/?lang=zh-cn) and the [URSA evaluation definitions](https://github.com/insilicomedicine/URSA/blob/main/README.md). URSA is a reference here. Its README lists restrictions on integration into automated pipelines.

## How RetroGuide could use it

```mermaid
flowchart TD
    A["Selected target"] --> B["Single-step predictor"]
    B --> C["Ranked precursor sets"]
    C --> D["Check identity, duplicates and cycles"]
    D --> E{"All leaves in the supplied inventory?"}
    E -->|Yes| F["Complete candidate route"]
    E -->|No| G{"Search budget left?"}
    G -->|Yes| H["Choose an unresolved precursor"]
    H --> B
    G -->|No| I["Partial route with unresolved leaves"]
    F --> J["Show step evidence and uncertainty"]
    I --> J
```

Consider a target T with two proposed ways to make it, one from A and B and another from C and D. Those are alternatives. Within the first proposal, **both A and B are required**. If only A is available, the planner must resolve B or mark that branch incomplete. A very similar molecule cannot silently take B’s place.

A precursor inventory can start as a small, versioned local list. With no inventory supplied, report availability as unknown. If the root is already in the list, report that separately from solving a route with at least one reaction.

## Implementation order for an 8 GB Mac

1. **Target identity, implemented.** Use `retroguide target` or `POST /api/target`. Preserve the original input, stereochemistry and disconnected components. Flag ambiguous targets for review.
2. **Single-step interface.** Accept a target and result count. Return precursor sets with source, model version, rank and score type. Start with a small set of recorded predictions so evaluation and the UI work offline. Label recorded examples explicitly.
3. **Prediction backend.** Compare a reaction-precedent baseline with one pretrained checkpoint. Record peak memory, latency and top-k recovery on held-out products. A retrieved analogue is insufficient evidence for a reaction.
4. **Route search.** Track precursor dependencies, reject cycles and bound depth, model calls and elapsed time. Keep unresolved branches visible. Compare search strategies under identical limits.
5. **Route review.** Show a tree with references, unsupported steps and alternatives. Distinguish model scores from measured outcomes. A complete tree still requires scientific review.

The [official environment](https://github.com/microsoft/retrochimera/blob/main/environment.yml) specifies Python 3.9.7 and a CUDA 12.1 build of PyTorch. RetroGuide uses Python 3.12 on Apple Silicon. Keep model inference isolated from the main app. Benchmark compatibility and memory before choosing local inference. The published configuration does not establish how much RAM a Mac port would need.

The [release](https://github.com/microsoft/retrochimera#checkpoints-for-retrochimera-1) lists Pistachio and USPTO checkpoints and a separate forward model. Record the checkpoint and inference settings for every comparison. No target should leave the local application without an explicit choice to use an external service.

## What would make RetroGuide useful

For each proposed route, show **which steps have evidence, which inputs remain unresolved and why the route was ranked**. Evaluate success with the fraction of exact targets reached, unsupported-step rate, runtime and peak memory. A useful comparison changes one component at a time. A table of similar molecules or a high model score alone cannot answer those questions.
