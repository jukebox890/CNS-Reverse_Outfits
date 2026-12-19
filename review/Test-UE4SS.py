"""Exercise loader selection with synthetic files. No game or loader is needed."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'app/Assets'))
import dependency_check as c


class LoaderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sb = Path(tmp.name)/'SB'
        self.paks = self.sb/'Content/Paks'
        self.paks.mkdir(parents=True)
        self.bin = self.sb/'Binaries/Win64'
        self.mods = self.bin/'ue4ss/Mods'
        self.mods.mkdir(parents=True)
        self.helpers = ('BPModLoaderMod', 'BPML_GenericFunctions')
        # Leave the release tables intact outside each case.
        for label, table in [('old', c.UE4SS_13), ('new', c.UE4SS_4)]:
            for value in table.values():
                self.assertEqual(len(bytes.fromhex(value)), 32)
            hashes = {k: hashlib.sha256((label+k).encode()).hexdigest() for k in table}
            replace = patch.dict(table, hashes)
            replace.start()
            self.addCleanup(replace.stop)

    def put(self, path, payload=b''):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)

    def loader(self, old=False):
        label = 'old' if old else 'new'
        for k in (c.UE4SS_13 if old else c.UE4SS_4):
            self.put(self.bin/k, (label+k).encode())
        if old:
            self.put(self.mods/'mods.txt', '\n'.join(n+' : 1' for n in self.helpers).encode('utf-16'))
        else:
            for name in self.helpers:
                self.put(self.mods/name/'enabled.txt')

    def expect(self, state, version):
        result = c.check(self.paks)
        row = result['items'][1]
        self.assertTrue(result['offline'])
        self.assertEqual((row['state'],row['version']), (state,version), row)
        if version:
            self.assertEqual(row['url'], c.UE4SS_URL if version=='SB 1.3' else c.UE4SS_4_URL)

    def test_13_with_beta_log(self):
        self.loader(True)
        self.put(self.bin/'ue4ss/UE4SS.log', b'UE4SS - v3.0.1 Beta')
        self.expect('ok','SB 1.3')
        (self.bin/'ue4ss/UE4SS_Signatures/FText_Constructor.lua').unlink()
        self.expect('incomplete','SB 1.3')

    def test_4_clean(self):
        self.loader()
        self.assertFalse((self.mods/'mods.txt').exists())
        self.assertFalse((self.bin/'ue4ss/UE4SS_Signatures/FText_Constructor.lua').exists())
        self.expect('ok','4.0.0')

    def test_4_upgraded(self):
        self.loader(True)
        self.loader()
        self.put(self.mods/'mods.txt', b'BPModLoaderMod : 0')
        self.expect('ok','4.0.0')

    def test_mixed_files_both_directions(self):
        for old, version in [(True, 'SB 1.3'),(False, '4.0.0')]:
            for path in ('dwmapi.dll','ue4ss/UE4SS_Signatures/GNatives.lua'):
                self.loader(old)
                self.put(self.bin/path, (('new' if old else 'old')+path).encode())
                self.expect('unverified',version)

    def test_missing_and_modified_helpers(self):
        for old, version in [(True, 'SB 1.3'),(False, '4.0.0')]:
            self.loader(old)
            helper = self.mods/self.helpers[0]/'Scripts/main.lua'
            helper.unlink()
            self.expect('incomplete',version)
            self.put(helper,b'customised')
            self.expect('unverified',version)

    def test_disabled_helper(self):
        self.loader()
        (self.mods/self.helpers[0]/'enabled.txt').unlink()
        self.put(self.mods/'mods.txt', b';BPModLoaderMod : 1\nBPModLoaderMod : 0')
        self.expect('incomplete','4.0.0')
        self.put(self.mods/'mods.txt', b'BPModLoaderMod : 1')
        self.expect('ok','4.0.0')

    def test_no_dll_and_unknown_build(self):
        self.put(self.bin/'ue4ss/UE4SS.log', b'UE4SS - v4.0.0')
        self.expect('missing',None)
        self.put(self.bin/c.LOADER_DLL, b'another release')
        self.expect('unverified',None)

    def test_dna_optional_and_conflict(self):
        for path in c.DNA_REQUIRED:
            self.put(self.sb/path, b'fixture')
        with patch.object(c, '_plugin_version', return_value='3.1.0'):
            self.assertNotIn('companionUE4SS', c.check(self.paks))
            for install, expected in [(True,'SB 1.3'),(False,'4.0.0')]:
                self.loader(install)
                (self.bin/'dwmapi.dll').unlink()
                result = c.check(self.paks)
                self.assertEqual(result['companionUE4SS'],expected)
                self.assertEqual([x['state'] for x in result['items']],['ok'])
                self.assertEqual(c.require_mode(self.paks),'dna')
            with patch.object(c, '_fingerprint', side_effect=PermissionError()):
                self.assertEqual(c.check(self.paks)['companionUE4SS'],'unverified')
                self.assertEqual(c.require_mode(self.paks),'dna')
            self.put(self.sb/c.LUA_MAIN,b'local CNS_Version = "2.2"')
            self.put(self.mods/'DekCNS/enabled.txt')
            with self.assertRaisesRegex(ValueError,'Both versions'):
                c.require_mode(self.paks)


if __name__ == '__main__':
    unittest.main(verbosity=2)
