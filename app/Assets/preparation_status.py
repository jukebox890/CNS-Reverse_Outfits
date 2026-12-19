"""Small saved-policy summaries. Scans never decode images to build these."""
import json
from hashlib import sha256
from pathlib import Path
import re

import dependency_check


def checked_companion(metadata, raw):
    """A managed file must contain one generated row per source, with no extras."""
    if metadata.get('dnaCompanionSha256') != sha256(raw).hexdigest():
        raise ValueError('The generated CNS companion file has changed. Check your edits before removing any choices.')
    companion = json.loads(raw.decode('utf-8-sig'))
    ids = metadata.get('dnaIds')
    if (not isinstance(ids, dict) or set(ids) != set(metadata['outfits'])
            or any(not key or value != 'OC_' + sha256(key.encode('utf-8')).hexdigest()[:24]
                   for key, value in ids.items())
            or len({value.casefold() for value in ids.values()}) != len(ids)
            or not isinstance(companion, list) or len(companion) != len(ids)
            or any(not isinstance(row, dict) or not isinstance(row.get('UniqueFitID'), str)
                   for row in companion)
            or {row['UniqueFitID'] for row in companion} != set(ids.values())):
        raise ValueError('Generated CNS outfit entries differ from the prepared records. Check the companion file before removing anything.')
    return companion


def policy_text(options,variant):
    mode={'white':'White','black':'Black'}.get(variant.get('mode',options.get('mode')),'Reverse')
    if not options:return mode+' · Settings unknown'
    skin=str(options.get('skinStrength',50)) if options.get('protectSkin',True) else 'off'
    red=str(options.get('redStrength',50)) if options.get('retainRed',False) else 'off'
    gold=str(options.get('goldStrength',50)) if options.get('retainGold',False) else 'off'
    parts=[mode,'Skin '+skin,'Red '+red,'Gold '+gold]
    if mode=='Reverse':parts+=['Lightness '+('on' if options.get('invertLightness',False) else 'off'),
                               'Red/blue '+('on' if options.get('redBlueSwap',False) else 'off')]
    return ' · '.join(parts)

def installed_outfits(pak_root):
    """Report only matching loader metadata backed by managed package files."""
    try:
        root = Path(pak_root).resolve()
        packages = root/'~mods/OutfitReversalPrepared'
        if not any(re.fullmatch(r'OutfitReversalPrepared_[0-9]{1,10}_P', t.stem, re.I)
                   and all(p.is_file() and p.stat().st_size for p in (t, t.with_suffix('.pak'), t.with_suffix('.ucas')))
                   for t in packages.glob('*.utoc')):
            return {}
        dna = dependency_check.mode(root) == 'dna'
        meta = packages/'Prepared.json'
        companion = packages/'OutfitColours.dekcns.json'
        if not dna:
            # A dormant Lua helper may survive the migration. Its metadata
            # describes a different triplet from the installed DNA pair.
            if meta.exists() or companion.exists():
                return {}
            meta = root.parents[1]/'Binaries/Win64/ue4ss/Mods/DekCNS/Scripts/OutfitReversal/Prepared.json'
        metadata = json.loads(meta.read_text(encoding='utf-8-sig'))
        if not isinstance(metadata, dict) or metadata.get('schemaVersion') != 1 or not isinstance(metadata.get('outfits'), dict):
            return {}
        if dna:
            checked_companion(metadata, companion.read_bytes())
        return metadata['outfits']
    except (OSError, ValueError, TypeError, RecursionError):
        return {}

def describe(entry,installed):
    from prepared_library import prepared_value
    versions=entry.get('history',[])+[entry]
    lines=[];summaries=[];partial=False
    for number,frame in enumerate(versions,1):
        options=frame.get('variantOptions',[])
        for i,variant in enumerate(frame['prepared']['variants']):
            if not variant.get('supported',True):continue
            text=policy_text(options[i] if i<len(options) else frame.get('options',{}),variant)
            summaries.append(text);partial|=bool(variant.get('partial'))
            label=('Colour version '+str(number)+' / ' if len(versions)>1 else '')+'Variant '+str(i+1)
            lines.append(label+': '+text+(' · Source texture/tint reset' if variant.get('maximumSkinResetParameters') else '')+(' · Partial' if variant.get('partial') else ''))
    status='Installed' if installed==prepared_value(entry) else 'Prepared (not installed)'
    unique=list(dict.fromkeys(summaries))
    summary=(unique[0] if len(unique)==1 else 'Mixed settings ('+str(len(unique))+')') if unique else 'Settings unknown'
    if len(versions)>1:
        summary=str(len(versions))+' colour versions '+('installed' if status=='Installed' else 'prepared (not installed)')
        if partial:summary+=' · Partial'
        return {'installed':status=='Installed','preparationSummary':summary,
                'preparationDetails':status+'\n'+'\n'.join(lines)}
    if partial:summary+=' · Partial'
    return {'installed':status=='Installed','preparationSummary':status+' · '+summary,
            'preparationDetails':status+'\n'+'\n'.join(lines)}
