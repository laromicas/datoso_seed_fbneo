"""The definition of the seed."""
import logging
import platform
import shutil
import subprocess
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from datoso.seed import (
    DatInfo,
    FetchContext,
    NameContext,
    NameParts,
    SeedDefinition,
    SeedFetchError,
    SeedOption,
    Source,
)

from datoso_seed_fbneo import __description__, __version__

logger = logging.getLogger('datoso_seed_fbneo')
LOOK = 0.5  # seconds between two looks at a stop, or at a program that is ending
TRIES = 20
LIBRETRO = 'https://github.com/libretro/FBNeo/archive/refs/heads/master.zip'
RELEASES = 'https://github.com/finalburnneo/FBNeo/releases/download/latest'
BUILDS = {  # System: (zip, executable)
    'win32': ('windows-x86_32.zip', 'fbneo.exe'),
    'win64': ('windows-x86_64.zip', 'fbneo64.exe'),
    'linuxsdl1.2': ('linux-sdl1-x86_64.zip', 'fbneo'),
    'linuxsdl2': ('linux-sdl2-x86_64.zip', 'fbneo'),
}
SYSTEMS = {  # DAT name: its folder in the emulator's roms/
    'FinalBurn Neo - Arcade Games': 'arcade',
    'FinalBurn Neo - Astrocade Home Computer Games': 'astrocade',
    'FinalBurn Neo - Atari 2600 Games': 'atari2600',
    'FinalBurn Neo - ColecoVision Games': 'coleco',
    'FinalBurn Neo - Fairchild Channel F Games': 'channelf',
    'FinalBurn Neo - FDS Games': 'fds',
    'FinalBurn Neo - GBA Games': 'gba',
    'FinalBurn Neo - Game Gear Games': 'gamegear',
    'FinalBurn Neo - Master System Games': 'sms',
    'FinalBurn Neo - Megadrive Games': 'megadrive',
    'FinalBurn Neo - MSX 1 Games': 'msx',
    'FinalBurn Neo - Neo Geo Games': 'neogeo',
    'FinalBurn Neo - Neo Geo Pocket Games': 'ngp',
    'FinalBurn Neo - NES Games': 'nes',
    'FinalBurn Neo - SNES Games': 'snes',
    'FinalBurn Neo - PC-Engine Games': 'pce',
    'FinalBurn Neo - Sega 32X Games': '32x',
    'FinalBurn Neo - Sega SG-1000 Games': 'sg1000',
    'FinalBurn Neo - SuprGrafx Games': 'sgx',
    'FinalBurn Neo - TurboGrafx 16 Games': 'tg16',
    'FinalBurn Neo - ZX Spectrum Games': 'spectrum',
    'FinalBurn Neo - FinalBurn Neo - Neo Geo Games': 'neogeo',
}
LISTINFOS = {  # switch of the emulator: the DAT it writes
    '-listinfo': 'FinalBurn Neo Arcade Games.dat',
    '-listinfo32xonly': 'FinalBurn Neo Sega 32X Games.dat',
    '-listinfoastrocadeonly': 'FinalBurn Neo Astrocade Home Computer Games.dat',
    '-listinfoatari2600only': 'FinalBurn Neo Atari 2600 Games.dat',
    '-listinfochannelfonly': 'FinalBurn Neo Fairchild Channel F Games.dat',
    '-listinfocolecoonly': 'FinalBurn Neo ColecoVision Games.dat',
    '-listinfofdsonly': 'FinalBurn Neo FDS Games.dat',
    '-listinfogbaonly': 'FinalBurn Neo GBA Games.dat',
    '-listinfoggonly': 'FinalBurn Neo Game Gear Games.dat',
    '-listinfomdonly': 'FinalBurn Neo Megadrive Games.dat',
    '-listinfomsxonly': 'FinalBurn Neo MSX 1 Games.dat',
    '-listinfoneogeoonly': 'FinalBurn Neo Neo Geo Games.dat',
    '-listinfonesonly': 'FinalBurn Neo NES Games.dat',
    '-listinfongponly': 'FinalBurn Neo Neo Geo Pocket Games.dat',
    '-listinfopceonly': 'FinalBurn Neo PC-Engine Games.dat',
    '-listinfosg1000only': 'FinalBurn Neo Sega SG-1000 Games.dat',
    '-listinfosgxonly': 'FinalBurn Neo SuprGrafx Games.dat',
    '-listinfosmsonly': 'FinalBurn Neo Master System Games.dat',
    '-listinfosnesonly': 'FinalBurn Neo SNES Games.dat',
    '-listinfospectrumonly': 'FinalBurn Neo ZX Spectrum Games.dat',
    '-listinfotg16only': 'FinalBurn Neo TurboGrafx 16 Games.dat',
}


def name(dat: DatInfo, _ctx: NameContext) -> NameParts:
    """Name a DAT: the folders are those of the emulator."""
    return NameParts(prefix='Emulators', company='FinalBurnNeo/roms', system=SYSTEMS.get(dat.name, 'unknown'),
                     version=dat.header.get('version'))


