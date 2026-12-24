import zipfile,json,hashlib,pathlib
p=pathlib.Path('api36.zip')
out={}
with zipfile.ZipFile(p) as z:
 assert z.testzip() is None
 def text(n):return z.read(n).decode()
 expected='ae0db78a9f3f9a92ce6cdbbd461f64bb4b703dae79be8b3fdf4bf5091bf9fd2b'
 test='4642ba3a16898de78f39fbe6e6b6126404fe4237520d81a64b873eb9ea14c1a7'
 assert expected in text('apk-sha256.txt') and test in text('apk-sha256.txt')
 i=json.loads(text('extension-guest-identity.json'));pck=json.loads(text('image-contrast-identity.json'))
 assert i['properties']['ro.build.version.sdk']=='36' and text('device-page-size.txt').strip()=='4096' and pck['revision']=='7'
 paths=[n for n in z.namelist() if n.endswith('services.jar-sha256.stdout')]
 assert len(paths)==2
 actual=next(n for n in z.namelist() if n.endswith('/services.jar'))
 b=z.read(actual);h=hashlib.sha256(b).hexdigest()
 assert h=='d82d6412c5843131f6992f53021dbcfbd368695bf5fd440edfb2c8a2046a0b5a'
 assert all(text(n).split()[0]==h for n in paths)
 assert 'PHASE_FAIL bootstrap: java.lang.AssertionError: bounded API35 runtime' in text('bootstrap.txt')
 assert text('exit-code.txt').strip()=='1' and text('bootstrap-command-exit-code.txt').strip()=='0'
 assert not any(n.startswith('full-process') for n in z.namelist())
 out={'artifactSha256':hashlib.sha256(p.read_bytes()).hexdigest(),'members':len(z.namelist()),'identity':i,'package':pck,'page':4096,'beforeAfterFrameworkHash':h,'actualFrameworkBytes':len(b),'api35FrameworkSha256':'1d241dbf234d4773e80fc0d0fd137920bb4c5b1d1ce51b3ddf79d1afbc65a6c6','frameworkIsDifferent':True,'appSha256':expected,'testSha256':test,'bootstrap':text('bootstrap.txt'),'exitCode':text('exit-code.txt').strip(),'gpsDecision':'NOT RUN - instrumentation deliberately requires API35; no conclusion about stock API36 GPS restart'}
print(json.dumps(out,indent=2))
