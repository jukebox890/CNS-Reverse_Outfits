# CNS – Reverse Outfits 0.5.1

## UE4SS compatibility

- The scan recognises both SB UE4SS 1.3 and the tested Stellar Blade UE4SS 4.0.0 files. It checks each release separately and links to the relevant download if a file is missing or different.
- CNS 3.1.0 uses DNA with either loader or with UE4SS absent. Your current DNA colours can stay in place when changing only UE4SS.
- With CNS 2.2 the accessory helper uses delayed game-thread callbacks where available and falls back to the older two-step timer. Choose **Rebuild saved** and **Install prepared** to refresh that helper. Use only one CNS version at a time.
- The tests cover files, generated installers and simulated Lua callbacks. Gameplay on each loader still needs checking.

## Colour options from 0.5.0

- **Convert all to black** keeps shadow and highlight detail while turning eligible colours into neutral blacks. Skin protection and the red and gold options still apply. The mode works with materials driven by textures or colour vectors.
- **Rebuild saved** packages all matching saved versions for your current loader. Upgrading from 0.4.x? Run it before installing. To add black to an existing selection, first enable **Advanced settings → Enable advanced settings → Keep previous colour versions of selected outfits**.
- **CNS 3.1.0 DNA beta** gets separate **[Colours]** entries. Use their arrows to choose the original or a conversion. This preserves existing outfits and presets and avoids writing to CNS itself. Select the generated entry again if you used a preset pointing to a legacy colour index.
- **CNS 2.2** keeps the checked UE4SS helper and original selection workflow.

## Fixes

The preparer skips its own generated list, handles inherited controls and incomplete optional arrays, and checks for duplicate IDs. Separate generated paths and placeholders preserve material positions when CNS removes duplicate and empty strings. The installer checks the current plugin, original outfit files, managed companion files and conflicting package IDs, including packages in DNA Mods. The tool also handles interrupted reader downloads, large-package hashing and stale saved entries.

## Before playing

Use only one version of CNS. Close the game while installing or uninstalling. Read **README.md** for setup, requirements and backups. Test a new outfit in game before building a large batch. The DNA integration is experimental. Separate animated accessories can keep their original colours, and complex materials can require a visual check. This release has been tested offline, including preparation, package checks, test installations and removal.
