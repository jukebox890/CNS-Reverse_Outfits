"""Workspace-only fake installs. No real game or library access."""
import json
from hashlib import sha256
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
SRC=ROOT/'app/Assets'

sys.path[:0]=[str(SRC),str(SRC/'installer')]
import dependency_check
from prepared_library import PreparedLibrary
from preparation_status import installed_outfits
import export_installer as ex
from uninstall_selected import (PREPARED,PROFILE,DNA_PLUGIN,file_hash,filter_bundle,
                                installed_bundle,read,uninstall,write)

def hashes(root):
    return {p.relative_to(root).as_posix():file_hash(p) for p in root.rglob('*') if p.is_file()}

class Fixture(unittest.TestCase):
    def setUp(self):
        context=tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(context.cleanup)
        self.root=Path(context.name)
        self.game=self.root/'Game'
        self.output=self.root/'Out'
        self.paks=self.game/'SB/Content/Paks'
        self.settings={'pakRoot':str(self.paks),'powershell':shutil.which('pwsh')}
        ex.ROOT=self.root/'template'
        ex.ROOT.mkdir()
        (ex.ROOT/'InstallPrepared.exe').write_bytes(b'template only, not executed')
        shutil.copyfile(SRC/'installer/Install-Prepared.ps1',ex.ROOT/'Install-Prepared.ps1')
        self.install=self.output/'Install/Assets'

    def library(self, metadata):
        c=PreparedLibrary(self.output/'Library').begin()
        c.state['outfits']={name:{'prepared':item,'assetPaths':[]} for name,item in metadata['outfits'].items()}
        c.commit()
        write(self.output/'Prepared.json',metadata)

    def native(self):
        keys=['alpha','beta','gamma']
        ids={k:'OC_'+sha256(k.encode()).hexdigest()[:24] for k in keys}
        for path in dependency_check.DNA_REQUIRED:
            target=self.game/'SB'/path
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(b'fake CNS 3.1 file')
        src={}
        for name,scope in [('共同',keys[:2]),('gamma',keys[2:])]:
            rel='SB/Content/Paks/~mods/試験/'+name+'.dekcns.json'
            write(self.game/rel,[{'UniqueFitID':k} for k in scope])
            src.update({k:{'relativePath':rel,'sha256':file_hash(self.game/rel)} for k in scope})
        rows=[{'UniqueFitID':ids[k],'DisplayName':'服 '+k+' [Colours]',
               'OutfitNames':['Original','Reversed'],'OutfitDatas':[{'Mesh':'/Game/Test.A'},{'Mesh':'/Game/Test.B'}]} for k in keys]
        write(self.game/ex.DNA_COMPANION,rows)
        meta={'schemaVersion':1,'outfits':{k:{'originalCount':1,'variants':[{'mesh':'/Game/Test.A'}]} for k in keys},
              'dnaIds':ids,'dnaSourceMap':src,'dnaCompanionSha256':file_hash(self.game/ex.DNA_COMPANION)}
        write(self.game/ex.DNA_PREPARED,meta)
        self.library(meta)
        self.package=self.game/ex.DNA_PREFIX/'OutfitReversalPrepared_10001_P.utoc'
        header=bytearray(144)
        header[0:16]=b'-==--==--==--==-'
        header[16]=1
        header[20:24]=len(header).to_bytes(4,'little')
        header[56:64]=(123456).to_bytes(8,'little')
        self.package.write_bytes(header)
        header[56:64]=(987654).to_bytes(8,'little')
        (self.game/'SB/DNA/Mods/DekCNS/DekCNS_P.utoc').write_bytes(header)
        for ext in ('.pak','.ucas'):
            self.package.with_suffix(ext).write_bytes(b'nonempty')
        self.unrelated=self.game/ex.DNA_PREFIX/'unrelated.json'
        self.unrelated.write_bytes(b'{}')
        snapshot=self.root/'snap'
        installed_bundle(self.game,snapshot)
        filter_bundle(snapshot,self.output/'Install',set())
        self.assertEqual(installed_outfits(self.paks),meta['outfits'])
        return meta

    def remove(self,*ids):
        return uninstall(self.settings,self.output,PreparedLibrary(self.output/'Library').begin(),ids,[],[],lambda *a:None)

    def test_partial_and_final_exports(self):
        meta=self.native()
        before=hashes(self.game)
        out=self.root/'part'
        kept=filter_bundle(self.install,out,{'gamma'})
        self.assertEqual(set(kept['outfits']),{'alpha','beta'})
        self.assertEqual(set(kept['dnaIds']),{'alpha','beta'})
        self.assertEqual(set(kept['dnaSourceMap']),{'alpha','beta'})
        self.assertEqual(read(out/'Assets/InstallManifest.json')['dnaSources'],[meta['dnaSourceMap']['alpha']])
        self.assertEqual(file_hash(out/'Assets'/ex.DNA_COMPANION),kept['dnaCompanionSha256'])
        final=self.root/'final'
        empty=filter_bundle(out/'Assets',final,{'alpha','beta'})
        man=read(final/'Assets/InstallManifest.json')
        self.assertEqual(man['dnaSources'],[])
        self.assertTrue(man['removeAllPrepared'])
        self.assertEqual({row['relativePath'] for row in man['files']},ex.DNA_REQUIRED)
        self.assertEqual(read(final/'Assets'/ex.DNA_COMPANION),[])
        self.assertEqual(empty['dnaSourceMap'],{})
        self.assertEqual(before,hashes(self.game))

    def test_incomplete_or_corrupt_not_reported_installed(self):
        meta=self.native()
        self.package.with_suffix('.pak').write_bytes(b'')
        self.assertEqual(installed_outfits(self.paks),{})
        self.package.with_suffix('.pak').write_bytes(b'nonempty')
        companion=self.game/ex.DNA_COMPANION
        companion.write_bytes(companion.read_bytes()+b'\n')
        self.assertEqual(installed_outfits(self.paks),{})
        with self.assertRaisesRegex(ValueError,'companion'):
            self.remove('alpha')
        meta['dnaCompanionSha256']=file_hash(companion)
        meta['dnaIds']['alpha']=meta['dnaIds']['beta']
        write(self.game/ex.DNA_PREPARED,meta)
        self.assertEqual(installed_outfits(self.paks),{})
        with self.assertRaisesRegex(ValueError,'companion'):
            self.remove('alpha')
        self.assertEqual(set(PreparedLibrary(self.output/'Library').state['outfits']),set(meta['outfits']))

    def test_migration_guard(self):
        self.native()
        (self.game/'SB/DNA/Mods/DekCNS').rename(self.game/'SB/DNA/Mods/Retired')
        write(self.game/PREPARED,{'schemaVersion':1,'outfits':{'leftover':{}}})
        self.assertEqual(installed_outfits(self.paks),{})
        with self.assertRaisesRegex(ValueError,'another CNS version'):
            self.remove('alpha')
        manifest=read(self.install/'InstallManifest.json')
        manifest.pop('cnsMode')
        write(self.install/'InstallManifest.json',manifest)
        with self.assertRaisesRegex(ValueError,'belong to DNA'):
            self.remove('alpha')

    def test_rollback_local(self):
        self.native()
        old={r:hashes(r) for r in [self.output/'Library',self.install,self.game]}
        self.settings['powershell']=sys.executable
        with self.assertRaisesRegex(ValueError,'did not complete'):
            self.remove('beta')
        for root,expected in old.items():
            self.assertEqual(hashes(root),expected)

    def test_only_staged(self):
        self.native()
        # Simulate different installed and pending selections.
        partial=self.root/'part'
        filter_bundle(self.install,partial,{'alpha'})
        for name in ex.DNA_REQUIRED:
            shutil.copyfile(partial/'Assets'/name,self.game/name)
        old=hashes(self.game)
        self.assertFalse(self.remove('alpha')['gameFilesModified'])
        self.assertEqual(hashes(self.game),old)
        self.assertEqual(set(read(self.install/ex.DNA_PREPARED)['outfits']),{'beta','gamma'})

    def test_partial_refuses_stale_survivor(self):
        meta=self.native()
        stale=self.game/meta['dnaSourceMap']['gamma']['relativePath']
        stale.write_bytes(b'[]')
        before={r:hashes(r) for r in (self.game,self.install,self.output/'Library')}
        with self.assertRaisesRegex(ValueError,'did not complete'):
            self.remove('alpha')
        self.assertEqual({r:hashes(r) for r in before},before)

    def test_different_pending_preserved(self):
        self.native()
        partial=self.root/'part'
        filter_bundle(self.install,partial,{'alpha'})
        for name in ex.DNA_REQUIRED:
            shutil.copyfile(partial/'Assets'/name,self.game/name)
        self.assertTrue(self.remove('gamma')['gameFilesModified'])
        self.assertEqual(set(read(self.install/ex.DNA_PREPARED)['outfits']),{'alpha','beta'})
        self.assertEqual(set(installed_outfits(self.paks)),{'beta'})

    def test_native_transaction(self):
        meta=self.native()
        active=self.game/ex.DNA_PREPARED
        old=hashes(self.game)
        stale=self.game/meta['dnaSourceMap']['gamma']['relativePath']
        stale.write_bytes(b'[]')
        old=hashes(self.game)
        self.assertTrue(self.remove('gamma')['gameFilesModified'])
        self.assertEqual(set(installed_outfits(self.paks)),{'alpha','beta'})
        after=hashes(self.game)
        self.assertEqual({name for name in old if after.get(name)!=old[name]},ex.DNA_REQUIRED)
        self.assertTrue(self.remove('alpha','beta')['gameFilesModified'])
        self.assertFalse(active.exists())
        self.assertFalse((self.game/ex.DNA_COMPANION).exists())
        self.assertFalse(self.package.exists())
        self.assertFalse(installed_outfits(self.paks))
        self.assertTrue(self.unrelated.is_file())
        self.assertTrue(list((self.output/'InstallerBackups').rglob('*.utoc')))


if __name__=="__main__":unittest.main(verbosity=2)
