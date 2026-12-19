"""Export a narrowly scoped prepared install bundle as EXE plus Assets only."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil

ROOT = Path(__file__).resolve().parent
SCRIPTS = 'SB/Binaries/Win64/ue4ss/Mods/DekCNS/Scripts/'
REQUIRED = {SCRIPTS + name for name in ('main.lua', 'OutfitReversal/Init.lua', 'OutfitReversal/MetadataBridge.lua', 'OutfitReversal/Prepared.json')}
OPTIONAL = {SCRIPTS+'OutfitReversal/AccessoryLink.lua'}
PACKAGE = re.compile(r'^SB/Content/Paks/~mods/OutfitReversalPrepared/(OutfitReversalPrepared_[0-9]{1,10}_P)\.(pak|ucas|utoc)$')
DNA_PREFIX = 'SB/Content/Paks/~mods/OutfitReversalPrepared/'
DNA_PREPARED = DNA_PREFIX + 'Prepared.json'
DNA_COMPANION = DNA_PREFIX + 'OutfitColours.dekcns.json'
DNA_REQUIRED = {DNA_PREPARED, DNA_COMPANION}


def file_hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def dna_sources(data, metadata, companions, remove_all):
    """Only copy original outfit checksums and game-relative paths into the manifest."""
    ids, outfits = metadata.get('dnaIds'), metadata.get('outfits')
    if (metadata.get('schemaVersion') != 1 or not isinstance(ids, dict)
            or not isinstance(outfits, dict) or set(ids) != set(outfits)
            or bool(ids) == remove_all or not isinstance(companions, list)):
        raise ValueError('Invalid native outfit metadata')
    expected = set()
    for key, value in ids.items():
        if not key or value != 'OC_' + hashlib.sha256(key.encode('utf-8')).hexdigest()[:24]:
            raise ValueError('Invalid generated outfit ID')
        expected.add(value)
    if len(expected) != len(ids) or len(companions) != len(ids):
        raise ValueError('Generated outfit count mismatch')
    for row in companions:
        if (not isinstance(row, dict) or row.get('UniqueFitID') not in expected
                or not isinstance(row.get('OutfitDatas'), list) or not row['OutfitDatas']
                or not isinstance(row.get('OutfitNames'), list)
                or len(row['OutfitDatas']) != len(row['OutfitNames'])):
            raise ValueError('Invalid native outfit companion')
        expected.remove(row['UniqueFitID'])
    sources = data.get('dnaSources')
    if not isinstance(sources, list) or bool(sources) == remove_all:
        raise ValueError('Invalid native source list')
    mapping = metadata.get('dnaSourceMap')
    if not isinstance(mapping, dict) or set(mapping) != set(ids):
        raise ValueError('Missing source mapping for a prepared outfit')
    result, seen = [], set()
    for entry in sources:
        if not isinstance(entry, dict):
            raise ValueError('Invalid native source entry')
        name, digest = entry.get('relativePath'), entry.get('sha256')
        if (not isinstance(name, str) or not name.casefold().startswith('sb/content/paks/~mods/')
                or not name.casefold().endswith('.dekcns.json')
                or name.casefold().startswith(DNA_PREFIX.casefold())
                or re.search(r'[\\:\x00-\x1f]', name)
                or any(not part or part.endswith((' ', '.')) for part in name.split('/'))
                or name.casefold() in seen or not isinstance(digest, str)
                or not re.fullmatch('[0-9a-fA-F]{64}', digest)):
            raise ValueError('Invalid or duplicate native source path or SHA256')
        seen.add(name.casefold())
        result.append({'relativePath': name, 'sha256': digest.lower()})
    expected_sources = {row['relativePath']: row['sha256'] for row in result}
    actual_sources = {}
    for row in mapping.values():
        if (not isinstance(row, dict) or not isinstance(row.get('relativePath'), str)
                or not isinstance(row.get('sha256'), str)
                or expected_sources.get(row['relativePath']) != row['sha256'].lower()):
            raise ValueError('Prepared outfit sources differ from the installer manifest')
        actual_sources[row['relativePath']] = row['sha256'].lower()
    if actual_sources != expected_sources:
        raise ValueError('Unexpected source in native installer manifest')
    return result


def plain(path):
    path = Path(path)
    for item in (path, *path.parents):
        if item.is_symlink() or (item.exists() and getattr(item.stat(), 'st_file_attributes', 0) & 0x400):
            raise ValueError('Links and junctions are not supported')
    return path


def export_installer(preparedInstallDirectory, destination):
    source = plain(Path(preparedInstallDirectory).absolute()).resolve()
    destination = plain(Path(destination).absolute()).resolve()
    if destination.exists():
        raise FileExistsError('Destination already exists; choose a fresh export folder')
    if destination == source or destination.is_relative_to(source):
        raise ValueError('Export destination must be outside prepared inputs')
    data = json.loads(plain(source / 'InstallManifest.json').read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or type(data.get('schemaVersion')) is not int or data.get('schemaVersion') != 1 or not isinstance(data.get('files'), list):
        raise ValueError('Unsupported install manifest')
    if data.get('containerProfile')!='stellarblade-initial-single-export-v1':
        raise ValueError('Obsolete prepared container format. Prepare again before exporting.')
    mode = data.get('cnsMode', 'legacy')
    if mode not in ('dna', 'legacy', 'ue4ss', 'lua'):
        raise ValueError('Unsupported CNS mode')
    native = mode == 'dna'
    required = DNA_REQUIRED if native else REQUIRED
    allowed = DNA_REQUIRED if native else REQUIRED | OPTIONAL
    rows, seen, groups = [], set(), {}
    for row in data['files']:
        if not isinstance(row, dict):
            raise ValueError('Manifest file entries must be objects')
        relative, digest = row.get('relativePath'), row.get('sha256')
        if not isinstance(relative, str) or '\\' in relative or ':' in relative or relative.startswith('/') or any(part in ('', '.', '..') for part in relative.split('/')):
            raise ValueError('Manifest paths must be plain relative SB paths')
        if relative.casefold() in seen:
            raise ValueError('Duplicate install destination')
        seen.add(relative.casefold())
        match = PACKAGE.fullmatch(relative)
        if relative not in allowed and not match:
            raise ValueError('Install manifest contains an unsupported file')
        if not isinstance(digest, str) or not re.fullmatch('[0-9a-fA-F]{64}', digest):
            raise ValueError('Manifest SHA256 is invalid')
        path = plain(source / Path(*PurePosixPath(relative).parts)).resolve()
        if not path.is_relative_to(source) or not path.is_file():
            raise ValueError('Manifest source is missing or escapes prepared inputs')
        if file_hash(path) != digest.lower():
            raise ValueError('Prepared source SHA256 does not match the manifest')
        if match:
            groups.setdefault(match.group(1), set()).add(match.group(2))
        rows.append({'relativePath': relative, 'sha256': digest.lower()})
    remove_all = data.get('removeAllPrepared') is True
    if not required.issubset({row['relativePath'] for row in rows}):
        raise ValueError('Missing required CNS files for this installer mode')
    metadata = json.loads(plain(source/(DNA_PREPARED if native else SCRIPTS+'OutfitReversal/Prepared.json')).read_text(encoding='utf-8-sig'))
    if not isinstance(metadata, dict):
        raise ValueError('Missing prepared outfit metadata')
    if native:
        raw = plain(source/DNA_COMPANION).read_bytes()
        if metadata.get('dnaCompanionSha256') != hashlib.sha256(raw).hexdigest():
            raise ValueError('Native companion changed. Prepare outfits again before installing.')
        companions = json.loads(raw.decode('utf-8-sig'))
        sources = dna_sources(data, metadata, companions, remove_all)
    empty_removal = remove_all and metadata.get('schemaVersion') == 1 and metadata.get('outfits') == {} and not groups
    if (remove_all and not empty_removal) or (not groups and not empty_removal) or any(exts != {'pak', 'ucas', 'utoc'} for exts in groups.values()):
        raise ValueError('Prepared install requires complete package triplets or a validated empty uninstall')
    template = ROOT / 'InstallPrepared.exe'
    script = ROOT / 'Install-Prepared.ps1'
    if not template.is_file() or not script.is_file():
        raise FileNotFoundError('Installer template or script is missing')
    destination.mkdir(parents=True)
    try:
        assets = destination / 'Assets'; assets.mkdir()
        shutil.copyfile(template, destination / 'InstallPrepared.exe')
        shutil.copyfile(script, assets / script.name)
        # Never distribute the preparer's absolute game directory or extra fields.
        manifest = {'schemaVersion': 1, 'files': rows}
        manifest['containerProfile']=data['containerProfile']
        if native:
            manifest.update(cnsMode='dna', dnaSources=sources)
        if empty_removal:manifest['removeAllPrepared']=True
        original_cns = data.get('sourceCnsMainSha256')
        if not isinstance(original_cns, str) or not re.fullmatch('[0-9a-fA-F]{64}', original_cns):
            raise ValueError('Missing source CNS checksum; prepare again before exporting')
        manifest['sourceCnsMainSha256'] = original_cns.lower()
        (assets / 'InstallManifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        for row in rows:
            relative = Path(*PurePosixPath(row['relativePath']).parts)
            target = assets / relative; target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / relative, target)
            if file_hash(target) != row['sha256']:
                raise ValueError('Exported payload failed SHA256 verification')
    except BaseException:
        # Only the fresh directory created above is removed; source is untouched.
        shutil.rmtree(destination)
        raise
    return {'schemaVersion': 1, 'files': len(rows), 'layout': ['InstallPrepared.exe', 'Assets'], 'sourceFilesChanged': False}

