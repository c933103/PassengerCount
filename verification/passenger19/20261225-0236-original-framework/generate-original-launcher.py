"""Copy the exact original gate; add only disposable framework fixture setup."""
import hashlib, sys
from pathlib import Path
def git_sha(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
src,dst=map(Path,sys.argv[1:])
raw=src.read_bytes()
assert git_sha(raw)=="df900a591122c31c94c73a5345a44db39327c44c"
s=raw.decode()
needle='-no-boot-anim -no-snapshot \\'
hook='if adb shell pm path "$PACKAGE" | grep -q'
assert s.count(needle)==1 and s.count(hook)==1
s=s.replace(needle,'-no-boot-anim -no-snapshot -writable-system \\',1)
s=s.replace(hook,'bash "${PC_FIXTURE_SOURCE:?}/apply-test-framework.sh" "$ADB" "$SERIAL" 35 "${PC_PATCH_MODE:?}" "$OUT" "$PC_FIXTURE_SOURCE"\n'+hook,1)
assert s.replace('-no-boot-anim -no-snapshot -writable-system \\',needle,1).replace('bash "${PC_FIXTURE_SOURCE:?}/apply-test-framework.sh" "$ADB" "$SERIAL" 35 "${PC_PATCH_MODE:?}" "$OUT" "$PC_FIXTURE_SOURCE"\n','',1).encode()==raw
dst.write_text(s)
