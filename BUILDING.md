# Build and test 0.5.1

Use Windows x64 with the .NET Framework 4.x C# compiler, available in the standard Framework or Framework64 directory. Extract the source archive, open PowerShell in its root and run these commands.

```powershell
.\Verify-Source.ps1
.\Build.ps1
```

This offline build compiles both launchers in `build`, embeds the supplied icon and copies the source scripts. To assemble the complete application, supply the matching 0.5.1 player ZIP as the dependency bundle.

```powershell
.\Build.ps1 -DistributionArchive ..\CNS-Reverse-Outfits-0.5.1.zip -OutputName runnable
```

The script verifies the archive checksum and each matching source file, extracts the dependencies, replaces both executables with the new builds and updates the distribution checksums. The proprietary mapping, neutral binary templates, Python, PowerShell and third-party executable dependencies come from that archive. The build always needs a new output directory.

## Checks

Use the default `build` folder for the installer checks. The following commands use the bundled Python interpreter in the runnable build.

```powershell
$python = ".\runnable\Assets\Runtime\Python\python.exe"
& $python -B .\review\Test-Loaders.py
& $python -B .\review\Test-UE4SS.py
& $python -B .\review\Test-Colours.py
& $python -B .\review\Test-Variants.py
& $python -B .\review\Test-ScanRobustness.py --app .\runnable
& $python -B .\review\Test-Installer.py powershell.exe
& $python -B .\review\Test-Installer.py .\runnable\Assets\Runtime\PowerShell\pwsh.exe
$env:PATH = (Resolve-Path .\runnable\Assets\Runtime\PowerShell).Path + ";" + $env:PATH
& $python -B .\review\Test-Removal.py
```

For the separate timer tests run either Lua 5.4 or LuaJIT 2.1 on `review/Test-Timers.lua` from the source root. Alternatively use `python -B review/Test-Timers.py` with the optional lupa package to exercise both engines. These tests simulate UE4SS callbacks.

The installer tests create mock game folders and run installation and rollback there. The optional `Test-ExecutionPolicy.py --app .\runnable` checks child process behaviour on systems without administrator-enforced PowerShell policies. The launcher passes policy options only to its child process. It leaves saved Windows policy settings intact.

The review folder includes a Windows PowerShell assembly inspection script. Compiler and build environment differences can change executable hashes. The release manifest refers to the distributed files.
