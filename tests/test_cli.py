from unittest.mock import MagicMock, patch

import pytest
from botocore.credentials import Credentials, ReadOnlyCredentials
from click.testing import CliRunner

import duckgate
from duckgate.catalog import TableSpec
from duckgate.cli import cli


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def config_toml(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    toml = tmp_path / "duckgate.toml"
    toml.write_text('[aws]\nprofile = "test"\nregion = "eu-central-1"\n[glue]\nenabled = false\n')
    return tmp_path


def _mock_session_no_glue():
    creds = MagicMock(spec=Credentials)
    creds.get_frozen_credentials.return_value = ReadOnlyCredentials(
        access_key="AKIATEST", secret_key="secret", token=None, account_id=None
    )
    session = MagicMock()
    session.get_credentials.return_value = creds
    return session


# All fixtures disable Glue, so only engine.py's boto3.Session needs patching.
ENGINE_SESSION = "duckgate.engine.boto3.Session"


def test_cli_help(runner):
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "SQL" in result.output


def test_cli_version_constant():
    assert duckgate.__version__ == "0.12.0"


def test_tables_command_no_config(runner, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli, ["tables"])
    assert result.exit_code != 0
    assert "duckgate init" in result.output


def test_tables_command_empty(runner, config_toml):
    mock = _mock_session_no_glue()
    with patch(ENGINE_SESSION, return_value=mock):
        result = runner.invoke(cli, ["tables"])
    assert result.exit_code == 0


def test_tables_command_does_not_create_duckdb_connection(runner, config_toml):
    with patch("duckgate.cli.create_connection", side_effect=AssertionError("should not run")):
        result = runner.invoke(cli, ["tables"])
    assert result.exit_code == 0


def test_describe_command_unknown_table(runner, config_toml):
    result = runner.invoke(cli, ["describe", "does_not_exist"])
    assert result.exit_code != 0
    assert "does_not_exist" in result.output
    assert "duckgate tables" in result.output


def test_init_command_creates_file(runner, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli, ["init", "--path", "duckgate.toml"])
    assert result.exit_code == 0
    assert (tmp_path / "duckgate.toml").exists()
    content = (tmp_path / "duckgate.toml").read_text()
    assert "[aws]" in content
    assert "profile" in content


def test_init_command_refuses_overwrite(runner, tmp_path, monkeypatch):
    (tmp_path / "duckgate.toml").write_text("[aws]\nprofile='x'\nregion='y'\n")
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli, ["init", "--path", "duckgate.toml"])
    assert result.exit_code != 0


def test_init_command_prompts_with_home_default(runner, tmp_path, monkeypatch):
    monkeypatch.setattr("duckgate.cli.Path.home", lambda: tmp_path)
    result = runner.invoke(cli, ["init"], input="\n")
    assert result.exit_code == 0
    expected = tmp_path / ".duckgate" / "config.toml"
    assert f"[{expected}]" in result.output
    assert expected.exists()
    assert "[aws]" in expected.read_text()


def test_init_command_prompt_accepts_custom_path(runner, tmp_path, monkeypatch):
    monkeypatch.setattr("duckgate.cli.Path.home", lambda: tmp_path)
    custom = tmp_path / "custom.toml"
    result = runner.invoke(cli, ["init"], input=f"{custom}\n")
    assert result.exit_code == 0
    assert custom.exists()
    assert not (tmp_path / ".duckgate" / "config.toml").exists()


def test_one_shot_query_table_format(runner, config_toml):
    mock = _mock_session_no_glue()
    with patch(ENGINE_SESSION, return_value=mock):
        result = runner.invoke(cli, ["-q", "SELECT 42 AS answer"])
    assert result.exit_code == 0
    assert "42" in result.output


def test_one_shot_query_csv_format(runner, config_toml):
    mock = _mock_session_no_glue()
    with patch(ENGINE_SESSION, return_value=mock):
        result = runner.invoke(cli, ["-q", "SELECT 42 AS answer", "--format", "csv"])
    assert result.exit_code == 0
    assert "answer" in result.output
    assert "42" in result.output


