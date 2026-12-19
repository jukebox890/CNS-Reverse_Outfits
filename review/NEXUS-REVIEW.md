# Release review guide

## Player workflow

The preparer runs on Windows outside the game. It reads installed EVE outfit definitions and game packages, processes eligible textures and colour vectors, and builds an installer for the user's own mod list. Neither launcher starts automatically with the game. The optional Start button opens Steam for the selected installation.

## Main files

| Source | Responsibility |
| --- | --- |
| Preparer.cs, SettingsPanel.cs, AppIcon.cs | Windows interface, preferences, local paths, command arguments and installer launch |
| PreparedInstaller.cs | Verifies the staged file list, hashes, expected loader type and companion structure before calling the installation script |
| app/Assets/prep.py | Scans, extracts, selects materials, stages the new output and commits a successful library revision |
| app/Assets/dna_variants.py and dna_output.py | Copy the selected definitions, preserve original choices and controls, add generated versions and plan distinct material bindings |
| app/Assets/colour_bake.py | Tiled texture and vector conversion, alpha preservation and protection filters |
| app/Assets/engine_free_backend.py | Writes material and texture assets under the unique generated namespace and validates the package triplet |
| app/Assets/installer | Exports the allowlisted installer. The PowerShell script checks the game is closed and verifies hashes, collisions, backups and rollback |
| app/Assets/uninstall_selected.py | Removes selected generated versions, preserving other entries and shared packages |

## Loader differences

- The offline scanner compares the core DLL against the SB UE4SS 1.3 reference or the 4.0.0 files observed on game build 26123051. The Lua path also checks the matching proxy, scripts, signatures and Blueprint helper enablement. A hash mismatch is advisory. For DNA only the optional UE4SS DLL version is reported. The preparer neither installs UE4SS nor edits its enablement files.
- AccessoryLink uses the delayed game-thread API when present, validates the returned handle and falls back to the paired delay and game-thread callbacks when needed. The single pending callback guard prevents a late callback from updating an obsolete selection.


- DNA builds are data-only in the game. They install `OutfitColours.dekcns.json`, `Prepared.json` and the generated triplet in `SB/Content/Paks/~mods/OutfitReversalPrepared`. The plugin, source definitions and originals are read-only inputs. Checks include the plugin hash, source files, generated IDs and a hash of the companion list. No code injection or DLL writes are needed.
- The legacy path integrates only recognized Lua source revisions and installs the helper scripts and prepared metadata under the old DekCNS scripts directory. See `public_integration.py`, `cns_compat.py` and `CNSRuntime`. The legacy helper supplies prepared selections in memory and can follow certain animated accessory components.
- Setup files go under local application data. The working directory `OutfitReversalPrepared` contains the library, reports, active installer, staging folders and backups. These contain local paths and may contain converted third-party content. They are excluded from both downloads.

## Dependencies

The bundled Python and PowerShell runtimes run separate processes. The extractor reads game packages using CUE4Parse. The first preparation may download a pinned FModel archive from the upstream GitHub release. The reader verifies the archive SHA-256 before extraction into the local cache. CUE4Parse can obtain compression dependencies when absent. A rebuild from an up-to-date library reuses the saved textures.

The runtime sends no outfit data to a service. Asset processing uses the local texconv and retoc programs. The supplied unsigned scripts use a child process policy option. No persistent execution policy or antivirus settings are changed. See [Third-party components](../THIRD-PARTY.md).

## References

- [SB UE4SS 1.3](https://www.nexusmods.com/stellarblade/mods/2952?tab=files)
- [Stellar Blade UE4SS 4.0.0](https://www.nexusmods.com/stellarblade/mods/4200?tab=files)
- [UE4SS releases and Lua API changes](https://github.com/UE4SS-RE/RE-UE4SS/releases)

- [CNS 3.1.0 and legacy 2.2 downloads](https://www.nexusmods.com/stellarblade/mods/1496?tab=files)
- [CNS author's changelog](https://github.com/Dekita/SB-CustomNanosuitSystem-Docs/blob/main/guides/cns-changelog.md)
- [Advanced outfit definitions](https://github.com/Dekita/SB-CustomNanosuitSystem-Docs/blob/main/guides/cns-json-advanced.md)
- [Reverse Outfits on Nexus](https://www.nexusmods.com/stellarblade/mods/4053)
