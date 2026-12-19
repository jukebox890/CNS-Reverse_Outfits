"""Bounded, offline dependency advice. Never downloads, loads DLLs or edits a game."""
from hashlib import sha256
from pathlib import Path
import re
import struct
from time import perf_counter

CNS_URL = 'https://www.nexusmods.com/stellarblade/mods/1496'
UE4SS_URL = 'https://www.nexusmods.com/stellarblade/mods/2952'
UE4SS_4_URL = 'https://www.nexusmods.com/stellarblade/mods/4200'
# Official SB UE4SS 1.3 release, independently checked against archive SHA256
# 1001bfb90dc16a76f585616a1105657c7fdbc48bb749d26c3262a30c61de83eb.
# Its own runtime log says 3.0.1 Beta: that label is NOT its distribution version.
UE4SS_13 = {
    'ue4ss/UE4SS.dll': 'e0cc51ce5b47d5be82194510b0b4b4054dd15ce0322a983655a022f92d27dabe',
    'dwmapi.dll': 'a30732477f2d7134b712aa1d295ebdf2f1b5a9dd46a10b6ce494819cba1774fa',
    'ue4ss/Mods/BPModLoaderMod/Scripts/main.lua': '943d3ea59345ab804ac46c38573ce20b1bb1e53f851800db2a0fead3edb03ee3',
    'ue4ss/Mods/BPML_GenericFunctions/Scripts/main.lua': 'df87c361cdfc231ac8017ff9b930c323fac09f436ca4c41d48e952ff4b38d38f',
    'ue4ss/UE4SS_Signatures/FText_Constructor.lua': '141a03057e16408a520356a58052dfccca7f5a0ba371925b12208e75235f92f7',
    'ue4ss/UE4SS_Signatures/GNatives.lua': 'ed21e5e915b9d1178a51fc6b2ac3c8200e753b48462fc0ae95d92080d146b780',
    'ue4ss/UE4SS_Signatures/GUObjectArray.lua': 'a4f5c306033b98151ea8c7af1f2ae276c517c18270fd6e5b9399c544f10f0cac',
}
# Observed together on SB build 26123051 with UE4SS v4.0.0 #9a61a393.
# These identify the tested files, not all compatible builds or their provenance.
UE4SS_4 = {
    'ue4ss/UE4SS.dll': '791a90ea71c6ffb3743d34f8c1afb239c201984de177286b25ba853e5a1e876b',
    'dwmapi.dll': '21fafb3e49958e2b16721d57d5c1af3efcaaae6d91a430bb6124a67e80f5fb42',
    'ue4ss/Mods/BPModLoaderMod/Scripts/main.lua': '40d02e6ca9441913b6be5f3c9b78c10af5769ba62f35d77f76e8c1e56e77ebd7',
    'ue4ss/Mods/BPML_GenericFunctions/Scripts/main.lua': 'df87c361cdfc231ac8017ff9b930c323fac09f436ca4c41d48e952ff4b38d38f',
    'ue4ss/UE4SS_Signatures/GNatives.lua': '9b23d6d1c5fd5bcc9bfdaf38b1a401be287b39bef215ea86c5d30ab58bf41c59',
    'ue4ss/UE4SS_Signatures/GUObjectArray.lua': '6155f940518a19aeb3633a20a1449fdf54bdbe5c7bbcc6335af2ac173d200a51',
}
LOADER_DLL = 'ue4ss/UE4SS.dll'


def _read(path, limit):
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('File exceeds quick-check limit')
    return raw


def _row(name, state, version, message, url):
    return dict(name=name, state=state, version=version, message=message, url=url)


DNA_PLUGIN = Path('DNA/Mods/DekCNS')
DNA_REQUIRED = (
    DNA_PLUGIN/'DekCNS.dll',
    Path('Binaries/Win64/version.dll'),
    Path('DNA/DNA.dll'),
    *(DNA_PLUGIN/('DekCNS_P' + ext) for ext in ('.pak', '.utoc', '.ucas')),
)
LUA_MAIN = Path('Binaries/Win64/ue4ss/Mods/DekCNS/Scripts/main.lua')


def mode(pak_root):
    """Only a DekCNS plugin folder signals DNA CNS. Other DNA mods may coexist."""
    sb = Path(pak_root).resolve().parents[1]
    return 'dna' if (sb/DNA_PLUGIN).exists() else 'lua'


