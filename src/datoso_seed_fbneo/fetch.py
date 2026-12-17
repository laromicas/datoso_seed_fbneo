"""Fetch and download DAT files."""
import os
import shutil
import subprocess
import zipfile
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from dateutil import tz

from datoso.configuration import config, logger
from datoso.configuration.folder_helper import Folders
from datoso.errors import SeedFetchError
from datoso.helpers.download import DownloadProgress, downloader
from datoso_seed_fbneo import __prefix__
from datoso_seed_fbneo.args import DEFAULTS, default_system

urls = {
    'libretro': 'https://github.com/libretro/FBNeo/archive/refs/heads/master.zip',
    # 'finalburnneo': {
    #     'win32': 'https://github.com/finalburnneo/FBNeo/releases/download/latest/Windows.x32.zip',
    #     'win64': 'https://github.com/finalburnneo/FBNeo/releases/download/latest/Windows.x64.zip',
    #     'linuxsdl1.2': 'https://github.com/finalburnneo/FBNeo/releases/download/latest/Linux.SDL.1.2.zip',
    #     'linuxsdl2': 'https://github.com/finalburnneo/FBNeo/releases/download/latest/Linux.SDL.2.zip',
    # },
    'finalburnneo': {
        'win32': 'https://github.com/finalburnneo/FBNeo/releases/download/latest/windows-x86_32.zip',
        'win64': 'https://github.com/finalburnneo/FBNeo/releases/download/latest/windows-x86_64.zip',
        'linuxsdl1.2': 'https://github.com/finalburnneo/FBNeo/releases/download/latest/linux-sdl1-x86_64.zip',
        'linuxsdl2': 'https://github.com/finalburnneo/FBNeo/releases/download/latest/linux-sdl2-x86_64.zip',
    },
}

listinfos = {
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

class FBNeoFetcher:
    """Class for fetching FBNeo DAT files."""

    url: str = None
    folders: Folders = None

    def __init__(self, url: str, folders: Folders) -> None:
        """Initialize the FetchLibretro class with a URL."""
        self.url = url
        self.folders = folders


class FetchLibretro(FBNeoFetcher):
    """Class for fetching Libretro DAT files."""

    def download(self) -> None:
        """Download DAT files."""
        logger.info(f'Downloading {self.url} to {self.folders.download}\n')
        with DownloadProgress() as progress:
            downloader(url=self.url, destination=self.folders.download / 'fbneo.zip', progress=progress)
        logger.info(f'Extracting dats from {self.folders.download}\n')

    def extract_dats(self) -> None:
        """Extract the DAT files of the repo's dats/ folder."""
        with zipfile.ZipFile(self.folders.download / 'fbneo.zip', 'r') as zip_ref:
            dats = [f for f in zip_ref.filelist if f.filename.startswith('FBNeo-master/dats/')
                    and f.filename.endswith('.dat')]
            if not dats:
                msg = 'no DATs found in FBNeo-master/dats/ of the libretro download'
                raise SeedFetchError(msg)
            for file in dats:
                file_name = file.filename
                file.filename = Path(file_name).name
                zip_ref.extract(file, self.folders.dats)
                file.filename = file_name


class FetchFinalBurnNeo(FBNeoFetcher):
    """Class for fetching FinalBurn Neo DAT files."""

    exec_folder: Path = None
    listinfos: dict = None
    exec = None

    def download(self) -> None:
        """Download DAT files."""
        logger.info(f'Downloading {self.url} to {self.folders.download}\n')
        with DownloadProgress() as progress:
            downloader(url=self.url, destination=self.folders.download / 'fbneo.zip', progress=progress)
        logger.info(f'Extracting dats from {self.folders.download}\n')

    def init(self) -> None:
        """Initialize the executable folder."""
        self.listinfos = listinfos
        self.exec_folder = self.folders.download / 'exe'
        self.exec_folder.mkdir(parents=True, exist_ok=True)
        match config.get('FBNEO', 'System'):
            case 'win32':
                self.exec = 'fbneo.exe'
            case 'win64':
                self.exec = 'fbneo64.exe'
            case _:
                self.exec = 'fbneo'

    def execute_fbneo(self, parameter: str, file: str) -> None:
        """Run the emulator with a -listinfo switch and write its DAT; raise SeedFetchError if it can't."""
        executable = self.exec_folder / self.exec
        output = self.folders.dats / file
        with open(output, 'wb') as dat:
            try:
                process = subprocess.Popen(  # noqa: S603
                    [str(executable), parameter], cwd=self.exec_folder, stdout=dat, stderr=subprocess.PIPE,
                    start_new_session=True)  # Ctrl-C reaches datoso, which then stops the emulator
            except OSError as exc:
                msg = f"can't run {executable.name} (a Windows build needs Windows or WSL interop): {exc}"
                raise SeedFetchError(msg) from exc
            try:
                _, stderr = process.communicate()
            except BaseException:
                stop_emulator(process, executable)
                output.unlink(missing_ok=True)
                raise
        if process.returncode != 0:
            msg = f'{executable.name} {parameter} failed ({process.returncode}): {stderr.decode(errors="ignore")}'
            raise SeedFetchError(msg.strip())
        if output.stat().st_size == 0:
            msg = f'{executable.name} {parameter} wrote an empty DAT'
            raise SeedFetchError(msg)

    def get_dats(self) -> None:
        """Get DAT files."""
        for parameter, file in self.listinfos.items():
            self.execute_fbneo(parameter, file)

    def extract_dats(self) -> None:
        """Extract DAT files."""
        self.init()
        kill_windows_process(self.exec_folder / self.exec)  # a leftover run would block replacing the executable
        with zipfile.ZipFile(self.folders.download / 'fbneo.zip', 'r') as zip_ref:
            zip_ref.extractall(self.exec_folder)
        self.get_dats()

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


def backup(folders: Folders) -> None:
    """Backup DAT files."""
    logger.info(f'Making backup from {folders.dats}\n')
    backup_daily_name = f'fbneo-{datetime.now(tz.tzlocal()).strftime("%Y-%m-%d")}.zip'
    with zipfile.ZipFile(folders.backup / backup_daily_name, 'w') as zip_ref:
        for root, _, files in os.walk(folders.dats):
            for file in files:
                zip_ref.write(Path(root) / file, arcname=Path(root).relative_to(folders.dats) / file,
                            compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    logger.info(f'Backup created at {folders.backup}\n')

def clean(folders: Folders) -> None:
    """Clean download folder."""
    logger.info(f'Cleaning {folders.download}\n')
    path = folders.download / 'fbneo.zip'
    if path.exists():
        path.unlink()

def fbneo_fetcher_factory(source: str, folders: Folders) -> FBNeoFetcher:
    """Create a fetcher based on the source."""
    if source == 'libretro':
        return FetchLibretro(url=urls['libretro'], folders=folders)
    system: str = config.get('FBNEO', 'System') or default_system()
    return FetchFinalBurnNeo(url=urls['finalburnneo'][system], folders=folders)

def fetch() -> None:
    """Fetch and download DAT files."""
    folder_helper = Folders(seed=__prefix__)
    folder_helper.clean_dats()
    folder_helper.create_all()

    download_from = config.get('FBNEO', 'DownloadFrom') or DEFAULTS['DownloadFrom']
    fetcher = fbneo_fetcher_factory(download_from, folder_helper)

    fetcher.download()
    fetcher.extract_dats()
    backup(folder_helper)
    clean(folder_helper)
