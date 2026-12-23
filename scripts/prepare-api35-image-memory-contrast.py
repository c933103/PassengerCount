#!/usr/bin/env python3
"""Generate the original installed gate with only image and RAM contrast."""
from pathlib import Path
import argparse, hashlib, importlib.util, json, re

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE / 'prepare-api35-image-contrast.py'
PREVIOUS_BLOB = '2720e5410d5477ca410341ae8c89372458116732'
VARIANTS = ('google-play', 'google-apis-16k')
RAM = (2560, 4096)
EMULATOR_LAUNCH = '-gpu swiftshader_indirect -accel on > "$OUT/emulator.txt"'
MEMORY_POINT = 'adb shell getprop ro.build.fingerprint > "$OUT/device-fingerprint.txt"'

def blob(b):
    return hashlib.sha1(b'blob ' + str(len(b)).encode() + b'\0' + b).hexdigest()

def previous():
    if blob(PREVIOUS.read_bytes()) != PREVIOUS_BLOB:
        raise ValueError('prior qualified image generator mismatch')
    spec = importlib.util.spec_from_file_location('image_contrast', PREVIOUS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def validate_memory(raw, requested):
    if requested not in RAM:
        raise ValueError('unsupported memory arm')
    fields = re.findall(r'^MemTotal:\s+(\d+)\s+kB\s*$', raw, re.M)
    if len(fields) != 1:
        raise ValueError('missing unique guest MemTotal')
    total = int(fields[0])
    # Physical guest RAM is smaller than the requested emulator RAM due to
    # reservations. Disjoint bands reject a silently unchanged RAM allocation.
    lo, hi = {2560:(2048, 2560), 4096:(3200,4096)}[requested]
    if not lo * 1024 <= total <= hi * 1024:
        raise ValueError(f'guest MemTotal {total} kB outside requested-arm band')
    return {'requested_mib':requested,'observed_memtotal_kib':total,
            'permitted_mib_band':[lo,hi]}

def render(source, variant, requested):
    if variant not in VARIANTS or requested not in RAM:
        raise ValueError('unsupported image or RAM arm')
    old = previous()
    text = old.render(source, variant).decode('utf-8')
    if text.count(EMULATOR_LAUNCH) != 1 or text.count(MEMORY_POINT) != 1:
        raise ValueError('ambiguous target insertion')
    text = text.replace(EMULATOR_LAUNCH, f'-memory {requested} '+EMULATOR_LAUNCH)
    # Only before APK installation; do not add race-time ADB sampling.
    text = text.replace(MEMORY_POINT, MEMORY_POINT+'\n'+
        'cat /proc/meminfo > "$OUT/host-before-install-meminfo.txt"\n'+
        'adb shell cat /proc/meminfo > "$OUT/guest-before-install-meminfo.txt"\n'+
        'python3 "$ROOT/scripts/prepare-api35-image-memory-contrast.py" verify-memory '+
        f'{requested} "$OUT/guest-before-install-meminfo.txt" "$OUT/memory-contrast-identity.json"')
    original = source.decode('utf-8')
    if text[text.index(old.ACCEPTANCE):] != original[original.index(old.ACCEPTANCE):]:
        raise ValueError('original install-through-acceptance changed')
    return text.encode('utf-8')

def main():
    cli=argparse.ArgumentParser()
    sub=cli.add_subparsers(dest='mode',required=True)
    p=sub.add_parser('prepare')
    p.add_argument('variant',choices=VARIANTS)
    p.add_argument('memory',type=int,choices=RAM)
    p.add_argument('source',type=Path)
    p.add_argument('dest',type=Path)
    q=sub.add_parser('verify-memory')
    q.add_argument('memory',type=int,choices=RAM)
    q.add_argument('source',type=Path)
    q.add_argument('dest',type=Path)
    a=cli.parse_args()
    data=render(a.source.read_bytes(),a.variant,a.memory) if a.mode=='prepare' else (json.dumps(validate_memory(a.source.read_text(),a.memory),indent=2)+'\n').encode()
    with a.dest.open('xb') as f:f.write(data)

if __name__=='__main__':main()
