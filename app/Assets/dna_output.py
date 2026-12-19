"""Build the native companion and its source checks, outside the user's game."""
from hashlib import sha256
import json
from pathlib import Path

import dna_variants
from prepared_library import PREFIX, _references


def _encoded(value):
    return (json.dumps(value, indent=2, allow_nan=False, ensure_ascii=False)+'\n').encode('utf-8')


def plan(settings, records, prepared, job):
    rows, identifiers = dna_variants.build(records, prepared, settings.get('_occupied', ()))
    game = Path(settings['pakRoot']).resolve().parents[2]
    source_map = {}
    sources = {}
    for record in records:
        key = record['id']
        if key not in identifiers:
            continue
        path = Path(record['source'])
        name = path.relative_to(game).as_posix()
        source_map[key] = sources[name] = dict(relativePath=name, sha256=record['sourceHash'])
    # Keep the saved library loader-neutral. Create lightweight, separate
    # material instances for repeated positions in the native output alone.
    # All instances still share the same texture data.
    materials = {m['assetPath']: m for m in job['materials']}
    reverse = {value: key for key, value in identifiers.items()}
    aliases = {}
    holes = []
    for row in rows:
        key = reverse[row['UniqueFitID']]
        count = prepared['outfits'][key]['originalCount']
        for variant in row['OutfitDatas'][count:]:
            seen = set()
            paths = variant['Materials']
            if '' in paths and key not in holes:
                holes.append(key)
            for index, path in enumerate(paths):
                if not path:
                    # The CNS menu removes empty and duplicate strings BEFORE
                    # applying material indices. Each gap must occupy a unique
                    # string. UE resolves this to a class, which fails the
                    # MaterialInstance cast and leaves this exact slot alone.
                    paths[index] = "OutfitColoursSlot_%d'/Script/CoreUObject.Object'" % (index+1)
                    continue
                if path in seen and path in materials:
                    name = 'MI_RV_' + sha256((path + '\0' + str(index)).encode()).hexdigest()[:20]
                    alias = PREFIX + 'Materials/' + name + '.' + name
                    if alias in materials:
                        raise ValueError('Material slot alias collision: ' + alias)
                    aliases[alias] = dict(materials[path], assetName=name, assetPath=alias)
                    paths[index] = alias
                elif path in seen:
                    if not path.startswith('/') or "'" in path:
                        raise ValueError('Ambiguous repeated source material: '+key)
                    paths[index] = "OutfitColoursSlot_%d'%s'" % (index+1, path)
                seen.add(path)
            if len(set(paths)) != len(paths):
                raise ValueError('Ambiguous material slot positions: '+key)
    job['materials'].extend(aliases.values())
    available = {m['assetPath'] for group in ('textures','materials') for m in job[group]}
    missing = _references(rows) - available
    if missing:
        raise ValueError('A generated CNS reference is missing from the cook job: '+sorted(missing)[0])
    raw = _encoded(rows)
    metadata = dict(prepared, dnaIds=identifiers, dnaSourceMap=source_map,
                    dnaCompanionSha256=sha256(raw).hexdigest())
    return dict(raw=raw, metadata=_encoded(metadata), sources=list(sources.values()),
                aliases=len(aliases), holes=holes, assets={p.split('.')[0] for p in available})


def stage(settings, result, folder, plan):
    game = Path(settings['pakRoot']).resolve().parents[2]
    if set(result['packagedAssets']) != plan['assets']:
        raise ValueError('The packaged assets do not match the native outfit plan. No installer published.')
    for row in plan['sources']:
        source = game/row['relativePath']
        if sha256(source.read_bytes()).hexdigest() != row['sha256']:
            raise ValueError('Outfit changed during preparation. Scan and prepare again: '+source.name)
    folder.mkdir(parents=True, exist_ok=True)
    (folder/'Prepared.json').write_bytes(plan['metadata'])
    (folder/'OutfitColours.dekcns.json').write_bytes(plan['raw'])
    return dict(cnsMode='dna', dnaSources=plan['sources'])
