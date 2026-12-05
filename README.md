# Eight-player CTGP Deluxe on Switch 1

Build an Atmosphère overlay for **Mario Kart 8 Deluxe 4.0.1** on the original Nintendo Switch. It combines local eight-player split screen with 16 extra CTGP cups, 64 custom courses, source tabs on the course cards, and CTGP’s regular and final-lap race music. The title and menus use stock game audio.

## What you need

- An original Switch already set up with [Atmosphère](https://github.com/Atmosphere-NX/Atmosphere), and eight compatible controllers for full split screen.
- Separate, unmodified NSP dumps of your own Mario Kart 8 Deluxe base game and its **4.0.1 update (`v1507328`)**. If the game is already installed on your Switch, [DBI’s Installed games MTP storage](https://github.com/rashevskyv/dbi#run-mtp-responder) can export the base and update separately. Use your own Booster Course Pass DLC if you want those retail cups.
- Your local copy of [CTGP Deluxe 1.1.1](https://www.ctgpdx.com/download), as the ZIP with its RomFS tree or as an MSP containing `romfs.bin`. The official standalone CTGP release targets 3.0.3. This installer builds its own 4.0.1 overlay from the archive.
- Python 3.11 or newer, [Zig 0.17.1](https://pypi.org/project/ziglang/0.17.1/), and about 6 GiB free on both the computer and SD card for the overlay.

Keep the game dumps, CTGP archive and generated bundle on your computer. The repository contains installer and compatibility code. The builder checks the title metadata and full program checksums of the supported NSPs, then selects the required files from your CTGP archive. Console keys are unnecessary.

## Build the bundle

Run these commands from the repository folder. The `build` command works as a single line in a shell or PowerShell. Use your own file paths.

```sh
python -m pip install ziglang==0.17.1
python -m ctgp_install build --base "inputs/Mario Kart 8 Deluxe.nsp" --update "inputs/Mario Kart 8 Deluxe 4.0.1.nsp" --ctgp "inputs/CTGPDX v1.1.1.zip" --output "out/switch"
```

Use a Python virtual environment if your system manages its Python packages. You can also point `--zig` at an installed Zig 0.17.1 executable. The builder downloads the pinned [mk8dx-8p v0.1.0 release](https://github.com/LorenzoMorelli/mk8dx-8p/releases/tag/v0.1.0) and checks its SHA-256. Pass `--eight-player-zip` with the original release ZIP to build offline. The output folder must be new.

## Install on your Switch

1. Back up your Mario Kart saves and any existing Mario Kart overlay to your computer. Install the base and update you supplied through your usual game-installation workflow. With [DBI](https://github.com/rashevskyv/dbi#run-mtp-responder), open **Run MTP responder** and copy your NSPs to **SD install**. Confirm that Mario Kart shows **Ver. 4.0.1** and fully close it.
2. Power off the console and mount its SD card. On Linux, replace `/path/to/SD` with its mount path. The installer checks for Atmosphère and patch conflicts, then stages and verifies the files before activating them.

   ```sh
   python -m ctgp_install install --bundle "out/switch" --sd-root "/path/to/SD"
   ```

3. Eject the card, boot Atmosphère, and launch the game. Pair the controllers, select **Multiplayer → 8P → Grand Prix**, then use **L/R** at the cup picker. From Mushroom Cup, six **R** presses reach Boo Cup. **X** switches to or from the Booster Course Pass cups. Omatsuri Circuit in Boo Cup is the smoke test for the CTGP track and its final-lap music.

On Windows or macOS, or when using DBI’s USB SD storage, copy the three folders listed below from the bundle to the corresponding places under the SD card’s `atmosphere` directory. First back up any existing folders at those destinations and any other patches for build ID `158C0C7399AABD7BF83795C2EF3484C7`, including IPS filenames with trailing zeros. Copy the title folder first, the graphics patch second and the picker patch last. Verify a mounted card with the command below. Each overlay file fits on FAT32.

## Verify or roll back

Verify the bundle on your computer with `python -m ctgp_install verify --bundle "out/switch"`. Add `--sd-root "/path/to/SD"` to verify the installed files on a mounted SD card.

This overlay owns three directories. For rollback, close the game, move those directories from the SD card to your computer, and restore your previous overlay from backup.

```text
atmosphere/contents/0100152000022000/
atmosphere/exefs_patches/mk8dx-401-ctgp-picker/
atmosphere/exefs_patches/mk8dx-401-ctgp-graphics-buffer/
```

An interrupted card copy can leave `.mk8dx-8p-ctgp-installing` at the SD root. With the installer stopped, move that folder and any partial payload directories to your computer before retrying. The bundle stays available for verification and reinstall.

## Verification and credits

- The bundle produced from the tested 4.0.1 NSPs and CTGP 1.1.1 MSP matches 1,076 files from the existing setup. The rebuilt picker preserves stock cup states and removes diagnostic writes. In Eden, it displayed the retail, Booster Course Pass and Boo Cup cards and loaded Omatsuri Circuit with eight virtual controllers. The original implementation reached that race’s final lap in Eden, and the Switch installation and race music were checked on hardware. An eight-physical-controller race is still pending.
- Run `python -m unittest discover -s tests -v` to check archive handling, overlay selection, and SD copy and conflict behavior.
- Eight-player split screen is Lorenzo Morelli’s [mk8dx-8p](https://github.com/LorenzoMorelli/mk8dx-8p), licensed GPL-2.0. The installer uses the upstream release directly. Course, preview and soundtrack credits are listed by the [CTGP Deluxe team](https://www.ctgpdx.com/credits), whose archive is for [personal use](https://www.ctgpdx.com/disclaimer).
- The installer and compatibility source in this repository use the [MIT license](LICENSE).
