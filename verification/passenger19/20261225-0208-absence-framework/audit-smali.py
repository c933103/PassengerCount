"""Whole-class disassembly audit; only implicit default static values may normalize."""
from pathlib import Path
import re,sys,hashlib,json
CLASS='com/android/server/am/ActiveServices.smali'
TARGET=r'(?ms)^\.method [^\n]* isForegroundServiceAllowedInBackgroundRestricted\(ILjava/lang/String;\)Z\n.*?^\.end method\n'
def listing(root):return {p.relative_to(root).as_posix():p for p in root.rglob('*.smali')}
def normalize(s):
 return re.sub(r'(?m)^(\.field [^\n]*\bstatic\b[^\n]*:Z) = false$',r'\1',re.sub(r'(?m)^(\.field [^\n]*\bstatic\b[^\n]*:(?:L[^;\n]+;|\[[^\n]+)) = null$',r'\1',s))
report=[]
for api,count,defaults in [(35,6823,5),(36,6963,9)]:
 groups=[listing(Path(f'{x}{api}-smali')) for x in ('stock','repack','candidate')];assert len(groups[0])==count and set(groups[0])==set(groups[1])==set(groups[2])
 differences=[]; n=0
 for name in groups[0]:
  a,b,c=[g[name].read_text() for g in groups]
  if a!=b:
   aa=a.splitlines();bb=b.splitlines();assert len(aa)==len(bb)
   for x,y in zip(aa,bb):
    if x!=y:
     assert normalize(x)==y,(api,name,x,y)
     n+=1
  if b!=c:
   assert name==CLASS,(api,name,'unrelated candidate difference')
   x=re.findall(TARGET,b);y=re.findall(TARGET,c);assert len(x)==len(y)==1 and x!=y
   assert re.sub(TARGET,'<TARGET>\n',b)==re.sub(TARGET,'<TARGET>\n',c)
   assert 'isAppBackgroundRestricted(ILjava/lang/String;)Z' in y[0] and 'xor-int/lit8 v0, v0, 0x1' in y[0] and 'if-eqz v0, :cond_22' in y[0]
   differences.append(name)
 assert n==defaults and differences==[CLASS]
 report.append({'api':api,'classCount':count,'implicitDefaultValuesNormalizedInBothArms':n,'onlyCandidateChangedMethod':CLASS+':'+ 'isForegroundServiceAllowedInBackgroundRestricted(ILjava/lang/String;)Z','stockDexSha256':hashlib.sha256(Path(f'stock{api}.dex').read_bytes()).hexdigest(),'repackDexSha256':hashlib.sha256(Path(f'repack{api}.dex').read_bytes()).hexdigest(),'candidateDexSha256':hashlib.sha256(Path(f'candidate{api}.dex').read_bytes()).hexdigest()})
Path('semantic-audit.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
