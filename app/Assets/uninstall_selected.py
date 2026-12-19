"""Remove selected generated choices, preserving shared assets and other policies."""
from contextlib import contextmanager
import copy
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid
import dependency_check
from preparation_status import checked_companion

SCRIPTS = 'SB/Binaries/Win64/ue4ss/Mods/DekCNS/Scripts/'
PREPARED = SCRIPTS+'OutfitReversal/Prepared.json'
DNA_PLUGIN = 'SB/DNA/Mods/DekCNS/DekCNS.dll'
PROFILE = 'stellarblade-initial-single-export-v1'
HERE = Path(__file__).resolve().parent


@contextmanager
def operation_lock(output):
    """OS lock is automatically released if this process exits unexpectedly."""
    path = Path(output)/'Operation.lock'
    with path.open('a+b') as handle:
        handle.seek(0)
        if not handle.read(1):
            handle.write(b'0');handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError('Another scan, preparation or uninstall is running. Wait for it to finish.') from error
        try:
            yield
        finally:
            if os.name == 'nt':
                handle.seek(0);msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, value):
    path = Path(path);path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
    os.replace(temporary, path)


def file_hash(path):
    digest = sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _report_process(result):
    # Redirected Windows consoles can have a narrower encoding than the
    # launcher's UTF-8 logs. A path in a diagnostic must not mask the outcome.
    message = result.stdout + result.stderr
    if sys.stdout is not None:
        encoding = getattr(sys.stdout, 'encoding', None) or 'utf-8'
        print(message.encode(encoding, 'backslashreplace').decode(encoding), flush=True)


def _sources(metadata):
    """Keep one read-only install check per source file, even for shared JSONs."""
    mapping = metadata.get('dnaSourceMap')
    if not isinstance(mapping, dict) or set(mapping) != set(metadata['outfits']):
        raise ValueError('Prepared CNS source records differ from the outfit list. Prepare again before removing any choices.')
    unique = {}
    for row in mapping.values():
        if not isinstance(row, dict) or not isinstance(row.get('relativePath'), str) or not isinstance(row.get('sha256'), str):
            raise ValueError('Invalid prepared CNS source record.')
        key = row['relativePath'].casefold()
        if unique.setdefault(key, row) != row:
            raise ValueError('Conflicting prepared CNS source records for one outfit file.')
    return list(unique.values())


