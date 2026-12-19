"""Build separate, self-contained CNS 3.1 outfits without editing any sources.

The original selections stay first. Each history frame adds only the variants it
actually prepared. This module has no game access and emits no runtime hooks.
"""
from copy import deepcopy
from hashlib import sha256
import json
import math


_CONTROLS = ('ShapeKeys', 'MaterialToggles', 'ScalarControls', 'VectorControls', 'TextureOptions')


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and '\0' not in value


def _number(value):
    return type(value) in (float, int) and -3.4028235e38 <= value <= 3.4028235e38 and math.isfinite(value)


def _array(value, name):
    if not isinstance(value, list):
        raise ValueError(name + ' must be an array')
    return value


def _strings(value, name):
    if any(not isinstance(item, str) or '\0' in item for item in _array(value, name)):
        raise ValueError(name + ' entries must be strings')
    return value


def _controls(row, record):
    if 'UserConfigs' not in row:
        return
    config = row['UserConfigs']
    if isinstance(config, str):
        # CNS looks up inheritance inside the same file. The original owner
        # cannot be referenced from the generated companion file.
        config = row['UserConfigs'] = deepcopy(record.get('resolvedConfigs'))
        if not isinstance(config, dict):
            raise ValueError('Unresolved same-file UserConfigs reference')
    if not isinstance(config, dict):
        raise ValueError('UserConfigs must be an object or a same-file reference')
    for key in _CONTROLS:
        # Empty Lua tables can have been serialized as {} in older outfits.
        if config.get(key) == {}:
            config[key] = []
        items = _array(config.setdefault(key, []), key)
        if any(not isinstance(item, dict) for item in items):
            raise ValueError(key + ' entries must be objects')
    for control in config['TextureOptions']:
        names = _strings(control.get('OptionNames'), 'OptionNames')
        textures = _strings(control.get('Textures'), 'Textures')
        if not textures or len(names) != len(textures):
            raise ValueError('OptionNames and Textures must have equal, nonzero lengths')
        default = control.get('Value', 0)
        if type(default) is not int or not 0 <= default < len(textures):
            raise ValueError('TextureOptions default index out of range')


def _key(p, *, with_value=False):
    if not isinstance(p, dict):
        raise ValueError('Parameter must be an object')
    slot, layer = p.get('MaterialIndex', 0), p.get('LayerIndex', -1)
    association = p.get('Association', 'Global')
    name, kind = p.get('ParamName'), p.get('ParamType')
    if (type(slot) is not int or not 0 <= slot < 256 or type(layer) is not int or layer < -1
            or association not in ('Global', 'Layer', 'Blend') or not _text(name)
            or kind not in ('Scalar', 'Vector', 'Texture')):
        raise ValueError('Invalid material parameter key')
    if with_value:
        value = p.get('Value')
        if kind == 'Scalar':
            valid = _number(value)
        elif kind == 'Texture':
            valid = _text(value)
        else:
            valid = isinstance(value, list) and len(value) in (3, 4) and all(map(_number, value))
        if not valid:
            raise ValueError('Invalid ' + kind + ' value for ' + name)
    return slot, association, layer, name, kind


def _sources(row):
    variants = _array(row.get('OutfitDatas', []), 'OutfitDatas')
    if not variants:
        paths = _strings(row.get('OutfitPaths'), 'OutfitPaths')
        variants = [dict(Mesh=mesh, Materials=[], Parameters=[],
                         PonyPhysics=row.get('PonyPhysics', ''), HiddenMats=deepcopy(row.get('HiddenMats', [])))
                    for mesh in paths]
    if not variants:
        raise ValueError('No source meshes')
    for source in variants:
        if not isinstance(source, dict) or not _text(source.get('Mesh')):
            raise ValueError('Invalid source mesh')
        _strings(source.setdefault('Materials', []), 'Materials')
        for parameter in _array(source.setdefault('Parameters', []), 'Parameters'):
            _key(parameter, with_value=True)
        if any(type(slot) is not int or slot < 0 for slot in _array(source.get('HiddenMats', []), 'HiddenMats')):
            raise ValueError('Invalid hidden material index')
    return variants


def _converted(source, spec):
    materials = _strings(spec.get('materials'), 'Prepared materials')
    if len(materials) > 256:
        raise ValueError('Prepared materials exceed the 256-slot limit')
    remove = {_key(p) for p in _array(spec.get('replacedParameters', []), 'Replaced parameters')}
    additions = _array(spec.get('parameters', []), 'Prepared parameters')
    updates = {_key(p, with_value=True) for p in additions}
    if len(updates) != len(additions):
        raise ValueError('Duplicate prepared parameter')
    remove.update(updates)
    kept = [p for p in source['Parameters'] if _key(p) not in remove]
    # This limit belongs to the preparation strategy. Never truncate an
    # author's original list, including in an unsupported source variant.
    if len(kept) + len(additions) > 10:
        raise ValueError('Merged parameters exceed the preparer limit of 10')
    # Keep every position. dna_output plans distinct cook paths for repeats
    # and preserves gaps before CNS filters the material array.
    return deepcopy(dict(source, Materials=materials, Parameters=kept + additions))


