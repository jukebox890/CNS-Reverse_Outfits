# CNS – Reverse Outfits 0.5.1

Create reversed, black or white versions of custom EVE body outfits. The original outfit stays available. This Windows x64 build targets Stellar Blade PC and includes a new, experimental integration for CNS 3.1.0.

## Upgrade from an earlier release

1. Close Stellar Blade. Extract the complete ZIP into a fresh folder outside the game. Keep `OutfitColoursPreparer.exe` next to `Assets`.
2. Run the preparer. In **Settings**, choose the Stellar Blade folder that contains `SB`. Click **1. Scan outfits**.
3. Click **Rebuild saved** to package your existing colours for the current CNS version. It uses all matching saved versions and ignores the current colour settings and checkboxes. Missing, changed or duplicate source outfits stay in the local library but are excluded from this build.
4. After the rebuild succeeds, click **4. Install prepared**. The installer checks the files and backs up the previous generated output.
5. On DNA, open CNS and search for **[Colours]**. Choose the companion outfit and use its arrows to cycle through original and converted versions. On CNS 2.2, use the arrows on the original outfit.

Rebuild saved needs your preparation library. If it is unavailable, follow the new-outfit steps. After changing CNS versions, discard any old installer you copied elsewhere. Rebuild with the current version before installing again.

## Make a new version

1. Scan and select one or more outfits. Start with one when testing a new outfit or game update.
2. Select the colour mode and protections. **To keep earlier colours on the selected outfits**, open Advanced, tick **Enable advanced settings** and tick **Keep previous colour versions of selected outfits**. With this off, fresh successful preparations replace earlier colours on the selected outfits. Unchecked outfits keep their saved versions.
3. Click **3. Prepare selected**. Wait for successful completion. This builds files outside the game.
4. To add more versions, change the settings and repeat with **Keep previous** enabled. Install once after the last preparation. Keep the game closed during installation.
5. Use **4. Install prepared**. In the game, compare the original with every new variant. Check skin, seams, controls, accessories and switching back to the original before saving a preset.

## Colour modes

| Mode | Result |
| --- | --- |
| Reverse colours | Complements colours and normally reverses lightness. Disable lightness inversion to keep the original shading direction. |
| Convert all to black | Creates neutral dark shades. Highlights, seams and folds stay visible. The darkest source black stays black. |
| Convert all to white | Creates pale shades while keeping texture detail. |

Black mode uses up to 55 shades before game compression. A surface can look lighter or tinted under different lighting, shaders, reflections or CNS controls. For a neutral comparison, use a white multiplier (1, 1, 1) on an existing tint control. The tool leaves normal maps, roughness and texture alpha alone.

- **Preserve skin-like texture colours** protects likely skin on mixed textures. It can also retain tan or peach clothing. Dedicated skin materials are excluded separately. The filter cannot identify every skin pixel.
- **Retain red** and **Retain gold** protect those colours in all three modes. Turn them off for an all-black fabric result. Skin protection remains independent.
- Advanced strengths default to 50. Higher values widen protection. Zero switches that filter off. At 100, strong skin evidence can preserve an entire mixed material.
- **Reverse red and blue** only applies to Reverse. Retaining red takes priority.

## Requirements and differences