def filter_bundle(source, destination, ids, source_cns=None):
    """Validate input and export filtered metadata with unchanged shared payloads."""
    sys.path.insert(0, str(HERE/'installer'))
    from export_installer import (export_installer, plain, REQUIRED, OPTIONAL, PACKAGE,
                                  DNA_REQUIRED, DNA_PREPARED, DNA_COMPANION)
    source = plain(Path(source).absolute()).resolve()
    manifest = read(plain(source/'InstallManifest.json'))
    if manifest.get('containerProfile') != PROFILE:
        raise ValueError('Prepare outfits again before uninstalling this older output.')
    dna = manifest.get('cnsMode') == 'dna'
    allowed = DNA_REQUIRED if dna else REQUIRED | OPTIONAL
    prepared_path = DNA_PREPARED if dna else PREPARED
    metadata = read(plain(source/prepared_path))
    if not isinstance(metadata, dict) or metadata.get('schemaVersion') != 1 or not isinstance(metadata.get('outfits'), dict):
        raise ValueError('Prepared outfit metadata is invalid; nothing was removed.')
    if dna:
        companion = checked_companion(metadata, plain(source/DNA_COMPANION).read_bytes())
        _sources(metadata)
        removed = {value for key, value in metadata['dnaIds'].items() if key in ids}
        companion = [row for row in companion if row['UniqueFitID'] not in removed]
        companion_bytes = (json.dumps(companion, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
        metadata['dnaCompanionSha256'] = sha256(companion_bytes).hexdigest()
    fields = ('outfits', 'dnaIds', 'dnaSourceMap') if dna else ('outfits',)
    for field in fields:
        metadata[field] = {key: value for key, value in metadata[field].items() if key not in ids}
    if dna:
        manifest['dnaSources'] = _sources(metadata)
    staging = destination.parent/(destination.name+'-payload')
    staging.mkdir(parents=True)
    rows = []
    for row in manifest['files']:
        relative = row['relativePath']
        if relative not in allowed and not PACKAGE.fullmatch(relative):
            raise ValueError('Unsupported uninstall payload path.')
        original = plain(source/relative)
        if file_hash(original) != row['sha256']:
            raise ValueError('Prepared payload changed. Prepare again before uninstalling.')
        if PACKAGE.fullmatch(relative) and not metadata['outfits']:
            continue
        target = staging/relative;target.parent.mkdir(parents=True, exist_ok=True)
        if relative == prepared_path:
            write(target, metadata)
        elif dna and relative == DNA_COMPANION:
            target.write_bytes(companion_bytes)
        else:
            shutil.copyfile(original, target)
        digest = file_hash(target)
        if relative not in (prepared_path, DNA_COMPANION) and digest != row['sha256']:
            raise ValueError('Copied payload changed during uninstall. Previous output kept.')
        rows.append(dict(relativePath=relative, sha256=digest))
    manifest['files'] = rows
    manifest['removeAllPrepared'] = not bool(metadata['outfits'])
    if source_cns is not None:
        manifest['sourceCnsMainSha256'] = source_cns
    write(staging/'InstallManifest.json', manifest)
    export_installer(staging, destination)
    return metadata


def installed_bundle(game, destination, mode=None):
    """Snapshot only this mod's helper files and owned package triplets."""
    sys.path.insert(0, str(HERE/'installer'))
    from export_installer import plain, PACKAGE, DNA_REQUIRED, DNA_PREPARED
    game = plain(Path(game).absolute()).resolve()
    dna = (mode or dependency_check.mode(game/'SB/Content/Paks')) == 'dna'
    if dna:
        live = plain(game/DNA_PLUGIN)
        paths = [game/name for name in sorted(DNA_REQUIRED)]
    else:
        from cns_compat import integrate_installed
        live = plain(game/(SCRIPTS+'main.lua'))
        integrate_installed(live.read_bytes())
        paths = [game/(SCRIPTS+name) for name in ('main.lua', 'OutfitReversal/Init.lua', 'OutfitReversal/MetadataBridge.lua', 'OutfitReversal/Prepared.json')]
        accessory = game/(SCRIPTS+'OutfitReversal/AccessoryLink.lua')
        if accessory.is_file():paths.append(accessory)
    rows = []
    packages = plain(game/'SB/Content/Paks/~mods/OutfitReversalPrepared')
    if packages.is_dir():
        paths += [path for path in packages.iterdir() if PACKAGE.fullmatch(path.relative_to(game).as_posix())]
    for path in paths:
        relative = path.relative_to(game).as_posix()
        target = destination/relative;target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(plain(path), target)
        rows.append(dict(relativePath=relative, sha256=file_hash(target)))
    metadata = read(destination/(DNA_PREPARED if dna else PREPARED))
    manifest = dict(schemaVersion=1, containerProfile=PROFILE, sourceCnsMainSha256=file_hash(live), files=rows)
    if dna:
        manifest.update(cnsMode='dna', dnaSources=_sources(metadata))
    write(destination/'InstallManifest.json', manifest)
    return metadata


def uninstall(settings, output, candidate, ids, records, issues, inventory_writer):
    """Stage first, then commit local changes with rollback if installation fails.

    Shared triplets remain byte-identical while any outfit still references them.
    The final removal clears the active metadata and backs up/removes owned triplets.
    """
    output = Path(output).resolve()
    ids = set(ids)
    if not ids:
        raise ValueError('Select at least one prepared outfit to uninstall.')
    known = set(candidate.state['outfits'])
    if not ids.issubset(known):
        raise ValueError('Some selected outfits have no saved preparation. Scan again before uninstalling.')
    run = output/'Runs'/('uninstall-'+uuid.uuid4().hex[:12]);run.mkdir(parents=True)
    delivery = output/'Install'
    source = delivery/'Assets'
    if not source.is_dir():
        raise ValueError('The previous installer output is missing. Prepare outfits again before uninstalling.')
    sys.path.insert(0, str(HERE/'installer'))
    from export_installer import plain, DNA_PREPARED, DNA_COMPANION
    game = plain(Path(settings['pakRoot']).absolute()).resolve().parents[2]
    mode = dependency_check.mode(settings['pakRoot'])
    dna = mode == 'dna'
    staged = read(plain(source/'InstallManifest.json'))
    if (staged.get('cnsMode') == 'dna') != dna:
        raise ValueError('The saved installer targets another CNS version. Rebuild your saved colours for the current CNS version before uninstalling.')
    installed_path = plain(game/(DNA_PREPARED if dna else PREPARED))
    has_metadata = plain(game/DNA_PREPARED).is_file()
    has_companion = plain(game/DNA_COMPANION).is_file()
    if not dna and (has_metadata or has_companion):
        raise ValueError('Installed colours belong to DNA. Install your rebuilt CNS 2.2 colours before using Uninstall selected.')
    if dna and has_metadata != has_companion:
        raise ValueError('Generated CNS files are incomplete. Check your companion and Prepared.json backups before uninstalling.')
    installed = read(installed_path) if installed_path.is_file() else {'outfits': {}}
    if not isinstance(installed, dict) or not isinstance(installed.get('outfits'), dict):
        raise ValueError('Installed colour records cannot be read. Check your backups before removing any choices.')
    game_changes = bool(ids.intersection(installed['outfits']))
    print('UNINSTALL: checking selected choices and staging backups.', flush=True)
    filter_bundle(source, run/'Install', ids)
    if game_changes:
        if dependency_check.require_mode(settings['pakRoot']) != mode:
            raise ValueError('CNS changed while uninstalling. Scan again.')
        installed_bundle(game, run/'InstalledBefore', mode)
        filter_bundle(run/'InstalledBefore', run/'GameInstall', ids)
    candidate.remove(ids)
    before = run/'LocalBefore';before.mkdir()
    # Exact local bytes for rollback; never collect unrelated files or assets.
    paths = [output/'Library/index.json', output/'Prepared.json', output/'inventory.json']
    saved = {}
    for path in paths:
        if path.is_file():
            backup = before/path.relative_to(output);backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, backup);saved[path] = backup
        else:
            saved[path] = None
    previous_state = copy.deepcopy(candidate.library.state)
    previous_digest = candidate.library._base_digest
    promoted = False;committed = False;result = None
    try:
        candidate.commit();committed = True
        delivery.rename(before/'Install')
        (run/'Install').rename(delivery);promoted = True
        write(output/'Prepared.json', candidate.prepared_manifest())
        if game_changes:
            print('UNINSTALL: removing selected colour choices from the game; keeping other installed choices unchanged.', flush=True)
            shell = settings.get('powershell') or str(HERE/'Runtime/PowerShell/pwsh.exe')
            # Use the same child-process setting as InstallPrepared.exe for
            # the bundled unsigned script. No persistent policy changes.
            result = subprocess.run([shell, '-NoProfile', '-ExecutionPolicy', 'Bypass',
                '-File', str(run/'GameInstall/Assets/Install-Prepared.ps1'),
                '-GameRoot', str(game), '-BackupRoot', str(output/'InstallerBackups')],
                capture_output=True, text=True, encoding='utf-8', errors='replace',
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if result.returncode:
                _report_process(result)
                raise ValueError('Uninstall did not complete. Previous preparations were restored; see the process log.')
    except BaseException:
        if promoted:
            delivery.rename(run/'FailedInstall')
        if (before/'Install').exists():
            (before/'Install').rename(delivery)
        if committed:
            for path, backup in saved.items():
                if backup is not None:
                    temporary = path.with_name(path.name+'.rollback.tmp');shutil.copyfile(backup, temporary);os.replace(temporary, path)
                elif path.is_file():
                    path.unlink()
            candidate.library.state = previous_state;candidate.library._base_digest = previous_digest
        raise
    if result is not None:
        _report_process(result)
        try:
            (run/'install.log').write_text(result.stdout+result.stderr, encoding='utf-8')
        except OSError:
            print('Uninstall completed; its diagnostic log could not be saved.', flush=True)
    # A failed UI refresh must not report a completed game transaction as failed.
    try:
        inventory_writer(settings, candidate, records, issues, output)
    except (OSError, ValueError) as error:
        print('Uninstall completed; scan again to refresh the outfit list: '+str(error), flush=True)
    return dict(success=True, uninstalledOutfits=sorted(ids), gameFilesModified=game_changes,
        preparedOutfits=len(candidate.prepared_manifest()['outfits']), installFolder=str(delivery))
