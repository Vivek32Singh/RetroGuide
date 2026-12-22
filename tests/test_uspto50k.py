from hashlib import sha256
from io import BytesIO
import json

import pytest

from retroguide.cli import main
from retroguide.datasets import uspto50k as dataset


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    header = b"id,class,reactants>reagents>production\n"
    files = {
        "train.csv": header + b"patent,2,C=C.O>>CCO\npatent,3,C=C.O>>CCO\n",
        "eval.csv": header + b"eval,1,[CH4:1]>>[CH4:1]\n",
        "test.csv": header + b"test,10,CCO>O>CCO\n",
    }
    splits = {}
    for name, spec in dataset.SPLITS.items():
        data = files[spec.filename]
        splits[name] = dataset.Split(spec.filename, data.count(b"\n") - 1, len(data), sha256(data).hexdigest())
    monkeypatch.setattr(dataset, "SPLITS", splits)

    def opener(url, timeout):
        assert url.startswith(dataset.SOURCE + "/")
        return BytesIO(files[url.rsplit("/", 1)[1]])

    monkeypatch.setattr(dataset, "urlopen", opener)
    return tmp_path / "data/reactions/uspto50k/raw"


def test_download_inspect_and_reuse_without_network(snapshot, monkeypatch, capsys):
    assert main(["dataset", "download", "--name", "uspto50k"]) == 0
    assert "4 reaction records" in capsys.readouterr().out
    report = json.loads((snapshot / "manifest.json").read_text())
    assert report["splits"]["train"]["class_counts"] == {"2": 1, "3": 1}
    assert report["splits"]["val"]["file"] == "eval.csv"
    monkeypatch.setattr(dataset, "urlopen", lambda *a, **kw: pytest.fail("unexpected download"))
    for action in ("inspect", "download"):
        assert main(["dataset", action, "--json"]) == 0
        assert json.loads(capsys.readouterr().out) == report


def test_sample_preserves_splits_and_original_records(snapshot, capsys):
    dataset.download(snapshot)
    assert main(["dataset", "sample", "--name", "uspto50k", "--rows", "1"]) == 0
    text = capsys.readouterr().out
    assert "train #1" in text and "train #2" not in text
    assert "C=C + O" in text and "CCO" in text
    assert main(["dataset", "sample", "--split", "val", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"split": "val", "row": 1, "id": "eval", "class": 1, "reaction_smiles": "[CH4:1]>>[CH4:1]"}
    ]
    assert main(["dataset", "sample", "--rows", "10", "--json"]) == 0
    assert [r["row"] for r in json.loads(capsys.readouterr().out)] == [1, 2]
    assert main(["dataset", "sample", "--split", "test"]) == 0
    assert "Agents:    O" in capsys.readouterr().out
    assert main(["dataset", "sample", "--rows", "0"]) == 1


def test_map_check_never_infers_labels(snapshot, capsys):
    dataset.download(snapshot)
    assert main(["dataset", "inspect", "--check-maps", "--json"]) == 0
    splits = json.loads(capsys.readouterr().out)["splits"]
    assert splits["train"]["mapping_counts"]["unavailable"] == 2
    assert splits["val"]["mapping_counts"]["complete"] == 1
    assert splits["test"]["mapping_counts"]["rejected"] == 0


def test_missing_or_corrupt_cache_is_never_silently_replaced(snapshot):
    assert main(["dataset", "inspect"]) == 1
    dataset.download(snapshot)
    path = snapshot / "train.csv"
    bad = path.read_bytes().replace(b"patent", b"broken")
    path.write_bytes(bad)
    with pytest.raises(ValueError, match="Integrity"):
        dataset.download(snapshot)
    assert main(["dataset", "sample"]) == 1
    assert path.read_bytes() == bad


@pytest.mark.parametrize("payload", [b"truncated", b"x" * 200])
def test_bad_response_leaves_no_partial_files(snapshot, monkeypatch, payload):
    monkeypatch.setattr(dataset, "urlopen", lambda *args, **kwargs: BytesIO(payload))
    with pytest.raises(ValueError):
        dataset.download(snapshot)
    assert not list(snapshot.parent.iterdir())


@pytest.mark.parametrize("bad", [
    b"unexpected,columns\n",
    b"id,class,reactants>reagents>production\npatent,3,CCO\n",
    b"id,class,reactants>reagents>production\npatent,11,C>>C\n",
    b"id,class,reactants>reagents>production\n",
])
def test_malformed_snapshot_rejected_even_with_matching_hash(snapshot, monkeypatch, bad):
    monkeypatch.setattr(dataset, "SPLITS", {"train": dataset.Split("train.csv", 1, len(bad), sha256(bad).hexdigest())})
    monkeypatch.setattr(dataset, "urlopen", lambda *args, **kwargs: BytesIO(bad))
    with pytest.raises(ValueError):
        dataset.download(snapshot)
    assert not snapshot.exists()
