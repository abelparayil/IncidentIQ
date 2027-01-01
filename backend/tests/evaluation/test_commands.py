import pytest
from click.testing import CliRunner

from evaluation.__main__ import cli


@pytest.mark.parametrize("label", ["../escape", "Has Space", "a/b"])
def test_labels_cannot_leave_the_runs_folder(label: str) -> None:
    result = CliRunner().invoke(cli, ["run", label])
    assert result.exit_code == 2
    assert "lowercase letters" in result.output


def test_summary_of_an_unknown_run_is_a_clear_error() -> None:
    result = CliRunner().invoke(cli, ["summary", "no-such-run"])
    assert result.exit_code == 1
    assert "There is no run called no-such-run" in result.output
