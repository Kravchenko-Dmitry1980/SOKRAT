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


def test_synthetic_demo_seed_cli_requires_an_explicit_admin_login() -> None:
    from sokrat.cli import build_parser

    parser = build_parser()
    subparsers = next(action for action in parser._actions if action.dest == "command")

    assert "seed-synthetic-demo" in subparsers.choices
    args = parser.parse_args(["seed-synthetic-demo", "--login", "synthetic-admin@example.test"])
    assert args.login == "synthetic-admin@example.test"


@pytest.mark.parametrize(
    ("app_env", "database_url"),
    [
        ("production", "postgresql+psycopg://synthetic:synthetic@127.0.0.1:5432/synthetic"),
        ("development", "postgresql+psycopg://synthetic:synthetic@example.test:5432/synthetic"),
    ],
)
def test_create_admin_cli_refuses_nonlocal_database_before_connecting(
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
    engine_calls: list[object] = []
    writes: list[object] = []

    class FakeEngine:
        def dispose(self) -> None:
            return None

    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(
        cli,
        "create_database_engine",
        lambda _settings: engine_calls.append(object()) or FakeEngine(),
    )
    monkeypatch.setattr(cli, "create_first_admin", lambda *_args: writes.append(object()))
    monkeypatch.setattr("builtins.input", lambda _prompt: "synthetic-admin")
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: "Synthetic8!")

    result = cli.main(
        ["create-admin", "--login", "synthetic-admin", "--display-name", "Synthetic Admin"]
    )
    captured = capsys.readouterr()

    assert result == 2
    assert "development/test" in captured.err or "loopback" in captured.err.casefold()
    assert "synthetic:synthetic" not in captured.out + captured.err
    assert engine_calls == []
    assert writes == []


def test_bootstrap_admin_organization_cli_refuses_remote_database_before_connecting(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from sokrat import cli
    from sokrat.config import Settings

    settings = Settings(_env_file=None).model_copy(
        update={
            "app_env": "development",
            "database_url": SecretStr(
                "postgresql+psycopg://synthetic:synthetic@example.test:5432/synthetic"
            ),
        }
    )
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(
        cli, "create_database_engine", lambda _settings: pytest.fail("must not connect")
    )

    try:
        result = cli.main(["bootstrap-admin-organization", "--login", "synthetic-admin"])
    except SystemExit as exc:
        result = exc.code
    captured = capsys.readouterr()

    assert result == 2
    assert "loopback" in captured.err.casefold()
    assert "synthetic:synthetic" not in captured.out + captured.err


@pytest.mark.parametrize(
    "destination_override",
    [
        "host=remote.example",
        "hostaddr=192.0.2.8",
        "service=remote-profile",
        "servicefile=%2Fprivate%2Fpostgresql.conf",
    ],
)
@pytest.mark.parametrize(
    "command",
    [
        ["create-admin", "--login", "synthetic-admin", "--display-name", "Synthetic Admin"],
        ["create-admin", "--if-missing", "--login", "admin"],
        ["bootstrap-admin-organization", "--login", "synthetic-admin"],
        ["reset-admin-password"],
        ["seed-synthetic"],
        ["seed-synthetic-demo", "--login", "synthetic-admin@example.test"],
    ],
    ids=[
        "create-admin",
        "create-admin-if-missing",
        "bootstrap-admin",
        "reset-password",
        "seed-synthetic",
        "seed-synthetic-demo",
    ],
)
def test_local_mutating_cli_commands_refuse_postgres_destination_overrides_before_connecting(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: list[str],
    destination_override: str,
) -> None:
    from sokrat import cli
    from sokrat.config import Settings

    database_url = SecretStr(
        "postgresql+psycopg://synthetic:synthetic@127.0.0.1:5432/synthetic?" + destination_override
    )
    settings = Settings(_env_file=None).model_copy(
        update={"app_env": "development", "database_url": database_url}
    )
    terminal = type("Terminal", (), {"isatty": lambda _self: True})()
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(cli.sys, "stdin", terminal)
    monkeypatch.setattr(
        cli,
        "create_database_engine",
        lambda _settings: pytest.fail("unsafe destination must not connect"),
    )
    monkeypatch.setattr(
        "builtins.input", lambda _prompt: pytest.fail("unsafe destination must not prompt")
    )
    monkeypatch.setattr(
        cli.getpass,
        "getpass",
        lambda _prompt: pytest.fail("unsafe destination must not prompt for a password"),
    )

    result = cli.main(command)
    captured = capsys.readouterr()

    assert result == 2
    assert "loopback" in captured.err.casefold()
    assert "synthetic:synthetic" not in captured.out + captured.err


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
