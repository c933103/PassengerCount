import importlib.util,pathlib,subprocess,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
S=importlib.util.spec_from_file_location('contrast',ROOT/'scripts/prepare-api35-image-memory-contrast.py')
m=importlib.util.module_from_spec(S);S.loader.exec_module(m)
BASE=ROOT/'scripts/test-android-installed.sh'
class MemoryContrast(unittest.TestCase):
 def test_original_acceptance_and_only_memory_change(self):
  source=BASE.read_bytes()
  orig=m.previous()
  for v in m.VARIANTS:
   for ram in m.RAM:
    with self.subTest(variant=v,ram=ram):
     b=m.render(source,v,ram)
     prior=orig.render(source,v)
     self.assertEqual(b[b.index(orig.ACCEPTANCE.encode()):],source[source.index(orig.ACCEPTANCE.encode()):])
     self.assertEqual(b.count(f'-memory {ram} -gpu'.encode()),1)
     self.assertEqual(b.count(b'getconf PAGE_SIZE'),1)
     self.assertEqual(b.count(b'guest-before-install-meminfo.txt'),2)
     self.assertEqual(b.count(b'37.3.10.0 (build_id 16970787)'),1)
     # Remove only diagnostic memory modifications and get exact prior image output.
     restored=b.replace(f'-memory {ram} -gpu'.encode(),b'-gpu')
     restored=b'\n'.join(l for l in restored.split(b'\n') if not any(s in l for s in (b'host-before-install-meminfo.txt',b'guest-before-install-meminfo.txt',b'memory-contrast-identity.json')))
     self.assertEqual(restored,prior)
     self.assertEqual(subprocess.run(['bash','-n'],input=b).returncode,0)
 def test_reject_changed_or_unknown_inputs(self):
  for v,mem,source in [('bad',2560,BASE.read_bytes()),('google-play',3000,BASE.read_bytes()),('google-play',4096,BASE.read_bytes()+b'\n')]:
   with self.subTest(v=v,mem=mem):
    with self.assertRaises(ValueError):m.render(source,v,mem)
 def test_disjoint_observed_ram_bands(self):
  for mem,kib in [(2560,2440000),(4096,3900000)]:
   self.assertEqual(m.validate_memory('MemTotal: %d kB\n'%kib,mem)['observed_memtotal_kib'],kib)
  for mem,raw in [(2560,'MemTotal: 3900000 kB\n'),(4096,'MemTotal: 2440000 kB\n'),(4096,'MemTotal: 3900000 kB\nMemTotal: 3900000 kB\n'),(4096,'MemFree: 3900000 kB\n')]:
   with self.assertRaises(ValueError):m.validate_memory(raw,mem)
 def test_workflow(self):
  w=(ROOT/'.github/workflows/api35-image-memory-contrast.yml').read_text()
  self.assertIn('branches: [diagnostic/passenger19-api35-image-memory-contrast-20261223]',w)
  self.assertIn('needs: build',w)
  self.assertIn('image: [google-play, google-apis-16k]',w)
  self.assertIn('memory: [2560, 4096]',w)
  self.assertIn('sha256sum -c contrast-apks.sha256',w)
  self.assertIn("PASSENGER_RESTART_RACE: '1'",w)
  self.assertIn('timeout-minutes: 12',w)
  self.assertNotIn('continue-on-error',w)
  self.assertEqual(w.count('Generate ephemeral validation signing key'),1)
  self.assertIn('if: always()',w)
if __name__=='__main__':unittest.main()
