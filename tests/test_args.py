"""CLI flags of the fbneo seed (datoso 2.0 args contract)."""

from unittest import mock

import pytest
from datoso.commands import cli
from datoso.configuration import config
from datoso_seed_fbneo.args import OPTIONS, init_config
from typer.testing import CliRunner

runner = CliRunner()


@pytest.fixture(autouse=True)
def seed_config(monkeypatch):
    """Fresh FBNEO section; the seed command itself is not run."""
    monkeypatch.setattr(cli, 'command_seed', mock.Mock())
    monkeypatch.setattr(cli, 'initial_setup', mock.Mock())
    saved = dict(config['FBNEO']) if config.has_section('FBNEO') else None
    config.remove_section('FBNEO')
    init_config()
    yield
    config.remove_section('FBNEO')
    if saved is not None:
        config['FBNEO'] = saved


def test_help_lists_every_option():
    result = runner.invoke(cli.app, ['fbneo', '-h'])
    assert result.exit_code == 0, result.output
    for option in OPTIONS:
        assert option.opts[0] in result.output


@pytest.mark.parametrize(
    ('argv', 'expected'),
    [
        (
            ['--source', 'libretro', '--system', 'linuxsdl2'],
            {'DownloadFrom': 'libretro', 'System': 'linuxsdl2'},
        )
    ],
)
def test_flags_are_stored_in_config(argv, expected):
    result = runner.invoke(cli.app, ['fbneo', '-p', *argv])
    assert result.exit_code == 0, result.output
    for key, value in expected.items():
        assert config['FBNEO'][key] == value


def test_unused_flags_keep_config():
    before = dict(config['FBNEO'])
    assert runner.invoke(cli.app, ['fbneo', '-p']).exit_code == 0
    assert dict(config['FBNEO']) == before


@pytest.mark.parametrize('argv', [['--source', 'nope'], ['--fetch-full'], ['--fetch-light']])
def test_invalid_values(argv):
    assert runner.invoke(cli.app, ['fbneo', '-p', *argv]).exit_code == 2


def test_init_config_defaults():
    assert config['FBNEO']['DownloadFrom'] == 'finalburnneo'
    assert config['FBNEO']['System'] in ('win32', 'win64')
    assert 'FetchFull' not in config['FBNEO'] and 'FetchLight' not in config['FBNEO']
