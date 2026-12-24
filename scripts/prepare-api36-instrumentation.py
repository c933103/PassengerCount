#!/usr/bin/env python3
"""Diagnostic-only compile source; preserve original API35 source and all assertions."""
import hashlib,pathlib,shutil,sys
J='12577b5349c3ac3bae348e3858c1ff189010ade8'
B='c3e491b55c83fc937f5d697c38cef124c370bded'
OLD=b'check(android.os.Build.VERSION.SDK_INT == 35, "bounded API35 runtime");'
NEW=b'check(android.os.Build.VERSION.SDK_INT == 35 || android.os.Build.VERSION.SDK_INT == 36, "bounded API35/API36 diagnostic runtime");'
OLD_BUILD=b'"$ROOT/tests/android/"*.java'
NEW_BUILD=b'"$ROOT/tests/android-api36-contrast/"*.java'
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def replace_exact(raw,expected,old,new):
 if blob(raw)!=expected or raw.count(old)!=1:raise ValueError('unqualified source')
 out=raw.replace(old,new,1)
 assert out.replace(new,old,1)==raw
 return out
def prepare(root):
 src=root/'tests/android'; p=src/'JournalLifecycleInstrumentation.java'
 build=root/'scripts/build-android-tests.sh'
 new=replace_exact(p.read_bytes(),J,OLD,NEW)
 newbuild=replace_exact(build.read_bytes(),B,OLD_BUILD,NEW_BUILD)
 dest=root/'tests/android-api36-contrast'; generated=root/'scripts/build-android-tests.api36-contrast.generated.sh'
 if dest.exists() or generated.exists():raise ValueError('diagnostic paths already exist')
 shutil.copytree(src,dest)
 (dest/p.name).write_bytes(new)
 with generated.open('xb') as f:f.write(newbuild)
 for a in src.iterdir():
  if a.is_file() and a.name!=p.name:assert a.read_bytes()==(dest/a.name).read_bytes()
 assert blob(p.read_bytes())==J and blob(build.read_bytes())==B
 print('Original Java and build files unchanged; isolated diagnostic-only copy generated')
if __name__=='__main__':prepare(pathlib.Path(sys.argv[1]).resolve())