def _companion(record, item, generated_id):
    row = deepcopy(record.get('original'))
    if (not isinstance(row, dict) or row.get('UniqueFitID') != record['id']
            or row.get('FitMeshType', '') not in ('', 'Body')
            or str(row.get('CharacterID', 'EVE')).upper() != 'EVE'):
        raise ValueError('Expected the matching EVE body outfit')
    row['UniqueFitID'] = generated_id
    title = row.get('DisplayName')
    row['DisplayName'] = (title if _text(title) else record['id']) + ' [Colours]'
    _controls(row, record)
    sources = _sources(row)
    count = len(sources)
    labels = _array(row.get('OutfitNames', []), 'OutfitNames')
    names = [labels[i] if i < len(labels) and _text(labels[i]) else
             ('Original' if count == 1 else 'Variant ' + str(i + 1)) for i in range(count)]
    variants = list(sources)
    if not isinstance(item, dict):
        raise ValueError('Expected a prepared outfit')
    groups = _array(item.get('previousVersions', []), 'Previous versions') + [item]
    for version, group in enumerate(groups, 1):
        if (not isinstance(group, dict) or type(group.get('originalCount')) is not int
                or group['originalCount'] != count or len(_array(group.get('variants'), 'Variants')) != count):
            raise ValueError('Source variant count changed')
        before = len(variants)
        for index, (source, spec) in enumerate(zip(sources, group['variants'])):
            if not isinstance(spec, dict) or spec.get('mesh') != source['Mesh']:
                raise ValueError('Source mesh changed at variant ' + str(index + 1))
            if type(spec.get('supported', True)) is not bool or type(spec.get('partial', False)) is not bool:
                raise ValueError('Expected boolean supported and partial flags')
            if not spec.get('supported', True):
                continue
            mode = spec.get('mode', 'reverse')
            if mode not in ('reverse', 'white', 'black'):
                raise ValueError('Unknown prepared colour mode')
            suffix = {'white':'White','black':'Black','reverse':'Reversed'}[mode]
            if len(groups) > 1:
                suffix += ' ' + str(version)
            if spec.get('partial'):
                suffix += ' / Partial'
            names.append(suffix if count == 1 else names[index] + ' / ' + suffix)
            variants.append(_converted(source, spec))
        if len(variants) == before:
            raise ValueError('No supported variants in colour version ' + str(version))
    row['OutfitDatas'], row['OutfitNames'] = variants, names
    return row


def build(records, prepared, occupied=()):
    """Return companion rows and the exact original ID to companion ID map.

    The caller excludes any previously managed file from the input inventory.
    Refuse ambiguous, missing or stale outfits before staging a new installation.
    """
    if (not isinstance(prepared, dict) or type(prepared.get('schemaVersion')) is not int
            or prepared['schemaVersion'] != 1 or not isinstance(prepared.get('outfits'), dict)):
        raise ValueError('Invalid prepared manifest')
    outfits = prepared['outfits']
    if not outfits:
        return [], {}
    if not all(map(_text, outfits)):
        raise ValueError('Invalid prepared outfit ID')
    by_id, ids, rows = {}, {}, []
    used = {value.casefold() for value in occupied if _text(value)}
    for record in records:
        key = record['id'].casefold()
        by_id.setdefault(key, []).append(record)
        used.add(key)
    for fit_id in sorted(outfits, key=str.casefold):
        matches = by_id.get(fit_id.casefold(), [])
        if len(matches) != 1 or matches[0]['id'] != fit_id or matches[0].get('duplicate'):
            raise ValueError('Missing or ambiguous source outfit: ' + fit_id)
        generated = 'OC_' + sha256(fit_id.encode('utf-8')).hexdigest()[:24]
        if generated.casefold() in used:
            raise ValueError('Companion ID is already in use: ' + generated)
        try:
            row = _companion(matches[0], outfits[fit_id], generated)
            # Include unknown author fields in strict JSON and UTF-8 validation.
            json.dumps(row, ensure_ascii=False, allow_nan=False).encode('utf-8')
        except (ValueError, TypeError) as error:
            raise ValueError('Cannot build CNS companion for ' + fit_id + ': ' + str(error)) from error
        rows.append(row)
        ids[fit_id] = generated
        used.add(generated.casefold())
    return rows, ids
