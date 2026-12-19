"""Offline tests for black conversion, migration, scan scope and slot safety."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app/Assets'))
import colour_bake as colours
import dna_output
import prep
import reader_setup
from prepared_library import PreparedLibrary


class Checks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.paks = self.root/'Game/SB/Content/Paks'
        self.mods = self.paks/'~mods'
        self.mods.mkdir(parents=True)
        self.settings = {'pakRoot':str(self.paks)}
        (self.root/'Game/SB/DNA/Mods/DekCNS').mkdir(parents=True)

    def test_black_ramp_and_alpha(self):
        data = np.repeat(np.arange(256,dtype=np.uint8)[:,None],4,axis=1)
        out = colours.reverse_rgba(data,mode='black')
        self.assertTrue(np.all(out[:,3]==data[:,3]))
        self.assertTrue(np.all(out[:,:3]==out[:,0:1]))
        self.assertTrue(np.all(np.diff(out[:,0].astype(int))>=0))
        self.assertEqual(list(out[[0,128,255],0]), [0,29,54])
        self.assertEqual(len(set(out[:,0])),55)
        self.assertTrue(np.array_equal(out,colours.reverse_rgba(data,True,mode='black',red_blue_swap=True)))

    def test_skin_and_trim(self):
        data = np.array([[224,175,148,91],[210,14,22,30],[239,183,25,240],[40,182,214,11]],dtype=np.uint8)
        out = colours.reverse_rgba(data,mode='black',retain_red=True,retain_gold=True)
        self.assertTrue(np.array_equal(data[:3],out[:3]))
        self.assertLess(out[3,0],54)
        self.assertTrue(np.all(out[3,:3]==out[3,0]))
        self.assertTrue(np.all(colours.reverse_rgba(data,mode='black',protect_skin=False)[:,:3]<=54))

    def test_material_vector(self):
        v = np.array([[0,0,0,.7],[1,1,1,.1],[1,0,0,.4],[0,2,1,.25]])
        out = colours.reverse_linear_rgba(v,mode='black',retain_red=True)
        self.assertTrue(np.array_equal(out[:,3],v[:,3]))
        self.assertTrue(np.array_equal(out[[0,2]],v[[0,2]]))
        self.assertTrue(0 < out[1,0] < .04 and 0 < out[3,0] < .08)
        self.assertAlmostEqual(out[3,0],out[3,2])

    def test_cache(self):
        data = np.random.default_rng(42).integers(256,size=(65,49,4),dtype=np.uint8)
        src = self.root/'input.png'
        Image.fromarray(data).save(src)
        def bake(name,mode,tile):
            return colours.bake_png(src,self.root/(name+'.png'),mode=mode,cache_dir=self.root/'cache',tile_size=tile)
        first = bake('black','black',16)
        self.assertFalse(first['cacheHit'])
        self.assertTrue(bake('copy','black',32)['cacheHit'])
        self.assertEqual(len({first['cacheKey'],bake('r','reverse',16)['cacheKey'],bake('w','white',16)['cacheKey']}),3)
        with Image.open(first['outputPng']) as result:
            self.assertTrue(np.array_equal(np.asarray(result)[:,:,3],data[:,:,3]))

    def test_native_scope_and_slots(self):
        row = dict(UniqueFitID='A',OutfitPaths=['/Game/A.A'],UserConfigs='owner')
        source = self.mods/'source.dekcns.json'
        source.write_text(json.dumps([row,dict(UniqueFitID='owner',FitMeshType='Hair',UserConfigs={'ShapeKeys':[]})]))
        prep.write_json(self.mods/'OutfitReversalPrepared/OutfitColours.dekcns.json',[row])
        prep.write_json(self.paks/'outside.dekcns.json',[row])
        records, issues = prep.scan(self.settings)
        self.assertEqual((len(records),issues),(1,[]))
        path = '/Game/OutfitReversalPrepared/Materials/MI_RV_a.MI_RV_a'
        job = dict(textures=[],materials=[dict(assetPath=path,parent='/Game/Base.Base')])
        def group(mode):
            return dict(originalCount=1,variants=[dict(mode=mode,mesh='/Game/A.A',materials=[path,'',path])])
        prepared = dict(schemaVersion=1,outfits={'A':dict(group('black'),previousVersions=[group('reverse'), group('white')])})
        plan = dna_output.plan(self.settings,records,prepared,job)
        result = json.loads(plan['raw'])[0]
        self.assertEqual(result['OutfitNames'],['Original','Reversed 1','White 2','Black 3'])
        self.assertEqual(result['OutfitDatas'][0]['Materials'],[])
        self.assertEqual(len(job['materials']),2)
        self.assertEqual(result['UserConfigs']['ShapeKeys'],[])
        for variant in result['OutfitDatas'][1:]:
            self.assertEqual(len(set(variant['Materials'])),3)
            self.assertIn('/Script/CoreUObject.Object',variant['Materials'][1])
        source.write_text('[]')
        with self.assertRaisesRegex(ValueError,'changed during preparation'):
            dna_output.stage(self.settings,dict(packagedAssets=plan['assets']),self.root/'output',plan)

    def test_saved_index_wins_over_stale_diagnostics(self):
        lib = PreparedLibrary(self.root/'Library')
        lib.begin([]).commit()
        (self.root/'Prepared.json').write_text('{')
        (self.root/'cook-job.json').write_text('{')
        self.assertEqual(lib.begin([]).import_legacy(self.root),[])

    def test_interrupted_cache_retry(self):
        path = self.root/'ReaderCache/FModel.zip'
        path.parent.mkdir()
        path.write_bytes(b'old partial')
        with patch.object(reader_setup.urllib.request,'urlopen',return_value=io.BytesIO(b'incomplete')):
            with self.assertRaises(ValueError):
                reader_setup.ensure_reader({},self.root)
        self.assertEqual(path.read_bytes(),b'old partial')
        self.assertEqual(list(path.parent.glob('*.part')),[])
        with patch.object(reader_setup.urllib.request,'urlopen',return_value=io.BytesIO(b'complete')), \
             patch.object(reader_setup,'SHA256',hashlib.sha256(b'complete').hexdigest()), \
             patch.object(reader_setup,'extract_reader') as extract:
            reader_setup.ensure_reader({},self.root)
            extract.assert_called_once()
        self.assertEqual(path.read_bytes(),b'complete')


if __name__ == '__main__':
    unittest.main()
