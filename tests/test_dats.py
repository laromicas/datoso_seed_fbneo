"""FbneoDat's system map: each DAT header goes to FBNeo's own roms/<system> folder."""
import pytest

from datoso_seed_fbneo.dats import systems
from datoso_seed_fbneo.fetch import listinfos


@pytest.mark.parametrize(('header', 'folder'), [
    ('FinalBurn Neo - Atari 2600 Games', 'atari2600'),
    ('FinalBurn Neo - Astrocade Home Computer Games', 'astrocade'),
    ('FinalBurn Neo - GBA Games', 'gba'),
    ('FinalBurn Neo - Sega 32X Games', '32x'),
    ('FinalBurn Neo - Arcade Games', 'arcade'),
])
def test_system_folders(header, folder):
    assert systems[header] == folder


def test_every_emulator_dat_has_a_folder():
    headers = {file.removesuffix('.dat').replace('FinalBurn Neo ', 'FinalBurn Neo - ', 1) for file in listinfos.values()}
    assert headers - systems.keys() == set()


def test_the_new_switches_are_requested():
    assert {'-listinfoatari2600only', '-listinfoastrocadeonly', '-listinfogbaonly', '-listinfo32xonly'} <= listinfos.keys()
