"""Read the bounded handleMessage dispatch in the immutable synthetic Android fixture."""
from pathlib import Path
import hashlib, json, struct, sys, zipfile
TARGET="Lcom/android/server/am/ActiveServices$ServiceMap;"
SERVICES="Lcom/android/server/am/ActiveServices;"
EXPECTED="1d241dbf234d4773e80fc0d0fd137920bb4c5b1d1ce51b3ddf79d1afbc65a6c6"
def dispatch(data):
    if not data.startswith(b"dex\n"): raise ValueError("not a supported DEX")
    def u4(o): return struct.unpack_from("<I",data,o)[0]
    def u2(o): return struct.unpack_from("<H",data,o)[0]
    def uleb(o):
        val=0
        for i in range(5):
            b=data[o+i];val|=(b&127)<<(7*i)
            if b<128:return val,o+i+1
        raise ValueError("invalid ULEB128")
    def string(i):
        _,p=uleb(u4(u4(60)+i*4))
        return data[p:data.index(0,p)].decode("utf8", errors="replace")
    def typename(i): return string(u4(u4(68)+i*4))
    def method(i):
        p=u4(92)+i*8
        return (typename(u2(p)),string(u4(p+4)))
    def field(i):
        p=u4(84)+8*i
        return (typename(u2(p)),string(u4(p+4)))
    for i in range(u4(96)):
        p=u4(100)+32*i
        if typename(u4(p))!=TARGET:continue
        off=u4(p+24)
        counts=[]
        for _ in range(4):
            q,off=uleb(off);counts.append(q)
        for n in counts[:2]:
            for _ in range(n):
                _,off=uleb(off);_,off=uleb(off)
        hits=[]
        for n in counts[2:]:
            method_id=0
            for _ in range(n):
                add,off=uleb(off);method_id+=add
                _,off=uleb(off);body,off=uleb(off)
                if method(method_id)==(TARGET,"handleMessage"):hits.append(body)
        if len(hits)!=1:raise ValueError("ambiguous handler code")
        offset=hits[0]
        units=struct.unpack_from("<"+"H"*u4(offset+12),data,offset+16)
        if (units[0]&255,field(units[1]))!=(0x52,("Landroid/os/Message;","what")):
            raise ValueError("unrecognized handler instruction boundary")
        controls={}
        for pc in (2,5,8):
            if units[pc]&255 != 0x12 or units[pc+1]&255!=0x32:
                raise ValueError("unrecognized const/if branch")
            key=units[pc]>>12
            branch=units[pc+2]
            if branch>=0x8000: branch-=0x10000
            controls[key]=pc+1+branch
        if set(controls)!={1,2,3}:raise ValueError("unexpected dispatch keys")
        target=controls[2]
        if units[target]&255!=0x54 or field(units[target+1])!=(TARGET,"this$0"):
            raise ValueError("unrecognized handler case prologue")
        if units[target+2]&255 not in (0x6e,0x70,0x74,0x76):
            raise ValueError("unrecognized handler invoke")
        called=method(units[target+3])
        if called!=(SERVICES,"updateForegroundApps"):raise ValueError("what=2 did not reach expected function")
        return {"what":2,"codeUnitOffset":target,"caller":TARGET+"->handleMessage","callee":list(called),"dexSha256":hashlib.sha256(data).hexdigest()}
    return None
def main(p):
    digest=hashlib.sha256(p.read_bytes()).hexdigest()
    if digest!=EXPECTED: raise ValueError("unexpected services.jar")
    with zipfile.ZipFile(p) as z:
        rows=[(n,dispatch(z.read(n))) for n in z.namelist() if n.startswith("classes") and n.endswith(".dex")]
    found=[(n,m) for n,m in rows if m]
    if len(found)!=1:raise ValueError("missing or duplicate class")
    n,result=found[0]
    print(json.dumps({"servicesJarSha256":digest,"dexMember":n,**result},indent=2))
if __name__=="__main__": main(Path(sys.argv[1]))