def test_one_shot_query_json_format(runner, config_toml):
    mock = _mock_session_no_glue()
    with patch(ENGINE_SESSION, return_value=mock):
        result = runner.invoke(cli, ["-q", "SELECT 42 AS answer", "--format", "json"])
    assert result.exit_code == 0
    assert "42" in result.output


def test_one_shot_query_default_limit_wraps_query(runner, config_toml):
    mock = _mock_session_no_glue()
    with patch(ENGINE_SESSION, return_value=mock):
        result = runner.invoke(cli, ["-q", "SELECT 42 AS answer"])
    assert result.exit_code == 0
    assert "42" in result.output
    assert "Note: no LIMIT" in result.output


def test_one_shot_query_limit_zero_disables_wrapping(runner, config_toml):
    mock = _mock_session_no_glue()
    with patch(ENGINE_SESSION, return_value=mock):
        result = runner.invoke(cli, ["-q", "SELECT 42 AS answer", "--limit", "0"])
    assert result.exit_code == 0
    assert "42" in result.output
    assert "Warning: no LIMIT" in result.output


def test_one_shot_query_timeout_cancels_slow_query(runner, config_toml):
    mock = _mock_session_no_glue()
    with patch(ENGINE_SESSION, return_value=mock):
        result = runner.invoke(
            cli,
            [
                "-q",
                "SELECT count(*) FROM range(100000000) t1, range(1000) t2",
                "--limit",
                "0",
                "--timeout",
                "1",
            ],
        )
    assert result.exit_code != 0
    assert "query canceled: exceeded 1s timeout" in result.output


def test_no_glue_flag_skips_glue_discovery(runner, tmp_path, monkeypatch):
    # duckgate.engine.boto3.Session and duckgate.catalog.boto3.Session both resolve to the
    # same shared `boto3` module's Session attribute — patch it once, not twice, or the two
    # patches clobber each other.
    monkeypatch.chdir(tmp_path)
    toml = tmp_path / "duckgate.toml"
    toml.write_text(
        '[aws]\nprofile = "test"\nregion = "eu-central-1"\n'
        '[glue]\nenabled = true\ndatabases = ["my_db"]\n'
    )
    mock = _mock_session_no_glue()
    with patch(ENGINE_SESSION, return_value=mock):
        result = runner.invoke(cli, ["-q", "SELECT 42 AS answer", "--no-glue"])
    assert result.exit_code == 0
    assert "42" in result.output
    # only _discover_glue ever calls session.client("glue", ...) — create_connection doesn't
    mock.client.assert_not_called()


def test_one_shot_query_runs_multiple_statements(runner, config_toml):
    with patch(ENGINE_SESSION, return_value=_mock_session_no_glue()):
        result = runner.invoke(
            cli, ["-q", "CREATE TEMP TABLE t AS SELECT 7 AS seven; SELECT * FROM t"]
        )
    assert result.exit_code == 0, result.output
    assert "seven" in result.output and "7" in result.output


def test_file_option_runs_sql_file(runner, config_toml):
    script = config_toml / "query.sql"
    script.write_text("-- setup\nCREATE TEMP TABLE t AS SELECT 42 AS answer;\n\nSELECT * FROM t;\n")
    with patch(ENGINE_SESSION, return_value=_mock_session_no_glue()):
        result = runner.invoke(cli, ["-f", str(script)])
    assert result.exit_code == 0, result.output
    assert "42" in result.output


def test_file_option_dash_reads_stdin(runner, config_toml):
    with patch(ENGINE_SESSION, return_value=_mock_session_no_glue()):
        result = runner.invoke(cli, ["-f", "-", "--format", "csv"], input="SELECT 42 AS answer;")
    assert result.exit_code == 0, result.output
    assert "answer\n42" in result.output


