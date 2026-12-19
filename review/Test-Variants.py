"""In-memory checks for the native outfit builder. No game files required."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

if __name__ == '__main__' and len(sys.argv) > 1 and Path(sys.argv[1]).is_dir():
    sys.path.insert(0, sys.argv.pop(1))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/Assets'))
from dna_variants import build


def parameter(name='Tint', value=0.25, kind='Scalar', slot=1, **fields):
    p = dict(MaterialIndex=slot, Association='Global', LayerIndex=-1, ParamType=kind, ParamName=name, Value=value)
    p.update(fields)
    return p


class NativeVariants(unittest.TestCase):
    def setUp(self):
        self.key = '章 / 01'
        self.row = dict(UniqueFitID=self.key, DisplayName='Test', Requirement='DLC', AnimationBP='ABP',
                        OutfitTypes=['Test'], OutfitPaths=['/Game/A.A'], PonyPhysics='Phys', HiddenMats=[1])
        self.record = dict(id=self.key, original=self.row)
        self.spec = dict(mesh='/Game/A.A', materials=['/Game/MI.MI', '', '/Game/MI.MI'],
                         parameters=[parameter(value=0.75)], mode='reverse', supported=True)
        self.group = dict(originalCount=1, variants=[self.spec])
        self.prepared = dict(schemaVersion=1, outfits={self.key: self.group})

    def make(self):
        rows, ids = build([self.record], self.prepared)
        self.assertEqual(len(rows), 1)
        self.assertEqual(ids, {self.key: rows[0]['UniqueFitID']})
        self.assertEqual(len(rows[0]['OutfitNames']), len(rows[0]['OutfitDatas']))
        self.assertEqual(json.loads(json.dumps(rows, allow_nan=False)), rows)
        return rows[0]

    def test_isolated_companion(self):
        inputs = deepcopy((self.record, self.prepared))
        first = self.make()
        self.assertEqual(first, self.make())
        self.assertEqual(first['UniqueFitID'], 'OC_' + sha256(self.key.encode()).hexdigest()[:24])
        self.assertEqual(first['DisplayName'], 'Test [Colours]')
        self.assertEqual(first['OutfitNames'], ['Original', 'Reversed'])
        self.assertEqual((self.record, self.prepared), inputs)
        for k in ('AnimationBP', 'OutfitTypes', 'Requirement'):
            self.assertEqual(first[k], self.row[k])
        source, converted = first['OutfitDatas']
        self.assertEqual(source, dict(Mesh=self.spec['mesh'], PonyPhysics='Phys', HiddenMats=[1], Materials=[], Parameters=[]))
        self.assertEqual(converted['Materials'], self.spec['materials'])
        self.assertNotIn('OutfitColoursPrepared', converted)
        converted['HiddenMats'].clear()
        converted['Materials'].clear()
        self.assertEqual(source['HiddenMats'], [1])
        self.assertEqual((self.record, self.prepared), inputs)
        self.row['DisplayName'] = 'Renamed'
        self.assertEqual(first['UniqueFitID'], self.make()['UniqueFitID'])

    def test_sources_before_previous_and_latest_partial(self):
        self.row['OutfitPaths'] = ['/Game/Ignored.Ignored']
        self.row['OutfitDatas'] = [dict(Mesh=self.spec['mesh'], Extra='kept'),
                                   dict(Mesh='B', Parameters=[parameter(str(i)) for i in range(16)])]
        self.row['OutfitNames'] = ['Blue', 'Gold', 'Extra']
        self.group.update(originalCount=2, variants=[self.spec, dict(mesh='B', supported=False)])
        earlier = deepcopy(self.group)
        earlier['variants'][0].update(mode='white', partial=True)
        self.group['previousVersions'] = [earlier]
        result = self.make()
        self.assertEqual(result['OutfitNames'], ['Blue', 'Gold', 'Blue / White 1 / Partial', 'Blue / Reversed 2'])
        self.assertEqual(result['OutfitDatas'][0]['Parameters'], [])
        self.assertEqual(result['OutfitDatas'][3]['Extra'], 'kept')
        self.assertEqual(len(result['OutfitDatas'][1]['Parameters']), 16)
        self.assertEqual(len(self.row['OutfitDatas'][1]['Parameters']), 16)

    def test_parameters_use_full_case_sensitive_key(self):
        others = [parameter('tint'), parameter('Tint', Association='Layer', LayerIndex=0),
                  parameter('Tint', slot=3), parameter('Tint', [1, 0, 0, 1], 'Vector')]
        self.row['OutfitDatas'] = [dict(Mesh=self.spec['mesh'], Parameters=[parameter(), parameter('Drop')] + others)]
        self.spec['replacedParameters'] = [parameter('Drop')]
        original, alternate = self.make()['OutfitDatas']
        self.assertEqual(original['Parameters'], self.row['OutfitDatas'][0]['Parameters'])
        self.assertEqual(alternate['Parameters'], others + self.spec['parameters'])

    def test_inheritance_and_known_control_arrays(self):
        self.row['UserConfigs'] = 'Another ID'
        with self.assertRaises(ValueError):
            self.make()
        self.record['resolvedConfigs'] = dict(VectorControls={}, ShapeKeys=[dict(DisplayName='X', Value=1)],
            TextureOptions=[dict(OptionNames=['A', 'B'], Textures=['a', 'b'], Value=1)])
        controls = self.make()['UserConfigs']
        self.assertEqual(controls['VectorControls'], [])
        self.assertEqual(controls['MaterialToggles'], [])
        self.assertEqual(controls['ScalarControls'], [])
        self.assertEqual(controls['ShapeKeys'][0]['Value'], 1)
        self.assertEqual(self.record['resolvedConfigs']['VectorControls'], {})
        self.record['resolvedConfigs']['TextureOptions'][0]['OptionNames'].pop()
        with self.assertRaisesRegex(ValueError, 'OptionNames'):
            self.make()

    def test_malformed_and_stale_fail_before_staging(self):
        for patch in (dict(mesh='Other'), dict(supported=False), dict(supported=1),
                      dict(materials=[None]), dict(materials=['MI'] * 257),
                      dict(parameters=[parameter(), parameter()]), dict(mode='other'),
                      dict(parameters=[parameter(value=float('inf'))]), dict(parameters=[parameter(slot=-1)]),
                      dict(parameters=[parameter(value=True)]), dict(parameters=[parameter(value=[1, 1], kind='Vector')]),
                      dict(parameters=[parameter(str(i)) for i in range(11)])):
            with self.subTest(patch=patch):
                group = dict(originalCount=1, variants=[dict(self.spec, **patch)])
                with self.assertRaises(ValueError):
                    build([self.record], dict(schemaVersion=1, outfits={self.key: group}))
        self.group.update(previousVersions=[dict(originalCount=2, variants=[self.spec])])
        with self.assertRaises(ValueError):
            self.make()

    def test_collisions_and_empty_removal(self):
        self.assertEqual(build([], dict(schemaVersion=1, outfits={})), ([], {}))
        occupied = self.make()['UniqueFitID'].upper()
        with self.assertRaises(ValueError):
            build([self.record], self.prepared, [occupied])
        with self.assertRaises(ValueError):
            build([self.record, self.record], self.prepared)
        with self.assertRaises(ValueError):
            build([], self.prepared)
        self.record['duplicate'] = True
        with self.assertRaises(ValueError):
            self.make()


if __name__ == '__main__':
    unittest.main()
