import pytest
from click.testing import CliRunner

from evaluation.__main__ import cli


@pytest.mark.parametrize("label", ["../escape", "Has Space", "a/b"])
def test_labels_cannot_leave_the_runs_folder(label: str) -> None:
    result = CliRunner().invoke(cli, ["run", label])
    assert result.exit_code == 2
    assert "lowercase letters" in result.output
