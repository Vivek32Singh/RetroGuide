import json

import pytest

from retroguide.cli import main


def test_target_cli_without_dataset(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["target", "OCC"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["canonical_cxsmiles"] == "CCO"
    assert result["formula"] == "C₂H₆O"


@pytest.mark.parametrize("args", [["search", "CCO"], ["dashboard", "--shard", "input.parquet"]])
def test_cli_rejects_removed_search_options(args):
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2
