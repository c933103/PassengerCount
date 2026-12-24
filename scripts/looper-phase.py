#!/usr/bin/env python3
"""Bounded stock-guest LooperStats phase counters; not a call-stack or acceptance proof."""
import argparse, csv, hashlib, io, json, pathlib, subprocess, time
HEADER=['work_source_uid','thread_name','handler_class','message_name','is_interactive','message_count','recorded_message_count','total_latency_micros','max_latency_micros','total_cpu_micros','max_cpu_micros','recorded_delay_message_count','total_delay_millis','max_delay_millis','exception_count']
SETTING='enabled=true,sampling_interval=1,ignore_battery_status=true'
def parse(s):
    lines=s.splitlines()
    index=next((i for i,l in enumerate(lines) if l==','.join(HEADER)),None)
    if index is None:raise ValueError('missing exact LooperStats header')
    result=[]; total=0; total_recorded=0; bad=0; special={}; rows=0
    for r in csv.DictReader(io.StringIO('\n'.join(lines[index:]))):
        if None in r or any(r.get(k)is None for k in HEADER):bad+=1;continue
        try:
            count=int(r['message_count']); recorded=int(r['recorded_message_count'])
            if count<0 or recorded<0 or recorded>count:raise ValueError()
        except ValueError:bad+=1;continue
        total+=count; total_recorded+=recorded; rows+=1
        if r['message_name'] in ('OVERFLOW','HASH_COLLISION'):
            special[r['message_name']]=special.get(r['message_name'],0)+count
        if r['handler_class']=='com.android.server.am.ActiveServices$ServiceMap' or r['handler_class']=='com.android.server.am.ActivityManagerService$MainHandler' or r['thread_name']=='ActivityManager':
            result.append(r)
    return {'startTime':next((v.split(': ',1)[1] for v in lines[:index] if v.startswith('Start time: ')),None),'totalMessages':total,'recordedMessages':total_recorded,'invalidRows':bad,'rows':rows,'specialCounts':special,'targetRows':result,'positiveControl':total>0 and total==total_recorded and bad==0 and not any(special.values())}
def run(mode, adb, serial, out):
    if serial!='emulator-5556':raise ValueError('only disposable guest')
    out.mkdir(parents=True,exist_ok=True); saved=out/'original.json'
    def sh(*a):
        try:
            p=subprocess.run([adb,'-s',serial,'shell',*a],capture_output=True,text=True,timeout=8)
            return {'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
        except (subprocess.TimeoutExpired,OSError) as e:return {'exit':124,'stdout':'','stderr':str(e)}
    if mode=='start':
        old=sh('settings','get','global','looper_stats');saved.write_text(json.dumps(old))
        if old['exit']!=0:return 2
        # Only the test guest's diagnostic observer is configured. Do not touch battery/FGS policy.
        put=sh('settings','put','global','looper_stats',SETTING)
        read=sh('settings','get','global','looper_stats')
        (out/'setup.json').write_text(json.dumps({'put':put,'read':read}))
        return 0 if put['exit']==read['exit']==0 and read['stdout'].strip()==SETTING else 2
    def capture(label):
        receipt={'hostBeforeNs':time.time_ns()}
        d=sh('dumpsys','looper_stats'); receipt['dumpExit']=d['exit'];receipt['hostAfterNs']=time.time_ns()
        data=d['stdout'].encode()
        raw=out/(label+'.csv');raw.write_bytes(data)
        receipt['raw']={'name':raw.name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
        if d['exit']==0:
            try:receipt.update(parse(d['stdout']))
            except ValueError as e:receipt['error']=str(e)
        else:receipt['error']=d['stderr']
        return receipt
    receipt={}
    try:
        if mode in ('split-before','full-before'):
            prior=capture(mode+'-pre-reset')
            # Reset only observer counters on this disposable test guest, not any app/OS policy.
            reset=sh('cmd','looper_stats','reset')
            (out/(mode+'-pre-reset.json')).write_text(json.dumps(prior,indent=2)+'\n')
            receipt=capture(mode)
            receipt['reset']=reset
            receipt['resetQualified']=reset['exit']==0 and prior.get('dumpExit')==0 and prior.get('invalidRows')==0 and prior.get('startTime') is not None and receipt.get('dumpExit')==0 and receipt.get('invalidRows')==0 and receipt.get('totalMessages')==receipt.get('recordedMessages') and receipt.get('startTime') is not None and (receipt.get('startTime')!=prior.get('startTime') or receipt.get('totalMessages',0)<prior.get('totalMessages',0)) and not any(receipt.get('specialCounts',{}).values())
        else:
            receipt=capture(mode)
    finally:
        if mode=='finish' and saved.exists():
            old=json.loads(saved.read_text())
            if old['exit']==0:
                value=old['stdout'].strip()
                receipt['restore']=sh('settings','delete','global','looper_stats') if value=='null' else sh('settings','put','global','looper_stats',value)
                receipt['restoredReadback']=sh('settings','get','global','looper_stats')
                receipt['restored']=receipt['restore']['exit']==receipt['restoredReadback']['exit']==0 and receipt['restoredReadback']['stdout'].strip()==value
        (out/(mode+'.json')).write_text(json.dumps(receipt,indent=2)+'\n')
    return 0 if (receipt.get('resetQualified') if mode in ('split-before','full-before') else receipt.get('positiveControl')) and (mode!='finish' or receipt.get('restored')) else 2
def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['start','split-before','split-after','full-before','finish']);p.add_argument('--adb',required=True);p.add_argument('--serial',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args();raise SystemExit(run(a.mode,a.adb,a.serial,a.out))
if __name__=='__main__':main()
