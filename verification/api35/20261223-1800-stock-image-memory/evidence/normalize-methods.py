#!/usr/bin/env python3
import hashlib,json,pathlib,re,sys
p=pathlib.Path(sys.argv[1]);x=json.loads(p.read_text());a=x['17690634203']['methods'];b=x['17691820890']['methods']
assert set(a)==set(b) and len(a)==15
def norm(s):return re.sub(r' // (?:method|field|string|type|proto|call_site|method_handle)@[0-9a-fA-F]+$', '', s)
out={}
for k in a:
 aa=[norm(l) for l in a[k]];bb=[norm(l) for l in b[k]]
 out[k]={'instructions':len(aa),'equal_after_only_index_normalization':aa==bb,'normalized_sha256_google':hashlib.sha256('\n'.join(aa).encode()).hexdigest(),'normalized_sha256_aosp':hashlib.sha256('\n'.join(bb).encode()).hexdigest()}
assert all(v['equal_after_only_index_normalization'] for v in out.values())
assert sum(v['instructions'] for v in out.values())==2214
pathlib.Path(sys.argv[2]).write_text(json.dumps(out,indent=2)+'\n')
print('15 methods / 2214 normalized instruction rows identical')
