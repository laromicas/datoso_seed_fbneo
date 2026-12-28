"""The 2.0 definition: golden files, and whole runs with no network and no real emulator."""
import json
import shutil
import time
import zipfile
from pathlib import Path

import pytest
from datoso.testing import check_definition, golden, run_offline

from datoso_seed_fbneo import seed
from datoso_seed_fbneo.seed import LISTINFOS, RELEASES, SEED, SYSTEMS

TESTS = Path(__file__).parent
FETCH = TESTS / 'fixtures' / 'fetch'


def test_definition():
    assert check_definition(SEED) == []


def test_golden(update_golden):
    assert golden(SEED, TESTS / 'golden', update=update_golden) == []


def test_every_dat_has_a_folder():
    names = {file.removesuffix('.dat').replace('FinalBurn Neo ', 'FinalBurn Neo - ', 1) for file in LISTINFOS.values()}
    assert names <= SYSTEMS.keys()


def test_run_with_libretro(tmp_path):
    run = run_offline(SEED, FETCH, tmp_path, {('FBNEO', 'DownloadFrom'): 'libretro'})
    assert (run.fetched.result, run.processed.exit_code) == ('ok', 0)
    assert len(run.placed) == len(run.downloaded) == 3


def run_emulator(tmp_path, script, **settings):
    """Run with a zip that has ``script`` as the emulator."""
    site = tmp_path / 'site'
    site.mkdir()
    with zipfile.ZipFile(site / 'build.zip', 'w') as build:
        build.writestr('readme.txt', 'x')
        if script:
            build.writestr('fbneo', f'#!/bin/sh\n{script}\n')
    (site / 'responses.json').write_text(json.dumps({'responses': [
        {'url': f'{RELEASES}/linux-sdl2-x86_64.zip', 'status': 200, 'body': 'build.zip'}]}))
    values = {('FBNEO', key): value for key, value in {'System': 'linuxsdl2', **settings}.items()}
    return run_offline(SEED, site, tmp_path, values)


def test_run_with_the_emulator(tmp_path):
    recorded = json.loads((FETCH / 'responses.json').read_text(encoding='utf-8'))['emulator']
    dats = tmp_path / 'made'
    dats.mkdir()
    for switch, file in recorded.items():
        shutil.copy(FETCH / file, dats / switch)
    run = run_emulator(tmp_path, f'cat "{dats}/$1"')
    assert (run.fetched.result, run.processed.exit_code) == ('ok', 0)
    assert run.downloaded == sorted(LISTINFOS.values())
    assert 'Emulators/FinalBurnNeo/roms/arcade/FinalBurn Neo Arcade Games.dat' in run.placed
    assert len(run.placed) == len(LISTINFOS)


@pytest.mark.parametrize(('script', 'error'), [
    ('echo boom >&2; exit 3', 'failed (3): boom'), ('exit 0', 'wrote an empty DAT'), ('', "can't run fbneo")])
def test_an_emulator_that_fails(tmp_path, script, error):
    run = run_emulator(tmp_path, script)
    assert run.fetched.result == 'failed'
    assert error in run.fetched.error


def test_an_unknown_system(tmp_path):
    assert 'must be one of' in run_emulator(tmp_path, '', System='amiga').fetched.error


def test_an_interrupted_run_stops_the_emulator(tmp_path, monkeypatch):
    started, windows = [], []
    real = seed.subprocess.Popen

    class Interrupted(real):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            started.append(self)

        def communicate(self, *_args, **_kwargs):
            raise KeyboardInterrupt
    monkeypatch.setattr(seed.subprocess, 'Popen', Interrupted)
    monkeypatch.setattr(seed, 'kill_windows_process', windows.append)
    with pytest.raises(KeyboardInterrupt):
        run_emulator(tmp_path, 'sleep 30')
    assert started[0].poll() is not None
    assert [path.name for path in windows] == ['fbneo']


def test_a_stop_is_seen_while_the_emulator_runs(tmp_path):
    program = tmp_path / 'fbneo'
    program.write_text('#!/bin/sh\nexec sleep 30\n')
    program.chmod(0o755)
    looks = []

    def look():
        looks.append(1)
        if len(looks) > 1:
            raise KeyboardInterrupt
    start = time.monotonic()
    with pytest.raises(KeyboardInterrupt):
        seed.write_dat(program, '-listinfo', tmp_path / 'x.dat', look)
    assert time.monotonic() - start < 10  # noqa: PLR2004


@pytest.mark.parametrize(('answer', 'closes'), [(True, True), (True, False), (False, False)])
def test_an_open_emulator_is_closed_if_the_user_agrees(tmp_path, monkeypatch, answer, closes):
    program, stopped = tmp_path / 'fbneo64.exe', []
    program.write_text('old')
    real = Path.unlink

    def unlink(path, missing_ok=False):  # noqa: FBT002
        if path == program and not (closes and stopped):
            raise OSError(5, 'Input/output error')
        real(path, missing_ok)
    monkeypatch.setattr(Path, 'unlink', unlink)
    monkeypatch.setattr(seed, 'kill_windows_process', stopped.append)
    monkeypatch.setattr(seed.time, 'sleep', lambda _: None)
    if closes:
        seed.remove_program(program, lambda _: answer)
    else:
        with pytest.raises(seed.SeedFetchError, match='close fbneo64.exe'):
            seed.remove_program(program, lambda _: answer)
    assert (stopped, program.exists()) == ([program] if answer else [], not closes)


def test_the_windows_process_is_stopped_by_its_path(monkeypatch, tmp_path):
    calls = []

    def run(command, **_kwargs):
        calls.append(command)
        return seed.subprocess.CompletedProcess(command, 0, stdout="C:\\it's\\fbneo64.exe\n")
    monkeypatch.setattr(seed.shutil, 'which', lambda name: f'/usr/bin/{name}')
    monkeypatch.setattr(seed.subprocess, 'run', run)
    seed.kill_windows_process(tmp_path / 'fbneo')
    assert calls == []
    seed.kill_windows_process(tmp_path / 'fbneo64.exe')
    assert "$_.Path -eq 'C:\\it''s\\fbneo64.exe'" in calls[1][3]


def test_the_emulator_keeps_its_configuration(tmp_path):
    """It asks to accept its terms if it does not find it: every fetch must run it in the same folder."""
    script = 'test -e config/agreed || echo asked >> ../asked; mkdir -p config; touch config/agreed; echo "$1"'
    for name in ('first', 'second'):
        (tmp_path / name).mkdir()
    assert run_emulator(tmp_path / 'first', script).fetched.result == 'ok'
    exe = next(tmp_path.rglob('exe'))
    assert (exe / 'config/agreed').is_file()
    assert (exe.parent / 'asked').read_text() == 'asked\n'
    target = tmp_path / 'second' / exe.relative_to(tmp_path / 'first')
    shutil.copytree(exe, target)
    assert run_emulator(tmp_path / 'second', script).fetched.result == 'ok'
    assert not (target.parent / 'asked').exists()