def _plugin_version(path):
    # Inspect the fixed part of the Windows VERSIONINFO resource as bytes.
    # Never execute the plugin. An unfamiliar layout is only a warning.
    raw = _read(path, 16 * 1024 * 1024)
    if not raw.startswith(b'MZ'):
        return None
    marker = 'VS_VERSION_INFO\0'.encode('utf-16le')
    offset = raw.find(marker)
    if offset < 6:
        return None
    fixed = (offset + len(marker) + 3) & ~3
    if fixed + 52 > len(raw) or raw[fixed:fixed+4] != b'\xbd\x04\xef\xfe':
        return None
    minor, major, revision, patch = struct.unpack_from('<4H', raw, fixed + 8)
    return f'{major}.{minor}.{patch}' + (f'.{revision}' if revision else '')


def _enabled(mods, name):
    if (mods/name/'enabled.txt').is_file():
        return True
    path = mods/'mods.txt'
    if not path.is_file():
        return False
    raw = _read(path, 2 * 1024 * 1024)
    encoding = 'utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
    return bool(re.search(r'^\s*'+re.escape(name)+r'\s*:\s*1\b', raw.decode(encoding, 'replace'), re.I | re.M))


def _legacy_enabled(sb):
    return (sb/LUA_MAIN).is_file() and _enabled(sb/'Binaries/Win64/ue4ss/Mods', 'DekCNS')


def _dna(paks):
    sb = paks.parents[1]
    missing = [str(file) for file in DNA_REQUIRED
               if not (sb/file).is_file() or not (sb/file).stat().st_size]
    if missing:
        return _row('CNS', 'incomplete', None, 'Incomplete DNA installation. Restore the complete CNS 3.1 download. Missing or empty files under SB: '+', '.join(missing), CNS_URL)
    if _legacy_enabled(sb):
        return _row('CNS', 'conflict', None, 'Both versions of CNS are enabled. Disable only the legacy DekCNS mod in UE4SS before using DNA. Follow cns-upgrade.txt. Other UE4SS mods can stay enabled.', CNS_URL)
    try:
        version = _plugin_version(sb/DNA_PLUGIN/'DekCNS.dll')
    except (OSError, ValueError):
        version = None
    if (paks/'LogicMods/DekCNS_P.pak').is_file():
        return _row('CNS', 'leftover', version, 'The old LogicMods/DekCNS_P package is still present. Follow cns-upgrade.txt to avoid loading two CNS menus.', CNS_URL)
    if not version or not version.startswith('3.1.'):
        return _row('CNS', 'unverified', version, 'DNA CNS detected (version '+(version or 'unknown')+'). This preparer targets 3.1.x. Check compatibility before installing.', CNS_URL)
    return _row('CNS', 'ok', version, 'CNS '+version+' (DNA) found. Select the separate [Colours] entry in CNS and use its variant arrows. No Lua helper is needed.', CNS_URL)


def require_mode(pak_root):
    paks = Path(pak_root).resolve()
    selected = mode(paks)
    if selected == 'dna':
        try:
            row = _dna(paks)
        except (OSError, ValueError) as error:
            raise ValueError('Could not inspect DNA or the UE4SS mod list. Check file access and rescan.') from error
        if row['state'] in ('incomplete', 'conflict'):
            raise ValueError(row['message'])
    elif not (paks.parents[1]/LUA_MAIN).is_file():
        raise ValueError('No CNS installation was found. Install CNS 3.1 (DNA) or a supported CNS 2.2 (UE4SS) build and rescan.')
    return selected


def _fingerprint(path):
    return sha256(_read(path, 64*1024*1024)).hexdigest()


def _loader_profile(binary):
    # Neither a stale log nor a leftover 1.3 signature identifies the active DLL.
    digest = _fingerprint(binary/LOADER_DLL)
    for version, files, url in [('SB 1.3', UE4SS_13, UE4SS_URL), ('4.0.0', UE4SS_4, UE4SS_4_URL)]:
        if digest == files[LOADER_DLL]:
            return version, files, url
    return None, None, UE4SS_4_URL