def fetch(ctx: FetchContext) -> None:
    """Take the DATs of libretro's repository, or make them with the emulator."""
    if ctx.settings.get('DownloadFrom') == 'libretro':
        ctx.extract(ctx.download(LIBRETRO), members=lambda file: file.endswith('.dat'), strip='FBNeo-master/dats')
        return
    system = ctx.settings.get('System') or ('win32' if platform.architecture()[0] == '32bit' else 'win64')
    if system not in BUILDS:
        msg = f'System = {system}: it must be one of {", ".join(BUILDS)}'
        raise SeedFetchError(msg)
    archive, executable = BUILDS[system]
    folder = ctx.permanent('exe')  # the emulator asks to accept its terms if it does not find its configuration
    program, file = folder / executable, ctx.download(f'{RELEASES}/{archive}')
    remove_program(program, ctx.confirm)
    shutil.unpack_archive(file, folder)
    if program.exists():
        program.chmod(0o755)
    for number, (switch, file) in enumerate(LISTINFOS.items(), 1):
        write_dat(program, switch, ctx.folder() / file,
                  lambda done=number - 1: ctx.progress('DATs from the emulator', done, len(LISTINFOS)))
    ctx.progress('DATs from the emulator', len(LISTINFOS), len(LISTINFOS))


def remove_program(program: Path, confirm: Callable[[str], bool]) -> None:
    """Remove the old emulator; if it is open (Windows locks its file), close it, unless the user says no."""
    for number in range(TRIES):
        try:
            program.unlink(missing_ok=True)
        except OSError:  # WSL says "Input/output error" for a locked file
            if number == 0:
                if not confirm(f'{program.name} is open (a run that was cut can leave it so). Close it?'):
                    break
                logger.warning('Closing %s, which was open', program)
                kill_windows_process(program)
            time.sleep(LOOK)
        else:
            return
    msg = f'{program} is in use, or cannot be changed: close {program.name} and try again'
    raise SeedFetchError(msg)


def write_dat(executable: Path, switch: str, output: Path, look: Callable[[], None]) -> None:
    """Run the emulator with a -listinfo switch and write its DAT; raise SeedFetchError if it can't.

    ``look`` is called while it runs: it raises if the user stops the fetch.
    """
    with output.open('wb') as dat:
        try:
            process = subprocess.Popen(  # noqa: S603
                [str(executable), switch], cwd=executable.parent, stdout=dat, stderr=subprocess.PIPE,
                start_new_session=True)  # Ctrl-C reaches datoso, which then stops the emulator
        except OSError as exc:
            msg = f"can't run {executable.name} (a Windows build needs Windows or WSL interop): {exc}"
            raise SeedFetchError(msg) from exc
        try:
            while True:
                look()
                try:
                    _, stderr = process.communicate(timeout=LOOK)
                    break
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            stop_emulator(process, executable)
            raise
    if process.returncode != 0:
        msg = f'{executable.name} {switch} failed ({process.returncode}): {stderr.decode(errors="ignore")}'
        raise SeedFetchError(msg.strip())
    if output.stat().st_size == 0:
        msg = f'{executable.name} {switch} wrote an empty DAT'
        raise SeedFetchError(msg)


def stop_emulator(process: subprocess.Popen, executable: Path) -> None:
    """Kill an interrupted emulator run, and its Windows process when it is a .exe run through WSL interop."""
    with suppress(OSError):
        process.kill()
    with suppress(subprocess.TimeoutExpired):
        process.wait(timeout=10)
    kill_windows_process(executable)


def kill_windows_process(executable: Path) -> None:
    """Under WSL, stop the Windows process running exactly this .exe (other copies of the emulator are left alone)."""
    if executable.suffix.lower() != '.exe' or not (shutil.which('powershell.exe') and shutil.which('wslpath')):
        return
    with suppress(OSError, subprocess.SubprocessError):
        windows_path = subprocess.run(  # noqa: S603
            ['wslpath', '-w', str(executable)], capture_output=True, text=True, check=True, timeout=10,  # noqa: S607
        ).stdout.strip().replace("'", "''")
        command = f"Get-Process | Where-Object {{ $_.Path -eq '{windows_path}' }} | Stop-Process -Force"
        subprocess.run(['powershell.exe', '-NoProfile', '-Command', command],  # noqa: S603, S607
                       capture_output=True, check=False, timeout=30)


SEED = SeedDefinition(
    name='fbneo', prefix='fbneo', description=__description__, version=__version__,
    fetch=fetch,
    sources=(Source(folder='', namer=name),),
    rules=({'name': 'FBNeo', 'rules': [
        {'key': 'url', 'operator': 'contains', 'value': 'neo-source.com'},
        {'key': 'author', 'value': 'FinalBurn Neo'},
    ]},),
    options=(
        SeedOption('--source', choices=('finalburnneo', 'libretro'), config='DownloadFrom', help='Select source.'),
        SeedOption('--system', choices=tuple(BUILDS), config='System', help='Select system.'),
    ),
)
