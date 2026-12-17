"""fbneo fetch: libretro extraction and running the emulator, without network or a real binary."""
import stat
import zipfile

import pytest
from datoso.errors import SeedFetchError
from datoso_seed_fbneo import fetch


class FakeFolders:
    def __init__(self, tmp_path):
        self.download = tmp_path / 'download'
        self.dats = tmp_path / 'dats'
        self.download.mkdir()
        self.dats.mkdir()


@pytest.fixture
def folders(tmp_path):
    return FakeFolders(tmp_path)


def test_libretro_extracts_every_dat_into_one_folder(folders):
    with zipfile.ZipFile(folders.download / 'fbneo.zip', 'w') as zip_ref:
        zip_ref.writestr('FBNeo-master/dats/FinalBurn Neo (Arcade only).dat', '<datafile/>')
        zip_ref.writestr('FBNeo-master/dats/FinalBurn Neo (NES Games only).dat', '<datafile/>')
        zip_ref.writestr('FBNeo-master/src/readme.txt', 'x')
    fetch.FetchLibretro(url='', folders=folders).extract_dats()
    assert sorted(p.name for p in folders.dats.iterdir()) == [
        'FinalBurn Neo (Arcade only).dat', 'FinalBurn Neo (NES Games only).dat']


def test_libretro_without_dats_raises(folders):
    with zipfile.ZipFile(folders.download / 'fbneo.zip', 'w') as zip_ref:
        zip_ref.writestr('FBNeo-master/README.md', 'x')
    with pytest.raises(SeedFetchError, match='no DATs found'):
        fetch.FetchLibretro(url='', folders=folders).extract_dats()


def emulator(folders, script: str) -> fetch.FetchFinalBurnNeo:
    """A FetchFinalBurnNeo whose executable is a small shell script."""
    fetcher = fetch.FetchFinalBurnNeo(url='', folders=folders)
    fetcher.init()
    fetcher.exec = 'fbneo'
    executable = fetcher.exec_folder / 'fbneo'
    executable.write_text(f'#!/bin/sh\n{script}\n')
    executable.chmod(executable.stat().st_mode | stat.S_IEXEC)
    return fetcher


def test_emulator_writes_each_listinfo_dat(folders):
    fetcher = emulator(folders, 'echo "<datafile>$1</datafile>"')
    fetcher.execute_fbneo('-listinfonesonly', 'NES.dat')
    assert (folders.dats / 'NES.dat').read_text().strip() == '<datafile>-listinfonesonly</datafile>'


@pytest.mark.parametrize(('script', 'message'), [
    ('echo boom >&2; exit 3', 'failed \\(3\\): boom'),
    ('exit 0', 'wrote an empty DAT'),
])
def test_emulator_errors_raise(folders, script, message):
    with pytest.raises(SeedFetchError, match=message):
        emulator(folders, script).execute_fbneo('-listinfo', 'Arcade.dat')


def test_missing_emulator_raises(folders):
    fetcher = fetch.FetchFinalBurnNeo(url='', folders=folders)
    fetcher.init()
    fetcher.exec = 'fbneo64.exe'
    with pytest.raises(SeedFetchError, match="can't run fbneo64.exe"):
        fetcher.execute_fbneo('-listinfo', 'Arcade.dat')


def test_factory_uses_the_default_system_when_unset(monkeypatch, folders):
    monkeypatch.setattr(fetch.config, 'get', lambda *_args, **_kwargs: None)
    monkeypatch.setattr(fetch, 'default_system', lambda: 'win32')
    assert isinstance(fetch.fbneo_fetcher_factory('libretro', folders), fetch.FetchLibretro)
    assert fetch.fbneo_fetcher_factory('finalburnneo', folders).url.endswith('windows-x86_32.zip')


def test_interrupted_run_kills_the_emulator_and_removes_the_partial_dat(folders, monkeypatch):
    fetcher = emulator(folders, 'echo partial; sleep 30')
    started = []
    real_popen = fetch.subprocess.Popen

    class InterruptedPopen(real_popen):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            started.append(self)

        def communicate(self, *args, **kwargs):
            raise KeyboardInterrupt

    windows = []
    monkeypatch.setattr(fetch.subprocess, 'Popen', InterruptedPopen)
    monkeypatch.setattr(fetch, 'kill_windows_process', windows.append)
    with pytest.raises(KeyboardInterrupt):
        fetcher.execute_fbneo('-listinfo', 'Arcade.dat')
    assert started[0].poll() is not None  # no emulator left running
    assert not (folders.dats / 'Arcade.dat').exists()
    assert windows == [fetcher.exec_folder / 'fbneo']


def test_kill_windows_process_targets_the_exact_path(monkeypatch, tmp_path):
    calls = []

    def run(command, **_kwargs):
        calls.append(command)
        return fetch.subprocess.CompletedProcess(command, 0, stdout="C:\\\\it's\\\\fbneo64.exe\n")

    monkeypatch.setattr(fetch.shutil, 'which', lambda name: f'/usr/bin/{name}')
    monkeypatch.setattr(fetch.subprocess, 'run', run)
    fetch.kill_windows_process(tmp_path / 'fbneo')  # not a .exe: nothing to do
    assert calls == []
    fetch.kill_windows_process(tmp_path / 'fbneo64.exe')
    assert calls[0] == ['wslpath', '-w', str(tmp_path / 'fbneo64.exe')]
    assert calls[1][:3] == ['powershell.exe', '-NoProfile', '-Command']
    assert "$_.Path -eq 'C:\\\\it''s\\\\fbneo64.exe'" in calls[1][3]


def test_kill_windows_process_needs_wsl(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch.shutil, 'which', lambda _name: None)
    monkeypatch.setattr(fetch.subprocess, 'run', lambda *_a, **_k: pytest.fail('must not run'))
    fetch.kill_windows_process(tmp_path / 'fbneo64.exe')


def test_extract_stops_a_leftover_emulator_first(folders, monkeypatch):
    with zipfile.ZipFile(folders.download / 'fbneo.zip', 'w') as zip_ref:
        zip_ref.writestr('fbneo64.exe', 'new build')
    if not fetch.config.has_section('FBNEO'):  # no user config on CI
        fetch.config.add_section('FBNEO')
    monkeypatch.setitem(fetch.config['FBNEO'], 'System', 'win64')  # init() picks the executable from it
    fetcher = fetch.FetchFinalBurnNeo(url='', folders=folders)
    order = []
    monkeypatch.setattr(fetch, 'kill_windows_process', lambda path: order.append(('kill', path.name)))
    monkeypatch.setattr(fetcher, 'get_dats', lambda: order.append(('dats', None)))
    fetcher.extract_dats()
    assert order == [('kill', 'fbneo64.exe'), ('dats', None)]
    assert (fetcher.exec_folder / 'fbneo64.exe').read_text() == 'new build'
