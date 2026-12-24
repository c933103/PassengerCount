#!/usr/bin/env python3
"""Validate same-run triggered artifact and stage only the five immutable receipts.
This is diagnostic provenance only, not a permission or acceptance gate change.
"""
import hashlib, json, pathlib, re, shutil, sys
from hashlib import sha256

def stage(source, dest, head, tree, expected_target, expected_fixture):
    # Stage nothing until all input gates pass. Source and destination separate.
    source, dest = pathlib.Path(source), pathlib.Path(dest)
    names=('apk-sha256.txt','device-fingerprint.txt','source.txt','race-trigger-slot.json','race-first-services-timing.json')
    def read(name):
        p=source/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size>65536: raise ValueError('invalid receipt '+name)
        return p.read_bytes()
    contents={n:read(n) for n in names}
    if contents['source.txt']!=f'{head}\n{tree}\n'.encode(): raise ValueError('source head/tree mismatch')
    pairs=contents['apk-sha256.txt'].decode().strip().splitlines()
    if len(pairs)!=2:raise ValueError('APK count')
    for line,h,filename in zip(pairs,(expected_target,expected_fixture),('PassengerCount.apk','PassengerCount-lifecycle-tests.apk')):
        if not re.fullmatch(re.escape(h)+r'  .*/'+re.escape(filename),line): raise ValueError('APK receipt mismatch')
    if not re.fullmatch(rb'[^/\s]+/[^/\s]+/[^:\s]+:[^/\s]+/[^/\s]+/[^:\s]+:[^/\s]+/[^\s]+\r?\n?',contents['device-fingerprint.txt']): raise ValueError('fingerprint')
    r=json.loads(read('race-result.json'))
    if r['outcome'] not in ('automatic-restart-denied','foreground-restored') or not r['interleaved'] or r['oldPid']==r['newPid']:raise ValueError('trigger not observed')
    for name in ('log','services'):
        e=r['evidence'][name]; path=pathlib.PurePosixPath(e['path'])
        if path.is_absolute() or '..' in path.parts or len(path.parts)!=2 or not path.parts[0].startswith('race-observation.'): raise ValueError('bad observation path')
        p=source/path
        if p.is_symlink() or p.parent.is_symlink() or p.stat().st_size!=e['bytes'] or sha256(p.read_bytes()).hexdigest()!=e['sha256']:raise ValueError('observation digest mismatch')
        if pathlib.Path(str(p)+'.exit-code.txt').read_text().strip()!='0' or pathlib.Path(str(p)+'.stderr').stat().st_size!=0:raise ValueError('incomplete capture')
    if read('race-process-scope.txt')!=b'ALL_PACKAGE_PROCESSES_ABSENT before_helper=true\n' or read('race-absent-pids.exit-code.txt')!=b'1\n' or read('race-absent-pids.txt') or read('race-absent-pids.stderr'):raise ValueError('triggered full absence not witnessed')
    slot=json.loads(contents['race-trigger-slot.json']); first=json.loads(contents['race-first-services-timing.json'])
    if (slot.get('kind')!='host-timing-observation-not-acceptance' or slot.get('clock')!='time.monotonic_ns' or slot.get('mode')!='triggered' or slot.get('status')!='measured' or slot.get('captureExitCode')!=0 or not 0<=slot['elapsedNs']<=10_000_000_000 or not 0<slot['verifiedAbsenceNs']<=slot['slotStartNs']<=slot['slotEndNs'] or slot['elapsedNs']!=slot['slotEndNs']-slot['slotStartNs']): raise ValueError('invalid triggered timing')
    if (first.get('kind')!=slot['kind'] or first.get('clock')!=slot['clock'] or first.get('mode')!='triggered' or first.get('status')!='measured' or first['verifiedAbsenceNs']!=slot['verifiedAbsenceNs'] or not slot['slotEndNs']<=first['firstServicesStartNs']<=first['firstServicesEndNs'] or first['elapsedFromAbsenceNs']!=first['firstServicesStartNs']-first['verifiedAbsenceNs'] or not 0<=first['elapsedFromAbsenceNs']<=10_000_000_000 or first['gapAfterSlotNs']!=first['firstServicesStartNs']-slot['slotEndNs'] or first['servicesElapsedNs']!=first['firstServicesEndNs']-first['firstServicesStartNs'] or first.get('slotEvidence',{}).get('bytes')!=len(contents['race-trigger-slot.json']) or first.get('slotEvidence',{}).get('sha256')!=sha256(contents['race-trigger-slot.json']).hexdigest()): raise ValueError('invalid first-services timing')
    dest.mkdir(parents=True,exist_ok=True)
    if any((dest/n).exists() for n in names): raise ValueError('refuse overwrite of existing receipts')
    for n,b in contents.items(): (dest/n).write_bytes(b)
    return {'kind':'triggered-same-run-receipt-staging-not-acceptance','sourceHead':head,'sourceTree':tree,'triggeredOutcome':r['outcome'],'files':{n:{'bytes':len(b),'sha256':sha256(b).hexdigest()} for n,b in contents.items()}}
if __name__=='__main__':
    print(json.dumps(stage(*sys.argv[1:]),indent=2))
