"""The dispatcher preserves the original command's explicit boundaries."""
from types import SimpleNamespace

import pytest
from evals import advisory_investigation as cli


@pytest.mark.parametrize('command', cli.COMMANDS, ids=lambda command: command.name)
def test_routes_only_fixed_module_and_passes_exact_arguments(monkeypatch, command):
    calls = []
    forwarded = ['preview', '--scope', '/private/source.json', '--scope-sha256', 'a' * 64, '--confirm-local']

    def load(name):
        calls.append(name)
        return SimpleNamespace(main=lambda args: calls.append(args) or 7)

    monkeypatch.setattr(cli, 'import_module', load)
    assert cli.main([command.name, *forwarded]) == 7
    assert calls == [cli.PREFIX + command.module, forwarded]


@pytest.mark.parametrize('args', [[], ['--help'], ['-h'], ['commands']])
def test_discovery_does_not_import_or_run_any_command(monkeypatch, capsys, args):
    monkeypatch.setattr(cli, 'import_module', lambda *_: pytest.fail('unexpected import'))
    assert cli.main(args) == 0
    result = capsys.readouterr()
    assert all(command.name in result.out for command in cli.COMMANDS)
    assert not result.err


@pytest.mark.parametrize('args', [['evals.some_module'], ['--secret=private'], ['../client'], ['send'], ['--help', 'client']])
def test_unknown_route_does_not_import_or_echo_arbitrary_arguments(monkeypatch, capsys, args):
    monkeypatch.setattr(cli, 'import_module', lambda *_: pytest.fail('unexpected import'))
    assert cli.main(args) == 2
    result = capsys.readouterr()
    assert result.err == 'Unknown advisory investigation command; use --help.\n'
    assert not result.out


def test_bare_client_only_requests_existing_help(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, 'import_module', lambda name: SimpleNamespace(main=lambda args: calls.append(args) or 0))
    assert cli.main(['client']) == 0
    assert calls == [['--help']]


def test_dispatch_does_not_inject_disclosure_or_transmission_confirmation(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, 'import_module', lambda name: SimpleNamespace(main=lambda args: calls.append(args) or 2))
    values = ['client', 'send', '--confirm-local']
    assert cli.main(values) == 2
    assert calls == [['send', '--confirm-local']]
    assert '--confirm-exact-disclosure' not in calls[0]
    assert '--confirm-external-transmission' not in calls[0]


def test_registry_has_distinct_commands_and_fixed_module_names():
    assert len({command.name for command in cli.COMMANDS}) == len(cli.COMMANDS)
    assert len({command.module for command in cli.COMMANDS}) == len(cli.COMMANDS)
    assert all(command.module.endswith('_operator') for command in cli.COMMANDS)


@pytest.mark.parametrize('alias,canonical', list(cli.ALIASES.items()))
def test_fixed_gap_aliases_forward_only_original_arguments(monkeypatch, alias, canonical):
    calls = []
    original = next(command for command in cli.COMMANDS if command.name == canonical)
    forwarded = ['preview', '--gap-checkpoint-sha256', 'a'*64, '--row-count', '2']

    def load(name):
        calls.append(name)
        return SimpleNamespace(main=lambda args: calls.append(args) or 9)

    monkeypatch.setattr(cli, 'import_module', load)
    assert cli.main([alias, *forwarded]) == 9
    assert calls == [cli.PREFIX + original.module, forwarded]


def test_short_gap_aliases_discoverable_and_not_ambiguous(monkeypatch, capsys):
    monkeypatch.setattr(cli, 'import_module', lambda *_: pytest.fail('unexpected import'))
    names = {command.name for command in cli.COMMANDS}
    assert not (set(cli.ALIASES) & names)
    assert set(cli.ALIASES.values()) <= names
    assert cli.main(['commands']) == 0
    commands = capsys.readouterr().out.splitlines()
    assert len(commands) == len(set(commands))
    assert set(cli.ALIASES) <= set(commands)
    assert cli.main(['--help']) == 0
    help_text = capsys.readouterr().out
    assert all(alias in help_text for alias in cli.ALIASES)
    assert cli.main(['gap-checkpoint-unknown', '--secret=private']) == 2
    assert capsys.readouterr().err == 'Unknown advisory investigation command; use --help.\n'


def test_bare_gap_alias_only_requests_downstream_help(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, 'import_module', lambda name: SimpleNamespace(
        main=lambda args: calls.append(args) or 0))
    assert cli.main(['gap-checkpoint-bundle']) == 0
    assert calls == [['--help']]
