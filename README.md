![Datoso](https://github.com/laromicas/datoso/blob/master/bearlogo.png?raw=true)

# Datoso Seed FinalBurn Neo

[Datoso](https://github.com/laromicas/datoso) is a Python command line tool that downloads DAT files and organizes
them into a [ROMVault](https://www.romvault.com/)-compatible DatRoot.
This seed adds the DATs of [FinalBurn Neo](https://github.com/finalburnneo/FBNeo), the arcade and console emulator.

## What it fetches

FinalBurn Neo DATs for arcade and every supported console. They come from one of two sources (`FBNEO.DownloadFrom`):

- `libretro`: the DATs published in [libretro/FBNeo](https://github.com/libretro/FBNeo) (`dats/` of `master`).
- `finalburnneo` (default): downloads the latest FinalBurn Neo release and runs it with `-listinfo…` to generate the
  newest DATs. With a Windows build (`win32`/`win64`, picked from your Python) this needs Windows or WSL interop.

## Installation

Requires Python 3.11+. Use pip (a virtual environment is recommended):

```bash
pip install datoso-seed-fbneo
pip install "datoso[fbneo]"   # same, through datoso's extras
```

## Usage

```bash
datoso fbneo --fetch --process   # or -f -p
datoso fbneo -h                  # every option
```

| Option | Config `[FBNEO]` | Default |
|---|---|---|
| `--source finalburnneo\|libretro` | `DownloadFrom` | `finalburnneo` |
| `--system win32\|win64\|linuxsdl1.2\|linuxsdl2` | `System` | `win64` or `win32` |

Options apply to that run. To make one permanent, set it in the config, e.g.
`datoso config --set FBNEO.DownloadFrom libretro`.

See [Datoso](https://github.com/laromicas/datoso) for configuration and the other commands.

## Contributing

Pull requests are welcome. For major changes, please open an issue first to discuss what you would like to change.
Please make sure to update tests as appropriate.

## License

[MIT](https://choosealicense.com/licenses/mit/)
