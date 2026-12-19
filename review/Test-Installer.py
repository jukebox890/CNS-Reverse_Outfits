"""Fixture-only tests of the 0.5.1 installer on Windows PowerShell and pwsh."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
INSTALLER = HERE.parent / 'app/Assets/installer'
sys.path.insert(0, str(INSTALLER))
import export_installer as ex


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data, bytes):
        data=json.dumps(data, ensure_ascii=False).encode()
    path.write_bytes(data)
    return sha256(data).hexdigest()


def toc(n):
    body = bytearray(64)
    body[:16] = b'-==--==--==--==-'
    body[16] = 3
    struct.pack_into('<I', body, 20, 64)
    struct.pack_into('<Q', body, 56, n)
    return bytes(body)


def check(root, shell):
    game=root/'Game [测试]'; dest=root/'Backup'; plugin=game/'SB/DNA/Mods/DekCNS'
    old=game/ex.SCRIPTS/'main.lua'
    oldbytes=b'old script'
    put(old,oldbytes)
    for path in (game/'SB/Binaries/Win64/version.dll', game/'SB/DNA/DNA.dll', plugin/'DekCNS_P.pak',plugin/'DekCNS_P.ucas'):
        put(path,b'fake')
    put(plugin/'DekCNS_P.utoc',toc(99999))
    digest=put(plugin/'DekCNS.dll',b'plugin')
    fit='测试 标识 ♫ ïß'
    uid='OC_'+sha256(fit.encode()).hexdigest()[:24]
    original='SB/Content/Paks/~mods/衣服 [2]/ñ.dekcns.json'
    raw=('[{"UniqueFitID":"'+fit+'",},]').encode()
    source=dict(relativePath=original,sha256=put(game/original,raw))
    unrelated=game/ex.DNA_PREFIX/'KeepMe.txt'
    put(unrelated,b'untouched')
    ex.ROOT=root/'template'
    put(ex.ROOT/'InstallPrepared.exe',b'placeholder')
    shutil.copyfile(INSTALLER/'Install-Prepared.ps1',ex.ROOT/'Install-Prepared.ps1')
    def build(tag, empty=False, lua=False, key=700):
        src=root/(tag+'Src'); bundle=root/tag
        files=[]
        def add(relative,data):
            files.append(dict(relativePath=relative,sha256=put(src/relative,data)))
        manifest=dict(schemaVersion=1,containerProfile='stellarblade-initial-single-export-v1',files=files)
        if lua:
            manifest.update(sourceCnsMainSha256=sha256(oldbytes).hexdigest())
            for name in sorted(ex.REQUIRED):
                add(name, dict(schemaVersion=1,outfits={fit:{}}) if name.endswith('.json') else b'new script')
        else:
            manifest.update(cnsMode='dna',sourceCnsMainSha256=digest,dnaSources=[] if empty else [source],removeAllPrepared=empty)
            add(ex.DNA_COMPANION, [] if empty else [dict(UniqueFitID=uid,OutfitDatas=[{}],OutfitNames=['原创'])])
            add(ex.DNA_PREPARED,dict(schemaVersion=1,dnaIds={} if empty else {fit:uid},outfits={} if empty else {fit:{}},
                                  dnaSourceMap={} if empty else {fit:source},dnaCompanionSha256=files[-1]['sha256']))
        if not empty:
            for ext in ('utoc','ucas','pak'):
                add(ex.DNA_PREFIX+f'OutfitReversalPrepared_{key}_P.{ext}',toc(key) if ext=='utoc' else tag.encode())
        put(src/'InstallManifest.json',manifest)
        ex.export_installer(src,bundle)
        return bundle/'Assets'
    def invoke(assets,error=None):
        nonlocal n
        before=snapshot()
        result=subprocess.run([shell,'-NoProfile','-ExecutionPolicy','RemoteSigned','-File',str(assets/'Install-Prepared.ps1'),
                         '-GameRoot',str(game),'-BackupRoot',str(dest)],capture_output=True,timeout=60)
        out=(result.stdout+result.stderr).decode('utf-8','replace')
        if error:
            assert result.returncode and error in out,(error,out)
            assert snapshot()==before, 'failed install left changed game files'
        else:
            assert result.returncode==0,out
        assert unrelated.read_bytes()==b'untouched'
        n+=1
        print(shell,n,assets.parent.name, error or 'ok',flush=True)
    def snapshot():
        return {p.relative_to(game):p.read_bytes() for p in game.rglob('*') if p.is_file()}
    n=0
    a=build('first'); b=build('second',key=701); final=build('remove',empty=True); legacy=build('legacy',lua=True)
    initial=snapshot()
    invoke(a)
    installed=snapshot()
    assert len(installed)==len(initial)+5 and all(installed.get(k)==v for k,v in initial.items())
    invoke(a)
    assert snapshot()==installed
    invoke(legacy,'legacy CNS installer')
    put(game/original,[])
    invoke(b,'original outfit changed')
    put(game/original,raw)
    put(plugin/'DekCNS.dll',b'updated')
    invoke(b,'CNS plugin changed')
    put(plugin/'DekCNS.dll',b'plugin')
    put(plugin/'DekCNS_P.utoc',toc(701))
    invoke(b,'Container ID conflict')
    put(plugin/'DekCNS_P.utoc',toc(99999))
    marker=old.parents[1]/'enabled.txt'
    put(marker,b'')
    invoke(b,'enabled')
    marker.unlink()
    modlist=old.parents[2]/'mods.txt'
    put(modlist,b'DekCNS : 1\r\n')
    invoke(b,'enabled')
    modlist.unlink()
    duplicate=game/ex.DNA_PREFIX/'second.dekcns.json'
    put(duplicate,[dict(UniqueFitID=uid)])
    invoke(b,'ID already in use')
    put(duplicate,raw)
    invoke(b,'Duplicate original')
    duplicate.unlink()
    companion=game/ex.DNA_COMPANION
    saved=companion.read_bytes()
    put(companion,b'[]')
    invoke(b,'changed native outfit files')
    put(companion,saved)
    oldpak=game/'SB/Content/Paks/LogicMods/DekCNS_P.pak'
    put(oldpak,b'oldpak')
    invoke(a)
    assert oldpak.read_bytes()==b'oldpak'
    oldpak.unlink()
    script=b/'Install-Prepared.ps1'
    original_script=script.read_bytes()
    put(script, original_script.replace(b"if((Get-PreparedHash $entry.target)",b"if($entry.kind -eq 'package'){throw 'fixture error'};if((Get-PreparedHash $entry.target)"))
    invoke(b,'previous files were restored')
    put(script,original_script)
    invoke(b)
    assert len(snapshot())==len(installed)
    invoke(final)
    assert snapshot()==initial
    assert list(dest.glob('*/OriginalPackages/OutfitColours.dekcns.json'))
    invoke(final)
    invoke(a)
    (game/'SB/DNA').rename(game/'SB/DisabledDNA')
    invoke(legacy)
    assert not companion.exists() and not (game/ex.DNA_PREPARED).exists() and old.read_bytes()==b'new script'
    invoke(legacy)
    print(shell,'passed',n,'cases',flush=True)


for shell in sys.argv[1:] or ['powershell.exe','pwsh.exe']:
    with tempfile.TemporaryDirectory(dir=HERE,prefix='test-') as name:
        check(Path(name),shell)
