# Eight-player CTGP Deluxe on Switch 1

Build an Atmosphère overlay for **Mario Kart 8 Deluxe 4.0.1** on the original Nintendo Switch. It combines local eight-player split screen with 16 extra CTGP cups, 64 custom courses, source tabs on the course cards, and CTGP’s regular and final-lap race music. CTGP’s original yellow arrows and side tabs point to the neighboring cup columns, and X hints mark the switch to and from the Booster Course Pass. The title and menus use stock game audio.

## Make SD files for an installed game

Starting with **v0.1.3**, you can make a ready-to-copy SD ZIP for an original Switch already running Atmosphère with Mario Kart 8 Deluxe **Ver. 4.0.1**. Game dumps and console keys are unnecessary. Use your own **CTGP Deluxe 1.1.1 ZIP or MSP** as input. The standalone CTGP package targets 3.0.3, and this tool prepares the overlay for 4.0.1. Keep the generated SD ZIP for personal use. [Atmosphère](https://github.com/Atmosphere-NX/Atmosphere) · [CTGP Deluxe download](https://www.ctgpdx.com/download)

1. **Check the installed game.** On the Switch HOME Menu, highlight Mario Kart, press **+**, and confirm **Ver. 4.0.1**. Close the game.
2. **Download and extract the installer ZIP** (for example, `mk8dx-8p-ctgp-v0.1.7.zip`). You need Python 3.11 or newer, about 10 GiB of free working space on the computer, and 6 GiB free on the SD card. [Latest release](https://github.com/4evry1/mk8dx-8p-ctgp/releases/latest)
3. **Open `Make SD ZIP.py` with Python.** Confirm the version, select the CTGP archive, and choose an output folder on your computer. When the build finishes, open the new `MK8DX-4.0.1-SD` folder and extract `MK8DX-4.0.1-SD.zip` on your computer. It contains an `atmosphere` folder ready to copy.
4. **Back up and copy.** Back up your saves. Move any existing Mario Kart overlay at the three destination paths and any other patches for build ID `158C0C7399AABD7BF83795C2EF3484C7` off the card first. Copy the title folder, the graphics patch folder, and then the picker patch folder to their matching paths on the SD card. In DBI, choose **Run MTP responder → 1: SD Card** and end the MTP session after the copy. If you use an SD card reader, safely eject the card. [Destination paths](#verify-or-roll-back)
5. **Launch Mario Kart in Atmosphère.** Select **Multiplayer → 8P → Grand Prix** or **VS Race**. Eight compatible controllers are needed for full split screen. Your installed Booster Course Pass DLC supplies the retail DLC cups.

In **VS Race → Courses**, pick how you want to race.

- **In Order** starts on the track you pick, even halfway through a cup. It follows the base game and unlocked Booster Course Pass courses in their usual order, then all 64 CTGP tracks from Boo Cup through Coin Cup, then wraps to Mario Kart Stadium. To start with CTGP, pick Omatsuri Circuit in Boo Cup.
- **Random** draws from the same pool without repeats. A short series can still be all retail.
- **Choose** lets you pick each track individually.

The pool has up to 160 tracks. The game's Race Count options are unchanged, with a maximum of 96 races per series when available.

**Upgrading for Smart Steering** — Run the v0.1.7 installer with your original CTGP Deluxe 1.1.1 archive. The installer checks the original files before changing the steering data locally. The patches ZIP alone cannot update the courses.

If you already have v0.1.6, close the game, back up your files and copy just `course_muunt.byaml` from the generated SD ZIP into the corresponding folder under `atmosphere/contents/0100152000022000/romfs/Course/` for each of these eight courses.

| Folder | Course |
| --- | --- |
| `CT_07` | Whale Lagoon |
| `CT_0A` | 3DS Mario Circuit |
| `CT_1A` | Cavi Cape Cliffside |
| `CT_1D` | RMX Choco Island 1 |
| `CT_1E` | Boshi's Skatepark |
| `CT_34` | GPDX Kingdom Way |
| `CT_36` | Wii Bowser's Castle |
| `CT_3E` | DS Delfino Square |

For v0.1.5 or earlier, follow the full installation steps above. The two- and five-lap tracks also use CTGP’s Lakitu model at `romfs/RaceCommon/JugemObj/JugemObj.bfres` together with the matching picker IPS and `subsdk1`. The race lengths are unchanged.

The desktop launcher uses Tk. For the command-line equivalent, run this from the extracted installer folder with the version you checked on your Switch and a new output directory. Both methods build and verify the same SD ZIP offline.

```sh
python -m ctgp_install sd-zip --installed-version 4.0.1 --ctgp "inputs/CTGPDX v1.1.1.zip" --output "out/sd-files"
```

## Build a folder using verified game dumps

If you want the installer to check the base and update program checksums, supply separate, unmodified NSP dumps of your own game and 4.0.1 update (`v1507328`). [DBI’s Installed games storage](https://github.com/rashevskyv/dbi#run-mtp-responder) can export them separately. Run this from the extracted installer folder to produce a bundle folder and verification manifest.

```sh
python -m ctgp_install build --base "inputs/Mario Kart 8 Deluxe.nsp" --update "inputs/Mario Kart 8 Deluxe 4.0.1.nsp" --ctgp "inputs/CTGPDX v1.1.1.zip" --output "out/switch"
```

The builder checks the SHA-256 of the bundled patches and of the bundled [mk8dx-8p v0.3.0 release](https://github.com/LorenzoMorelli/mk8dx-8p/releases/tag/v0.3.0). From a source clone without the bundled upstream ZIP, it downloads that pinned release instead; pass `--eight-player-zip` with a local copy to override either; a newer mk8dx-8p release ZIP is accepted there with a warning, though only the pinned release is verified against the CTGP overlay. The output folder must be new.

If you cloned the source, you can pass `--patch-zip` with the separate `mk8dx-8p-ctgp-patches.zip` from the release. To compile the patches yourself, install [Zig 0.17.1](https://pypi.org/project/ziglang/0.17.1/) with `python -m pip install ziglang==0.17.1` and run the original build command from the clone. The optional `--zig` points at an installed Zig executable.

## Install on your Switch

For the bundle folder produced by `build`, use the steps below.

1. Back up your Mario Kart saves and any existing Mario Kart overlay to your computer. Check that the installed game shows **Ver. 4.0.1** and fully close it.
2. Power off the console and mount its SD card. On Linux, replace `/path/to/SD` with its mount path. The installer checks for Atmosphère and patch conflicts, then stages and verifies the files before activating them.

   ```sh
   python -m ctgp_install install --bundle "out/switch" --sd-root "/path/to/SD"
   ```

3. Eject the card, boot Atmosphère, and launch the game. Pair the controllers and select **Multiplayer → 8P → Grand Prix** or **VS Race**. The side **L/R** hints scroll one cup column. From Mushroom Cup, six **R** presses reach Boo Cup. **X** switches to or from the Booster Course Pass cups. Omatsuri Circuit in Boo Cup is the smoke test for the CTGP track and its final-lap music.

On Windows or macOS, or when using DBI’s USB SD storage, copy the three folders listed below from the bundle to the corresponding places under the SD card’s `atmosphere` directory. First back up any existing folders at those destinations and any other patches for build ID `158C0C7399AABD7BF83795C2EF3484C7`, including IPS filenames with trailing zeros. Copy the title folder first, the graphics patch second and the picker patch last. Verify a mounted card with the command below. Each overlay file fits on FAT32.

## Verify or roll back

For the folder produced by the `build` command, verify the bundle on your computer with `python -m ctgp_install verify --bundle "out/switch"`. Add `--sd-root "/path/to/SD"` to verify the installed files on a mounted SD card.

This overlay owns three directories. For rollback, close the game, move those directories from the SD card to your computer, and restore your previous overlay from backup.

```text
atmosphere/contents/0100152000022000/
atmosphere/exefs_patches/mk8dx-401-ctgp-picker/
atmosphere/exefs_patches/mk8dx-401-ctgp-graphics-buffer/
```

An interrupted card copy can leave `.mk8dx-8p-ctgp-installing` at the SD root. With the installer stopped, move that folder and any partial payload directories to your computer before retrying. The bundle stays available for verification and reinstall.

## Cutting a release

On each push to `main`, the [Release workflow](https://github.com/4evry1/mk8dx-8p-ctgp/actions/workflows/release.yml) compares the installer and picker with the latest published release. If either changed, it runs the installer and picker tests, builds the archives, verifies their checksums and publishes the next patch version. Documentation and test changes alone skip publication.

To choose a version yourself, run **Actions → Release → Run workflow** on `main` and enter a new tag such as `v0.2.0`, or push that tag on a commit from `main`. Leave the manual tag field blank to retry the automatic check. To supply release notes, include `.github/release-notes/<tag>.md` in the commit being released. Otherwise GitHub generates the notes.

## Verification and credits

- The v0.1.3 SD ZIP built from a CTGP 1.1.1 MSP matched all 1,078 files from the dump-verified v0.1.2 overlay byte for byte. Players already using the v0.1.2 overlay can keep playing without reinstalling.
- The bundle produced from the tested 4.0.1 NSPs and CTGP 1.1.1 MSP matches 1,076 files from the existing setup. The rebuilt picker preserves stock cup states and removes diagnostic writes. In Eden, it displayed the retail, Booster Course Pass and Boo Cup cards and loaded Omatsuri Circuit with eight virtual controllers. The original implementation reached that race’s final lap in Eden, and the Switch installation and race music were checked on hardware. An eight-physical-controller race is still pending for this bundle; community testing of the v0.2.0-based bundle (see PR #2) ran eight-player mode on real Switch hardware successfully.
- Run `python -m unittest discover -s tests -v` to check archive handling, overlay selection, and SD copy and conflict behavior.
- Eight-player split screen is Lorenzo Morelli’s [mk8dx-8p](https://github.com/LorenzoMorelli/mk8dx-8p), licensed GPL-2.0 (see `LICENSE-mk8dx-8p.txt`). Release archives bundle the unmodified upstream v0.3.0 ZIP, verified against its pinned SHA-256, so installs do not depend on the upstream asset staying available. Course, preview and soundtrack credits are listed by the [CTGP Deluxe team](https://www.ctgpdx.com/credits), whose archive is for [personal use](https://www.ctgpdx.com/disclaimer).
- The installer and compatibility source in this repository use the [MIT license](LICENSE).
