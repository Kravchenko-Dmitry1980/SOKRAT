"""CLI entry-point contract for the first administrator."""

import subprocess
import sys

import pytest
from pydantic import SecretStr

from sokrat.config import PROJECT_ROOT


def test_create_admin_cli_has_no_password_argument_and_documents_interactive_entry() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "sokrat.cli", "create-admin", "--help"],
        cwd=PROJECT_ROOT / "services" / "api",
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )

    assert result.returncode == 0
    assert "--password" not in result.stdout
    assert "requested interactively" in result.stdout.casefold()


def test_reset_admin_password_cli_has_no_password_argument() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "sokrat.cli", "reset-admin-password", "--help"],
        cwd=PROJECT_ROOT / "services" / "api",
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )

    assert result.returncode == 0
    assert "--password" not in result.stdout
    assert "requested interactively" in result.stdout.casefold()


@pytest.mark.parametrize(
    ("app_env", "database_url"),
    [
        (
            "development",
            "postgresql+psycopg://synthetic:synthetic@example.test:5432/synthetic",
        ),
        (
            "production",
            "postgresql+psycopg://synthetic:synthetic@127.0.0.1:5432/synthetic",
        ),
    ],
)
def test_reset_admin_password_cli_refuses_remote_or_non_development_database(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    app_env: str,
    database_url: str,
) -> None:
    from sokrat import cli
    from sokrat.config import Settings

    settings = Settings(_env_file=None).model_copy(
        update={"app_env": app_env, "database_url": SecretStr(database_url)}
    )
    prompts = iter(["synthetic-admin@example.test"])
    passwords = iter(["Synthetic8!", "Synthetic8!"])
    terminal = type("Terminal", (), {"isatty": lambda _self: True})()
    monkeypatch.setattr(cli.sys, "stdin", terminal)
    monkeypatch.setattr("builtins.input", lambda _prompt: next(prompts))
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(passwords))
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(
        cli,
        "create_database_engine",
        lambda _settings: pytest.fail("refused configuration must not connect"),
    )

    result = cli.main(["reset-admin-password"])
    captured = capsys.readouterr()

    assert result == 2
    assert "synthetic:synthetic" not in captured.out + captured.err
    assert "Сброс" in captured.err


def test_reset_admin_password_cli_requires_a_terminal_before_prompting(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from sokrat import cli

    terminal = type("Pipe", (), {"isatty": lambda _self: False})()
    monkeypatch.setattr(cli.sys, "stdin", terminal)
    monkeypatch.setattr("builtins.input", lambda _prompt: pytest.fail("must not prompt"))

    result = cli.main(["reset-admin-password"])
    captured = capsys.readouterr()

    assert result == 2
    assert "интерактивном терминале" in captured.err
