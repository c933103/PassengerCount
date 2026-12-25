#!/usr/bin/env python3
"""Run a diagnostic-only official API37.2 image contrast with unchanged acceptance checks."""
from pathlib import Path
import argparse, importlib.util, hashlib, json, re, xml.etree.ElementTree as ET

PRIOR = Path(__file__).with_name('prepare-api35-image-contrast.py')
if hashlib.sha1(b'blob '+str(PRIOR.stat().st_size).encode()+b'\0'+PRIOR.read_bytes()).hexdigest() != '2720e5410d5477ca410341ae8c89372458116732':
    raise ValueError('qualified image selector changed')
spec = importlib.util.spec_from_file_location('prior', PRIOR)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
VARIANTS = {'api37.2-google-apis': ('android-37.2', '8')}
LAUNCH = '-gpu swiftshader_indirect -accel on > "$OUT/emulator.txt"'
PROPS = ('ro.build.version.sdk', 'ro.build.version.sdk_full', 'ro.build.version.release', 'ro.build.version.incremental', 'ro.build.version.security_patch', 'ro.build.fingerprint',
         'ro.build.version.extensions.r', 'ro.build.version.extensions.s',
         'ro.build.version.extensions.t', 'ro.build.version.extensions.u', 'ro.build.version.extensions.v', 'ro.build.version.extensions.b')

def select(variant):
    api, rev = VARIANTS[variant]
    return f'system-images;{api};google_apis;x86_64', f'system-images/{api}/google_apis/x86_64', rev

def render(source, variant):
    pkg, folder, _ = select(variant)
    text = prior.render(source, 'google-apis').decode()
    assert text.count(prior.IMAGE)==1 and text.count(prior.DIRECTORY)==3
    text=text.replace(prior.IMAGE,pkg).replace(prior.DIRECTORY,folder)
    text=text.replace('prepare-api35-image-contrast.py" verify','prepare-api37-stock-contrast.py" verify')
    assert text.count(LAUNCH)==text.count(prior.FINGERPRINT)==1
    text=text.replace(LAUNCH,'-memory 4096 '+LAUNCH)
    properties='\n'.join(f'printf "%s=" "{p}"; adb shell getprop {p} | tr -d \'\\r\'' for p in PROPS)
    text=text.replace(prior.FINGERPRINT,prior.FINGERPRINT+'\n'+
        'adb shell cat /proc/meminfo > "$OUT/guest-before-install-meminfo.txt"\n'
        '{\n'+properties+'\n} > "$OUT/guest-before-install-properties.txt"\n'
        'python3 "$ROOT/scripts/prepare-api37-stock-contrast.py" verify-guest "$PASSENGER_IMAGE_VARIANT" "$OUT" "$OUT/extension-guest-identity.json"')
    # Only the expected SDK and explanatory platform labels change.
    old=source.decode()
    sdk_check='== 35 ]]'
    assert text.count(sdk_check)==1
    text=text.replace(sdk_check,'== 37 ]]').replace('API35','API37.2')
    page='grep -Eq \"^[0-9]+[[:space:]]*$\" \"$OUT/device-page-size.txt\"'
    assert text.count(page)==1
    text=text.replace(page, 'grep -Eq \"^4096[[:space:]]*$\" \"$OUT/device-page-size.txt\"')
    if text[text.index(prior.ACCEPTANCE):]!=old[old.index(prior.ACCEPTANCE):].replace('API35','API37.2'):
        raise ValueError('original acceptance changed')
    return text.encode()

def validate_image(variant, path):
    pkg, _, revision=select(variant)
    path=Path(path)
    xml=(path/'package.xml').read_bytes()
    root=ET.fromstring(xml)
    nodes=[e for e in root.iter() if prior.local_name(e.tag)=='localPackage']
    if len(nodes)!=1 or nodes[0].get('path')!=pkg:
        raise ValueError('incorrect installed package')
    levels=[e.text for e in nodes[0].iter() if prior.local_name(e.tag)=='api-level']
    if levels != ['37.2']: raise ValueError('incorrect full API level in installed package metadata')
    rev=[e for e in nodes[0] if prior.local_name(e.tag)=='revision']
    if len(rev)!=1: raise ValueError('missing unique revision')
    fields={prior.local_name(e.tag):(e.text or '').strip() for e in rev[0]}
    if fields.get('major')!=revision or any(fields.get(k,'0')!='0' for k in ('minor','micro','preview')):
        raise ValueError('package revision mismatch')
    props=(path/'source.properties').read_bytes()
    vals={}
    for line in props.decode().splitlines():
        if '=' not in line or line.lstrip().startswith('#'): continue
        k,v=map(str.strip,line.split('=',1))
        if k in vals: raise ValueError('duplicate property')
        vals[k]=v
    if vals.get('AndroidVersion.ApiLevel') not in ('37','37.2') or vals.get('SystemImage.Abi')!='x86_64' or vals.get('Pkg.Revision') not in (revision,revision+'.0.0'):
        raise ValueError('API/ABI/revision mismatch')
    system=path/'system.img'
    if not system.is_file() or system.stat().st_size<=0: raise ValueError('no system image')
    return {'variant':variant,'package':pkg,'revision':revision,'systemImageBytes':system.stat().st_size,
            'packageXmlSha256':hashlib.sha256(xml).hexdigest(),'sourcePropertiesSha256':hashlib.sha256(props).hexdigest(),
            'reportedExtensionLevel':vals.get('AndroidVersion.ExtensionLevel')}

def validate_guest(variant, path):
    select(variant)
    path=Path(path)
    raw=(path/'guest-before-install-properties.txt').read_text()
    props={}
    for line in raw.splitlines():
        if '=' not in line: raise ValueError('invalid getprop receipt')
        key,value=line.split('=',1)
        if key in props: raise ValueError('duplicate getprop')
        props[key]=value.strip()
    if set(props)!=set(PROPS) or props['ro.build.version.sdk']!='37' or not props['ro.build.fingerprint']:
        raise ValueError('unexpected guest API or missing fingerprint')
    mem=(path/'guest-before-install-meminfo.txt').read_text()
    matches=re.findall(r'^MemTotal:\s+(\d+)\s+kB\s*$',mem,re.M)
    if len(matches)!=1 or not 3200*1024<=int(matches[0])<=4096*1024:
        raise ValueError('guest outside fixed 4096 MiB allocation band')
    # Extension level is an observation, not a guarantee of framework changes.
    levels={k:v for k,v in props.items() if '.extensions.' in k}
    return {'variant':variant,'properties':props,'extensionProperties':levels,
            'requestedMiB':4096,'observedMemTotalKiB':int(matches[0])}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=('prepare','verify','verify-guest'))
    p.add_argument('variant',choices=VARIANTS)
    p.add_argument('source',type=Path)
    p.add_argument('dest',type=Path)
    a=p.parse_args()
    if a.mode=='prepare': data=render(a.source.read_bytes(),a.variant)
    else: data=(json.dumps((validate_image if a.mode=='verify' else validate_guest)(a.variant,a.source),indent=2)+'\n').encode()
    with a.dest.open('xb') as f: f.write(data)

if __name__=='__main__':main()