Use [Custom Nanosuit System](https://www.nexusmods.com/stellarblade/mods/1496?tab=files) and installed custom outfits with their original packages and definitions.

| Setup | How the preparer works |
| --- | --- |
| CNS 3.1.0, DNA beta | Uses separate CNS definitions. No Lua helper, DLL patches or UE4SS requirement. Disable the old UE4SS DekCNS if it is still active. Other UE4SS mods can stay installed. |
| CNS 2.2, UE4SS | Uses the original checked Lua integration. Includes support for the inspected Fix 1.4 and recognized earlier helper revisions. Use one matching loader from the list below. Unrecognized scripts are refused. |

The preparer recognises [SB UE4SS 1.3](https://www.nexusmods.com/stellarblade/mods/2952?tab=files) and the tested [UE4SS 4.0.0 installation](https://www.nexusmods.com/stellarblade/mods/4200?tab=files) on Stellar Blade build 26123051. Check the game build when choosing a download. Use one UE4SS release at a time. Avoid mixing loader DLLs and helper scripts across releases. A newer or customised set can trigger an unverified warning. Check the files before changing versions.

For **DNA**, UE4SS is optional. If your 0.5.0 DNA colours are already installed, changing UE4SS alone does not require a rebuild. For **CNS 2.2**, make sure DekCNS, BPML_GenericFunctions and BPModLoaderMod are enabled. Rebuild and install to update the accessory helper. A clean 4.0 installation can use enabled.txt without mods.txt. The preparer checks local files offline and cannot confirm the game has loaded a mod.

Follow [Dekita's upgrade instructions](https://github.com/Dekita/SB-CustomNanosuitSystem-Docs/blob/main/guides/cns-changelog.md) and the CNS download's `cns-upgrade.txt` when switching loaders. The tool does not change your loader, presets, or original outfit definitions.

On DNA the companion gets a stable ID of its own. Original variants come first and original controls are copied. The companion has its own saved values and favourites. A preset for the old Lua colour selection may need to be reselected and saved. Original mod files must remain installed. After an outfit update, scan and prepare that outfit again. Rebuild saved alone reuses cached artwork and cannot detect updated pixels behind an unchanged game path.

The legacy helper can follow some separately animated accessory components. The DNA version covers materials in the outfit definition. Independently spawned accessories may retain their original colours. A **Partial** label means that some inputs could not be converted. Complex shaders, empty slots and high material indices still need an in-game check.

## Removing colours and recovering files

Select the outfits and click **Uninstall selected** with Stellar Blade closed. Confirmation removes every saved colour version of the selection. Shared packages remain until the final removal. On DNA, the final removal deletes the two managed files and generated triplets after backup. If several original outfits changed, prepare those outfits again or remove the stale selections together. A saved-only entry can be removed even when the source has gone.

The default working folder is `%LOCALAPPDATA%\OutfitReversalPrepared`. Keep `Library` and its blobs to preserve saved colours. Allow disk space for builds, installers and backups. `InstallerBackups` holds previous files and the install journal. Keep backups outside the game. An interrupted or failed installation may require restoring files from that journal. Avoid deleting unrelated mods.

The generated DNA files live in `SB\Content\Paks\~mods\OutfitReversalPrepared`. The only active generated outfit list is `OutfitColours.dekcns.json`. Do not duplicate or edit it. If the installer reports a conflict, move your edited copy outside the game before retrying. **Open output** opens the staged installer assets. Keep `InstallPrepared.exe` next to its own `Assets` folder. This installer belongs to your mod list and may contain converted third-party assets. Share the preparer ZIP for other users.

## Troubleshooting

The bundled Python, image libraries, PowerShell and game mapping need no separate installation. The first new conversion uses an internet connection to obtain the pinned asset reader and required codecs. Other game builds may require a matching `.usmap` in Settings.

If a DNA entry is missing, verify that the plugin loaded in `SB\DNA\Saved\DNA.log`, then confirm the source outfit still works, rescan, and check the installation log. A warning about an unreadable unrelated package means its internal ID could not be checked. The installer still checks visible filename reservations, readable container IDs, checksums and complete generated triplets.

For support include the preparer and CNS versions, outfit, settings and relevant error text. Remove personal file paths from logs before sharing.

## Third-party notices

- CPython ships with `Runtime/Python/LICENSE.txt`.
- Pillow and NumPy licences are under `Runtime/Python/Lib/site-packages` in their respective distribution directories.
- PowerShell and .NET notices are in `Runtime/PowerShell/LICENSE.txt` and `ThirdPartyNotices.txt`.
- Serializer and packaging licences are in `assets/vendor` and `packaging`.
- See `runtime-provenance.json` and `DistributionManifest.json` for component sources and checksums. Asset reading uses [FModel](https://github.com/4sval/FModel) and [CUE4Parse](https://github.com/FabianFG/CUE4Parse).
