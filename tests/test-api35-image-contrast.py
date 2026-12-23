import importlib.util,pathlib,tempfile,unittest,subprocess,os
ROOT=pathlib.Path(__file__).resolve().parents[1]
S=importlib.util.spec_from_file_location('contrast',ROOT/'scripts/prepare-api35-image-contrast.py')
m=importlib.util.module_from_spec(S);S.loader.exec_module(m)
BASE=ROOT/'scripts/test-android-installed.sh'
class ImageContrast(unittest.TestCase):
 def test_four_variants_exact_acceptance(self):
  b=BASE.read_bytes()
  for variant in m.VARIANTS:
   with self.subTest(variant=variant):
    result=m.render(b,variant)
    self.assertEqual(result[result.index(m.ACCEPTANCE.encode()):],b[b.index(m.ACCEPTANCE.encode()):])
    pkg,directory,_=m.select(variant)
    self.assertEqual(result.count(pkg.encode()),1)
    self.assertEqual(result.count(directory.encode()),3)
    self.assertEqual(result.count(b'getconf PAGE_SIZE'),1)
    self.assertEqual(result.count(b'37.3.10.0 (build_id 16970787)'),1)
    self.assertEqual(result.count(b'prepare-api35-image-contrast.py" verify'),1)
    self.assertEqual(subprocess.run(['bash','-n'],input=result).returncode,0)
 def test_workflow_isolated_and_shared_build(self):
  w=(ROOT/'.github/workflows/api35-image-contrast.yml').read_text()
  self.assertIn("branches: [diagnostic/passenger19-api35-image-contrast-20261223]",w)
  self.assertIn("needs: build",w)
  self.assertIn("image: [google-apis, aosp-default, google-play, google-apis-16k]",w)
  self.assertIn("fail-fast: false",w)
  self.assertEqual(w.count("Generate ephemeral validation signing key"),1)
  self.assertEqual(w.count("actions/download-artifact@v4"),1)
  self.assertIn("sha256sum -c contrast-apks.sha256",w)
  self.assertIn("PASSENGER_RESTART_RACE: '1'",w)
  self.assertIn("timeout-minutes: 12",w)
  self.assertIn("if: always()",w)
  self.assertNotIn("continue-on-error",w)
  self.assertIn("PassengerCount-API35-image-contrast-",w)
 def test_refuse_changed_source(self):
  with self.assertRaises(ValueError):m.render(BASE.read_bytes()+b'\n','aosp-default')
 def test_refuse_unknown_variant(self):
  with self.assertRaises(KeyError):m.render(BASE.read_bytes(),'unknown')
 def test_package_identity_and_revision(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d);(p/'system.img').write_bytes(b'x')
   for variant in m.VARIANTS:
    pkg,_,rev=m.select(variant)
    (p/'source.properties').write_text(f'Pkg.Revision={rev}\nAndroidVersion.ApiLevel=35\nSystemImage.Abi=x86_64\n')
    def write(path,major,minor=0):
     (p/'package.xml').write_text(f'<r xmlns="urn:repository"><localPackage path="{path}"><revision><major>{major}</major><minor>{minor}</minor></revision></localPackage></r>')
    write(pkg,rev)
    self.assertEqual(m.validate_image(variant,p)['package'],pkg)
    write(pkg+'-bad',rev)
    with self.assertRaises(ValueError):m.validate_image(variant,p)
    write(pkg,99)
    with self.assertRaises(ValueError):m.validate_image(variant,p)
    write(pkg,rev,1)
    with self.assertRaises(ValueError):m.validate_image(variant,p)
    write(pkg,rev)
    with (p/'source.properties').open('a') as f:f.write('AndroidVersion.ApiLevel=34\n')
    with self.assertRaises(ValueError):m.validate_image(variant,p)
   (p/'system.img').unlink()
   write(pkg,rev)
   with self.assertRaises(ValueError):m.validate_image(variant,p)
if __name__=='__main__':unittest.main()
