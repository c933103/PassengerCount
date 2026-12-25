"""Replace only classes.dex in the test system-server archive; reproduce exact local audit."""
import sys,zipfile,hashlib,json,pathlib
api,mode,src,dex,dst=sys.argv[1:]; src,dex,dst=map(pathlib.Path,(src,dex,dst))
want={'35':{'candidate':'2e1ce049d2c7a2472aa0fe3429d342baae88b5bae52f28ff3826692a11d9fd71','repack':'218913b2dea4f4ff691210a0278385122b6c1ceaa9fe6b32260282257c078fde'},'36':{'candidate':'a5822e951337b87596c0e0cde4c4017899ded71798c10cf4e9e383481028a1b7','repack':'fbde8a9ecde004924c831823c433a4ade87e2243e05412acd15618b523b5fb93'}}
def sha(b):return hashlib.sha256(b).hexdigest()
data=dex.read_bytes();assert sha(data)==want[api][mode]; assert not dst.exists()
with zipfile.ZipFile(src) as z,zipfile.ZipFile(dst,'x') as q:
 assert len(set(z.namelist()))==len(z.namelist()) and z.testzip() is None
 q.comment=z.comment
 for f in z.infolist():q.writestr(f,data if f.filename=='classes.dex' else z.read(f.filename))
with zipfile.ZipFile(src) as z,zipfile.ZipFile(dst) as q:
 assert z.namelist()==q.namelist() and q.testzip() is None
 assert all(z.read(n)==q.read(n) for n in z.namelist() if n!='classes.dex')
 assert q.read('classes.dex')==data
 print(json.dumps({'api':api,'mode':mode,'stockJarSha256':sha(src.read_bytes()),'candidateJarSha256':sha(dst.read_bytes()),'candidateDexSha256':sha(data),'unchangedOtherMembers':len(z.namelist())-1}))
