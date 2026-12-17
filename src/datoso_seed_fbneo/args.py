"""Argument parser for FinalBurn Neo seed."""
import platform

from datoso.commands.options import SeedOption
from datoso.configuration import config

SOURCES = ['finalburnneo', 'libretro']
SYSTEMS = ['win32', 'win64', 'linuxsdl1.2', 'linuxsdl2']
DEFAULTS = {'DownloadFrom': 'finalburnneo'}

OPTIONS = [
    SeedOption('--source', choices=SOURCES, config='DownloadFrom', help='Select source.'),
    SeedOption('--system', choices=SYSTEMS, config='System', help='Select system.'),
]


def default_system() -> str:
    """Windows build matching this Python (Linux executables are not supported)."""
    return 'win32' if platform.architecture()[0] == '32bit' else 'win64'


def init_config() -> None:
    """Initialize the configuration."""
    if not config.has_section('FBNEO'):
        config['FBNEO'] = {**DEFAULTS, 'System': default_system()}
    for key, value in DEFAULTS.items():
        if not config.has_option('FBNEO', key):
            config.set('FBNEO', key, str(value))
