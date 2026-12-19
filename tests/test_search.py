import pytest

pq = pytest.importorskip("pyarrow.parquet")
import pyarrow as pa

from retroguide.chemistry.fingerprints import query_ecfp4
from retroguide.chemistry.identity import InvalidMolecule
from retroguide.cli import main
from retroguide.ingestion.sources import shard_name
from retroguide.retrieval.search import search


def write_shard(path, structures):
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table({
        "smiles": structures,
        "ecfp4": pa.array([query_ecfp4(s) for s in structures], type=pa.binary(256)),
    })
    pq.write_table(table, path)


def test_search_prompt_default_shard_and_aspirin_table(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "data/raw/example/parquet" / shard_name(0)
    aspirin = "CC(=O)Oc1ccccc1C(=O)O"
    write_shard(path, ["CCO", "O=C(O)c1ccccc1O[P+](O)(O)O", aspirin + ".O.[Al]"])
    monkeypatch.setattr("builtins.input", lambda prompt: aspirin)
    assert main(["search", "--top-k", "2"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "| Rank | Molecular formula | Similarity score |",
        "| ---- | ----------------- | ---------------- |",
        "| 1    | C₉H₁₀AlO₅         | 92.31%           |",
        "| 2    | C₇H₈O₆P⁺          | 54.84%           |",
    ]


def test_search_across_batches_keeps_first_tie(tmp_path):
    path = tmp_path / "molecules.parquet"
    write_shard(path, ["OCC"] + ["C"] * 4095 + ["CCO", "CCCO"])
    hits = search("CCCO", path, top_k=2)
    assert [hit.smiles for hit in hits] == ["CCCO", "OCC"]
    assert [hit.score for hit in hits] == pytest.approx([1, 5 / 9])


def test_search_positional_query_and_small_shard(tmp_path, capsys):
    path = tmp_path / "molecules.parquet"
    write_shard(path, ["[Ca+2]"])
    assert main(["search", "[Ca+2]", "--shard", str(path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3
    assert "Ca²⁺" in lines[-1] and "100.00%" in lines[-1]


def test_search_invalid_input(tmp_path):
    missing = tmp_path / "missing.parquet"
    with pytest.raises(ValueError, match="top-k"):
        search("CCO", missing, top_k=0)
    with pytest.raises(InvalidMolecule):
        search("", missing)
    with pytest.raises(FileNotFoundError, match="--shard"):
        search("CCO", missing)