def test_piped_stdin_runs_as_query(runner, config_toml):
    with patch(ENGINE_SESSION, return_value=_mock_session_no_glue()):
        result = runner.invoke(cli, ["--format", "json"], input="SELECT 42 AS answer;")
    assert result.exit_code == 0, result.output
    assert '"answer": 42' in result.output


def test_query_and_file_are_mutually_exclusive(runner, config_toml):
    script = config_toml / "query.sql"
    script.write_text("SELECT 1;")
    result = runner.invoke(cli, ["-q", "SELECT 1", "-f", str(script)])
    assert result.exit_code != 0
    assert "either -q or -f" in result.output


def test_empty_script_is_an_error(runner, config_toml):
    with patch(ENGINE_SESSION, return_value=_mock_session_no_glue()):
        result = runner.invoke(cli, ["-f", "-"], input="-- nothing to run\n")
    assert result.exit_code == 1
    assert "no SQL statement" in result.output


def test_refresh_flag_is_passed_to_discovery(runner, config_toml):
    with (
        patch(ENGINE_SESSION, return_value=_mock_session_no_glue()),
        patch("duckgate.cli.discover_catalog", return_value={}) as discover,
    ):
        result = runner.invoke(cli, ["--refresh", "-q", "SELECT 1"])
    assert result.exit_code == 0, result.output
    assert discover.call_args.kwargs["refresh"] is True


@pytest.mark.parametrize("command", [["tables", "--refresh"], ["describe", "x", "--refresh"]])
def test_subcommands_accept_refresh(runner, config_toml, command):
    with patch("duckgate.cli.discover_catalog", return_value={}) as discover:
        runner.invoke(cli, command)
    assert discover.call_args.kwargs["refresh"] is True


def test_tables_notes_when_served_from_cache(runner, config_toml):
    (config_toml / "duckgate.toml").write_text(
        '[aws]\nprofile = "test"\nregion = "eu-central-1"\n[glue]\nenabled = true\n'
    )
    with (
        patch("duckgate.cli.discover_catalog", return_value={"t": None}),
        patch("duckgate.cli.glue_cache_age", return_value=720),
    ):
        result = runner.invoke(cli, ["tables"])
    assert result.exit_code == 0
    assert "cached 12m ago" in result.output
    assert "--refresh" in result.output


def test_timed_out_query_prints_athena_hint_on_stderr(runner, config_toml):
    catalog = {"events": TableSpec(path="unused", format="parquet", glue_table='"db"."events"')}
    with (
        patch(ENGINE_SESSION, return_value=_mock_session_no_glue()),
        patch("duckgate.cli.discover_catalog", return_value=catalog),
        patch("duckgate.catalog._try_register", return_value=True),
    ):
        result = runner.invoke(
            cli,
            [
                "-q",
                "SELECT count(*) FROM range(100000000) events, range(1000) t2",
                "--limit",
                "0",
                "--timeout",
                "1",
            ],
        )
    assert result.exit_code == 1
    assert '"db"."events"' in result.stderr
    assert "Hint:" not in result.stdout


def test_one_shot_query_never_imports_pandas(tmp_path):
    # a fresh interpreter: inside the test session other tests may have imported pandas
    import subprocess
    import sys

    script = """
import os, sys
from unittest.mock import MagicMock, patch
from botocore.credentials import Credentials, ReadOnlyCredentials
from click.testing import CliRunner
from duckgate.cli import cli
os.chdir(sys.argv[1])
open("duckgate.toml", "w").write('[aws]\\nprofile = "test"\\nregion = "eu-central-1"\\n')
creds = MagicMock(spec=Credentials)
creds.get_frozen_credentials.return_value = ReadOnlyCredentials("AKIA", "s", None, None)
session = MagicMock()
session.get_credentials.return_value = creds
with patch("duckgate.engine.boto3.Session", return_value=session):
    result = CliRunner().invoke(cli, ["--no-glue", "-q", "SELECT 1 AS a", "--format", "json"])
assert result.exit_code == 0, result.output
print("pandas" in sys.modules)
"""
    out = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path)], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "False"
