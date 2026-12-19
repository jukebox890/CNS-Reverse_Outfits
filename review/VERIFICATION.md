# Version 0.5.1 verification

## Offline results for this update

- The release scan recognised CNS 3.1.0 and the optional UE4SS 4.0.0 DLL on Stellar Blade build 26123051. The loader log identified revision 9a61a393. All 120 original outfits scanned, 60 saved entries matched and five of those entries had existing partial conversions. All 244 Io Store headers were readable without duplicate container IDs.
- The seven cases below used one saved outfit with three original choices and three converted choices. Each case passed rebuild, installer preflight, installation, rescan, removal and a second rescan in a disposable game folder. Hashes of the source definitions, UE4SS files and DNA inputs were unchanged. The Lua installer updates the supported DekCNS scripts.
- The older loader came from the SB 1.3 reference archive. The newer test used copies of the installed loader files. Its clean layout used enabled.txt files. Its upgrade layout also included the older mods.txt and FText_Constructor.lua. The CNS 2.2 tests used a recognised integration script with placeholder LogicMods packages. Neither UE4SS binary was executed by the tests.

| CNS | No UE4SS | SB 1.3 | 4.0.0 clean | 4.0.0 upgraded |
| --- | --- | --- | --- | --- |
| 3.1.0 DNA | Pass | Pass | Pass | Pass |
| 2.2 Lua | Requires UE4SS | Pass | Pass | Pass |

- A fresh black conversion retained the three original choices and added three black choices. Alpha was identical for each pair of input and output PNGs. The same rebuild, install and removal checks passed with the black version for both UE4SS releases on each CNS path. The prepared metadata matched across the four cases.
- Both tested UE4SS binaries include declarations for direct and two-step timers. The 15 simulated accessory scenarios passed under each of Lua 5.4 and LuaJIT 2.1. Tests include failed and delayed callbacks, cancelled selections and disabled APIs. Loaded game objects and native scheduling remain untested.
- Offline dependency tests cover mixed or missing files, old logs, disabled helpers, optional UE4SS and dual CNS conflicts. The UI was checked for matching download links, stale installers and conflict warnings. The installer passed 19 cases on each of Windows PowerShell 5.1 and PowerShell 7. The scan robustness, colour, removal and variant tests passed.
- The archive audit covered 1,817 files and 533 bytecode members with no findings. It checks paths, provenance and privacy. It cannot certify malware safety or predict a third-party scanner's verdict.

## Earlier 0.5.0 baseline

- The migration test used a copy of the saved index. All 60 matching outfits retained their colour settings. The companion list contained 100 original choices and 108 conversions. All 1,049 packaged assets were referenced directly or through generated materials. The triplet contained only the generated namespace. Package verification checked binary structure, package sizes and asset paths.
- A separate three-variant outfit was prepared in Reverse, Black and White with saved versions enabled. After a rebuild, installation and rescan there were three original and nine converted choices. All three black textures retained exact alpha values in the baked PNGs and showed 55 neutral levels. The source definitions stayed unchanged.
## In-game checks still needed

1. On CNS 3.1.0, equip the original and the **[Colours]** companion. Check every source index and switch between Black, White and Reverse, then return to the original. Repeat after loading a preset and restarting.
2. Check skin, transparency, tint, metallic details, retained reds and golds, shape controls and hidden sections. Verify that controls point at the intended slots on outfits with repeated materials or gaps. In particular, test outfits with more than nine slots. The native plugin's full material capacity has not been established in gameplay.
3. Check animated accessories separately. Only the legacy integration includes attachment discovery. The native path may leave independently spawned accessories unchanged.
4. Repeat with each UE4SS version separately and with a supported CNS 2.2 setup. Check removal with the game closed.

No live game session, public upload, or real installation was performed as part of these tests.
