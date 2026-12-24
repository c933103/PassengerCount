from pathlib import Path
import unittest,tempfile,importlib.util
ROOT=Path(__file__).resolve().parents[1]
p=ROOT/'scripts/prepare-api36-stock-contrast.py'
spec=importlib.util.spec_from_file_location('contrast',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Contrast(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.p=Path(self.tmp.name)
 def tearDown(self): self.tmp.cleanup()
 def metadata(self,api='36',rev='7',abi='x86_64',pkg='system-images;android-36;google_apis;x86_64'):
  (self.p/'package.xml').write_text(f'<root><localPackage path="{pkg}"><revision><major>{rev}</major></revision></localPackage></root>')
  (self.p/'source.properties').write_text(f'AndroidVersion.ApiLevel={api}\nSystemImage.Abi={abi}\nPkg.Revision={rev}\n')
  (self.p/'system.img').write_bytes(b'x')
 def guest(self,api='36',mem=4014392,fp='stock-fingerprint'):
  p={k:'' for k in m.PROPS};p['ro.build.version.sdk']=api;p['ro.build.fingerprint']=fp
  (self.p/'guest-before-install-properties.txt').write_text(''.join(k+'='+v+'\n' for k,v in p.items()))
  (self.p/'guest-before-install-meminfo.txt').write_text('MemTotal: '+str(mem)+' kB\n')
 def test_selector(self):
  self.assertEqual(m.select('api36-google-apis'),('system-images;android-36;google_apis;x86_64','system-images/android-36/google_apis/x86_64','7'))
 def test_acceptance_unchanged_except_api_labels(self):
  orig=(ROOT/'scripts/test-android-installed.sh').read_bytes()
  old=orig.decode();new=m.render(orig,'api36-google-apis').decode()
  self.assertEqual(new[new.index(m.prior.ACCEPTANCE):],old[old.index(m.prior.ACCEPTANCE):].replace('API35','API36'))
  self.assertIn('== 36 ]]',new);self.assertIn('-memory 4096',new);self.assertIn('^4096[[:space:]]*$',new)
  self.assertIn('Android emulator version 37.3.10.0 (build_id 16970787)',new)
  self.assertNotIn('system-images;android-35;',new)
  with self.assertRaises(ValueError):m.render(orig+b'\n','api36-google-apis')
 def test_image(self):
  self.metadata(); self.assertEqual(m.validate_image('api36-google-apis',self.p)['revision'],'7')
 def test_wrong_metadata(self):
  for args in [('35','7','x86_64'),('36','6','x86_64'),('36','7','arm64-v8a')]:
   self.metadata(*args)
   with self.assertRaises(ValueError):m.validate_image('api36-google-apis',self.p)
  self.metadata(pkg='system-images;android-35;google_apis;x86_64')
  with self.assertRaises(ValueError):m.validate_image('api36-google-apis',self.p)
 def test_missing_system(self):
  self.metadata();(self.p/'system.img').unlink()
  with self.assertRaises(ValueError):m.validate_image('api36-google-apis',self.p)
 def test_valid_guest(self):
  self.guest();self.assertEqual(m.validate_guest('api36-google-apis',self.p)['observedMemTotalKiB'],4014392)
 def test_workflow_immutable_apks_and_isolation(self):
  w=(ROOT/'.github/workflows/api36-stock-contrast.yml').read_text()
  for needle in ('diagnostic/passenger19-api35-image-contrast-20261223','run-id: 51622197829','contrast-apk-pair-dc631415ab80703badb3c5d1b62db538d4d033d2','ae0db78a9f3f9a92ce6cdbbd461f64bb4b703dae79be8b3fdf4bf5091bf9fd2b','4642ba3a16898de78f39fbe6e6b6126404fe4237520d81a64b873eb9ea14c1a7','PASSENGER_RESTART_RACE:', 'timeout-minutes: 12','prepare-api36-stock-contrast.py'):
   self.assertIn(needle,w)
  self.assertNotIn('continue-on-error',w)
  self.assertNotIn('Generate ephemeral validation signing key',w)
 def test_wrong_guest(self):
  for args in [('35',4014392,'stock'),('36',2600000,'stock'),('36',4014392,'')]:
   self.guest(*args)
   with self.assertRaises(ValueError):m.validate_guest('api36-google-apis',self.p)
if __name__=='__main__':unittest.main()