def _ue4ss(binary):
    if not (binary/LOADER_DLL).is_file():
        return _row('UE4SS', 'missing', None, 'CNS 2.2 needs one Stellar Blade UE4SS installation. Choose SB 1.3 or 4.0.0 for your game build.', UE4SS_4_URL)
    version, files, url = _loader_profile(binary)
    if not version:
        return _row('UE4SS', 'unverified', None, 'UE4SS was found. Its DLL differs from the checked SB 1.3 and 4.0.0 builds. Check the release for your game build.', url)
    prefix = 'UE4SS '+version+' '
    for relative, expected in files.items():
        if relative == LOADER_DLL:
            continue
        path = binary/relative
        if not path.is_file():
            return _row('UE4SS', 'incomplete', version, prefix+'is missing '+relative+'. Restore the matching Stellar Blade package.', url)
        if _fingerprint(path) != expected:
            return _row('UE4SS', 'unverified', version, prefix+'has a different '+relative+'. Check for a custom file or a mix of releases.', url)
    mods = binary/'ue4ss/Mods'
    for name in ('BPML_GenericFunctions', 'BPModLoaderMod'):
        if not _enabled(mods, name):
            return _row('UE4SS', 'incomplete', version, prefix+'found. Check that '+name+' is enabled for CNS 2.2.', url)
    return _row('UE4SS', 'ok', version, prefix+'matches the checked Stellar Blade files.', url)


def _cns(binary, paks, containers):
    main = binary/'ue4ss/Mods/DekCNS/Scripts/main.lua'
    if not main.is_file():
        return _row('CNS', 'missing', None, 'Install CNS 3.1 (DNA) or CNS 2.2 (UE4SS) before preparing outfits.', CNS_URL)
    text = _read(main, 2*1024*1024).decode('utf-8-sig')
    # Only the source's assignment counts, not a URL, comment or runtime log.
    match = re.search(r'^\s*(?:local\s+)?CNS_Version\s*=\s*[\'"]([0-9]+(?:\.[0-9]+){1,3})([^\'"\r\n]*)[\'"]', text, re.M)
    version = match.group(1) if match else None
    candidates = [paks/'LogicMods/DekCNS_P.utoc']
    candidates.extend(Path(row['path']) for row in containers if Path(row.get('path', '')).stem.lower() == 'dekcns_p')
    package = any(all(path.with_suffix(ext).is_file() for ext in ('.pak', '.utoc', '.ucas')) for path in candidates)
    if not package:
        return _row('CNS', 'incomplete', version, 'CNS helper found, but its complete DekCNS_P package was not found. Install the complete Custom Nanosuit System download.', CNS_URL)
    if not match:
        return _row('CNS', 'unverified', None, 'Legacy CNS found. Check that the script is from a supported 2.2 installation.', CNS_URL)
    if match.group(2).strip() or tuple(map(int, version.split('.'))) < (2, 2):
        return _row('CNS', 'update', version, 'Use a supported CNS 2.2 build or upgrade to CNS 3.1 (DNA) before preparing outfits.', CNS_URL)
    return _row('CNS', 'ok', version, 'Custom Nanosuit System '+version+' found. Script compatibility is checked separately when preparing.', CNS_URL)


def check(pak_root, containers=()):
    started = perf_counter()
    paks = Path(pak_root).resolve()
    binary = paks.parents[1]/'Binaries/Win64'
    rows = []
    selected = mode(paks)
    checks = [('CNS', lambda: _dna(paks), CNS_URL)] if selected == 'dna' else [
        ('CNS', lambda: _cns(binary, paks, containers), CNS_URL),
        ('UE4SS', lambda: _ue4ss(binary), UE4SS_URL),
    ]
    for name, inspect, url in checks:
        try:
            rows.append(inspect())
        except (OSError, ValueError, UnicodeError):
            rows.append(_row(name, 'unverified', None, name+' could not be checked quickly. Verify its installation using the linked mod page.', url))
    result = dict(mode=selected, items=rows, offline=True)
    # Optional diagnostic only. A missing or unreadable UE4SS must never prevent DNA use.
    if selected == 'dna':
        try:
            if (binary/LOADER_DLL).is_file():
                result['companionUE4SS'] = _loader_profile(binary)[0] or 'unrecognized'
        except (OSError, ValueError):
            result['companionUE4SS'] = 'unverified'
    result['elapsedMs'] = round((perf_counter()-started)*1000, 2)
    return result
