import importlib.util, pathlib, tempfile, subprocess, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
S=importlib.util.spec_from_file_location('extension',ROOT/'scripts/prepare-api35-extension-contrast.py')
m=importlib.util.module_from_spec(S);S.loader.exec_module(m)
BASE=ROOT/'scripts/test-android-installed.sh'
class ExtensionContrast(unittest.TestCase):
    def test_original_acceptance(self):
        src=BASE.read_bytes()
        for variant in m.VARIANTS:
            with self.subTest(variant=variant):
                out=m.render(src,variant)
                marker=m.prior.ACCEPTANCE.encode()
                self.assertEqual(out[out.index(marker):],src[src.index(marker):])
                pkg,folder,_=m.select(variant)
                self.assertEqual(out.count(pkg.encode()),1)
                self.assertEqual(out.count(folder.encode()),3)
                self.assertEqual(out.count(b'-memory 4096'),1)
                self.assertEqual(out.count(b'verify-guest'),1)
                self.assertEqual(subprocess.run(['bash','-n'],input=out).returncode,0)
    def test_changed_source_refused(self):
        with self.assertRaises(ValueError):m.render(BASE.read_bytes()+b'\n','google-apis')
    def test_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); (p/'system.img').write_bytes(b'x')
            for variant in m.VARIANTS:
                pkg,_,rev=m.select(variant)
                (p/'source.properties').write_text(f'AndroidVersion.ApiLevel=35\nSystemImage.Abi=x86_64\nPkg.Revision={rev}\n')
                def xml(package,revision):
                    (p/'package.xml').write_text(f'<r><localPackage path="{package}"><revision><major>{revision}</major></revision></localPackage></r>')
                xml(pkg,rev)
                self.assertEqual(m.validate_image(variant,p)['package'],pkg)
                xml(pkg+'-wrong',rev)
                with self.assertRaises(ValueError):m.validate_image(variant,p)
                xml(pkg,'99')
                with self.assertRaises(ValueError):m.validate_image(variant,p)
    def test_guest(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)
            props={k:'' for k in m.PROPS};props.update({'ro.build.version.sdk':'35','ro.build.fingerprint':'test','ro.build.version.extensions.r':'15'})
            def write():
                (p/'guest-before-install-properties.txt').write_text(''.join(f'{k}={v}\n' for k,v in props.items()))
            write(); (p/'guest-before-install-meminfo.txt').write_text('MemTotal:  3750000 kB\n')
            self.assertEqual(m.validate_guest('google-apis-ext15',p)['extensionProperties']['ro.build.version.extensions.r'],'15')
            props['ro.build.version.sdk']='34';write()
            with self.assertRaises(ValueError):m.validate_guest('google-apis-ext15',p)
            props['ro.build.version.sdk']='35';write()
            (p/'guest-before-install-meminfo.txt').write_text('MemTotal: 2350000 kB\n')
            with self.assertRaises(ValueError):m.validate_guest('google-apis-ext15',p)
if __name__=='__main__':unittest.main()
