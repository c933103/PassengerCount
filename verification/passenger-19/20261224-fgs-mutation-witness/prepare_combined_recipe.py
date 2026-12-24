#!/usr/bin/env python3
"""Augment the previous verified custom-guest recipe without editing stock tests."""
import argparse,hashlib,pathlib,shutil
p=argparse.ArgumentParser();p.add_argument('prior',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args()
src=a.prior;dst=a.output;assert not dst.exists()
pins={'build-and-analyze.sh':'07eb8f47c3be4efbd0243b3665115e9f8e5cd9e38f5fba5b842a4270c38d555c','make-diagnostic-harness.py':'283aed0c7bda94aaa537bdb2a1b759aadd0e2a8c47b21352a129114b9d0c506d','aosp-api35-r1-first-plan.patch':'94f0daa1b5233e5ade4a267ab13a8dae717d09e2e7b48228605f2809a47e3db2'}
for f,h in pins.items(): assert hashlib.sha256((src/f).read_bytes()).hexdigest()==h,f
shutil.copytree(src,dst)
shutil.copyfile(pathlib.Path(__file__).resolve().with_name('fgs-mutation-witness.patch'),dst/'fgs-mutation-witness.patch')
def unique(s,a,b):
 assert s.count(a)==1,(a,s.count(a));return s.replace(a,b,1)
f=dst/'build-and-analyze.sh';s=f.read_text()
s=unique(s,'diff --quiet HEAD -- services/core/java/com/android/server/am/ActiveServices.java;', 'diff --quiet HEAD -- services/core/java/com/android/server/am/ActiveServices.java services/core/java/com/android/server/am/ServiceRecord.java;')
s=unique(s,'git -C "$AOSP/frameworks/base" apply --check "$BUNDLE/aosp-api35-r1-first-plan.patch"', '''record="$AOSP/frameworks/base/services/core/java/com/android/server/am/ServiceRecord.java"
printf '%s  %s\\n' 53a72fff3f9273485be0868c2eb2d693cde60ef3f256b96780b1e03e199ed8ae "$record" | sha256sum -c
git -C "$AOSP/frameworks/base" apply --check "$BUNDLE/aosp-api35-r1-first-plan.patch"
git -C "$AOSP/frameworks/base" apply --check "$BUNDLE/fgs-mutation-witness.patch"''')
s=unique(s,'  git -C frameworks/base apply "$BUNDLE/aosp-api35-r1-first-plan.patch"', '''  git -C frameworks/base apply "$BUNDLE/aosp-api35-r1-first-plan.patch"
  git -C frameworks/base apply --check "$BUNDLE/fgs-mutation-witness.patch"
  git -C frameworks/base apply "$BUNDLE/fgs-mutation-witness.patch"''')
f.write_text(s)
f=dst/'make-diagnostic-harness.py';s=f.read_text()
needle='  echo \'CUSTOM_GUEST_TRACE_PROPERTY_UNSET\'; exit 2;\n}'
insert=needle+'''
adb shell setprop debug.pc.fgs_mutation true
[[ "$(adb shell getprop debug.pc.fgs_mutation | tr -d '\\\\r')" == true ]] || {
  echo 'CUSTOM_GUEST_MUTATION_TRACE_PROPERTY_UNSET'; exit 2;
}
'''
s=unique(s,needle,insert);f.write_text(s)
print('Prepared two-patch candidate and explicit property readback; original harness unchanged.')
