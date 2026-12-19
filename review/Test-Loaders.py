import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

qa = Path(__file__).resolve().parent
root = qa.parent
sys.path.insert(0, str(root/'app/Assets'))
import dependency_check as c


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False).encode()
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def fake_dll(version=(3, 1, 0, 0)):
    major, minor, patch, revision = version
    header = b'MZ' + b'\0'*4 + 'VS_VERSION_INFO\0'.encode('utf-16le') + b'\0\0'
    return header + struct.pack('<II4H', 0xFEEF04BD, 0x10000, minor, major, revision, patch) + b'\0'*36


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=qa, prefix='test-')
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.sb = self.tmp/'テスト 폴더/SB'
        self.mods = self.sb/'Binaries/Win64/ue4ss/Mods'
        self.paks = self.sb/'Content/Paks'
        self.paks.mkdir(parents=True)

    def dna(self):
        for file in c.DNA_REQUIRED:
            save(self.sb/file, b'fixture')
        self.plugin = self.sb/c.DNA_PLUGIN/'DekCNS.dll'
        save(self.plugin, fake_dll())

    def result(self):
        return c.check(self.paks)['items'][0]

    def test_native_complete(self):
        self.dna()
        self.assertEqual(c.mode(self.paks), 'dna')
        self.assertEqual(c.require_mode(self.paks), 'dna')
        self.assertEqual(self.result()['version'], '3.1.0')
        self.assertEqual(self.result()['state'], 'ok')
        self.assertEqual(len(c.check(self.paks)['items']), 1)
        save(self.plugin, fake_dll((3,1,6,0)))
        self.assertEqual(self.result()['version'], '3.1.6')
        self.assertEqual(self.result()['state'], 'ok')
        for payload in [fake_dll((3,2,0,0)), b'unknown']:
            save(self.plugin, payload)
            self.assertEqual(self.result()['state'], 'unverified')
            self.assertEqual(c.require_mode(self.paks), 'dna')

    def test_native_partial_does_not_patch_lua(self):
        self.dna()
        save(self.sb/c.LUA_MAIN, b'Example')
        for file in c.DNA_REQUIRED:
            (self.sb/file).unlink()
            self.assertEqual(self.result()['state'], 'incomplete')
            with self.assertRaisesRegex(ValueError, 'Incomplete DNA'):
                c.require_mode(self.paks)
            self.dna()

    def test_old_cns_and_other_ue4ss_mods(self):
        self.dna()
        save(self.mods/'mods.txt', b'OtherMod: 1\n;DekCNS : 1\nDekCNS : 0')
        save(self.sb/c.LUA_MAIN, b'Example')
        self.assertEqual(c.require_mode(self.paks), 'dna')
        save(self.mods/'DekCNS/enabled.txt', b'')
        self.assertEqual(self.result()['state'], 'conflict')
        with self.assertRaisesRegex(ValueError, 'Disable only'):
            c.require_mode(self.paks)
        (self.mods/'DekCNS/enabled.txt').unlink()
        for enc in ['utf-16', 'utf-8-sig', 'utf-8']:
            save(self.mods/'mods.txt', 'OtherMod : 1\n dEkCNS :  1 ;comment'.encode(enc))
            self.assertEqual(self.result()['state'], 'conflict')
        (self.sb/c.LUA_MAIN).unlink()
        self.assertEqual(c.require_mode(self.paks), 'dna')
        save(self.paks/'LogicMods/DekCNS_P.pak', b'example')
        self.assertEqual(self.result()['state'], 'leftover')

    def test_legacy_and_other_dna_mods(self):
        save(self.sb/'DNA/Mods/Other/Other.dll', b'Example')
        self.assertEqual(c.mode(self.paks), 'lua')
        with self.assertRaisesRegex(ValueError,'No CNS'):
            c.require_mode(self.paks)
        save(self.sb/c.LUA_MAIN, b'local CNS_Version = "2.2"')
        for ext in ('.utoc','.ucas','.pak'):
            save(self.paks/'LogicMods'/('DekCNS_P'+ext), b'example')
        self.assertEqual(c.require_mode(self.paks), 'lua')
        self.assertEqual(self.result()['state'], 'ok')
        self.assertEqual(c.check(self.paks)['items'][1]['name'], 'UE4SS')

    def installer(self, native=True, empty=False, corrupt=None):
        install = self.tmp/'Installer'
        install.mkdir(exist_ok=True)
        assets = install/'Assets'
        exe = shutil.copyfile(root/'build/Assets/installer/InstallPrepared.exe', install/'InstallPrepared.exe')
        save(assets/'Install-Prepared.ps1', b'# This script should never run.\nexit 42')
        manifest = dict(schemaVersion=1,containerProfile='stellarblade-initial-single-export-v1',files=[],sourceCnsMainSha256='0'*64)
        directory = 'SB/Content/Paks/~mods/OutfitReversalPrepared/'
        metadata = {'schemaVersion':1,'outfits':{} if empty else {'테스트':{}}}
        def append(path, payload):
            manifest['files'].append(dict(relativePath=path,sha256=save(assets/path,payload)))
        if native:
            manifest['cnsMode'] = 'dna'
            manifest['dnaSources'] = [] if empty else [dict(relativePath='SB/Content/Paks/~mods/套装.dekcns.json',sha256='1'*64)]
            oid = 'OC_' + hashlib.sha256('테스트'.encode()).hexdigest()[:24]
            metadata['dnaIds'] = {} if empty else {'테스트':oid}
            metadata['dnaSourceMap'] = {} if empty else {'테스트':manifest['dnaSources'][0]}
            append(directory+'OutfitColours.dekcns.json', [] if empty else [dict(UniqueFitID=oid,OutfitNames=['A','B'],OutfitDatas=[{},{}])])
            metadata['dnaCompanionSha256'] = manifest['files'][-1]['sha256']
            if corrupt == 'mismatch':
                metadata['dnaCompanionSha256'] = '7'*64
            if corrupt == 'unsafe':
                manifest['dnaSources'][0]['relativePath'] = 'SB/Content/Paks/~mods/../test.dekcns.json'
            append(directory+'Prepared.json',metadata)
        if not native or corrupt == 'mixed':
            prefix = 'SB/Binaries/Win64/ue4ss/Mods/DekCNS/Scripts/'
            for name in ('main.lua','OutfitReversal/Init.lua','OutfitReversal/MetadataBridge.lua'):
                append(prefix+name,b'script')
            append(prefix+'OutfitReversal/Prepared.json',metadata)
        if empty: manifest['removeAllPrepared'] = True
        else:
            for ext in ('pak','utoc','ucas'):
                append(directory+'OutfitReversalPrepared_789_P.'+ext,b'fixture')
        save(assets/'InstallManifest.json',manifest)
        result = subprocess.run([exe,'--check-only'],capture_output=True,timeout=10)
        self.assertEqual(result.returncode, int(bool(corrupt)),result.stderr)

    def test_csharp_native(self): self.installer()
    def test_csharp_native_remove(self): self.installer(empty=True)
    def test_csharp_lua(self): self.installer(native=False)
    def test_csharp_both_modes_rejected(self): self.installer(corrupt='mixed')
    def test_csharp_modified_catalog_rejected(self): self.installer(corrupt='mismatch')
    def test_csharp_bad_source_rejected(self): self.installer(corrupt='unsafe')


if __name__ == '__main__':
    unittest.main(verbosity=2)
