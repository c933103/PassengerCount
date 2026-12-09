import contextlib
import hashlib
import io
import json
import os
from collections import OrderedDict
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
import zipfile

BLOCK = 4 * 1024 * 1024
MAX_NETWORK = 640 * 1024 * 1024
MAX_EXTRACT = 2 * 1024 * 1024 * 1024
# APK prerequisites reached recursively from the official R10 cts plan XML.
PLAN_APK_SHA256 = {
    'android-cts/testcases/CtsPreconditions/x86_64/CtsPreconditions.apk':
        'f0889d67b1e05b585fc00ef8924dc6070958bfb701efc3b4a7e10b007e4fad9f',
    'android-cts/testcases/CtsDeviceInfo/x86_64/CtsDeviceInfo.apk':
        '817daae059e00e8670055a455332cecca16d449a08e2f775ee6a8a27ae846945',
}


class RangeArchive(io.RawIOBase):
    def __init__(self, url, opener=urlopen, origin='https://dl.google.com'):
        self.url, self.opener, self.origin = url, opener, origin
        self.pos, self.network = 0, 0
        self.cache = OrderedDict()
        self.validator = None
        self.validator_header = None
        content, parts, headers = self.response(0, 0)
        assert len(content) == 1
        self.size = int(parts[2])
        etag = headers.get('ETag')
        if etag and not etag.startswith('W/'):
            self.validator, self.validator_header = etag, 'ETag'
        else:
            self.validator, self.validator_header = headers.get('Last-Modified'), 'Last-Modified'
        assert self.validator, 'Official server supplied no stable archive validator'

    def response(self, start, end):
        headers = {'Range':f'bytes={start}-{end}', 'Accept-Encoding':'identity'}
        if self.validator:
            headers['If-Range'] = self.validator
        with self.opener(Request(self.url, headers=headers), timeout=40) as r:
            p = urlsplit(r.geturl())
            assert f'{p.scheme}://{p.netloc}' == self.origin, 'Unexpected archive source'
            assert r.status == 206, f'Archive server did not honor bounded range ({r.status})'
            m = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', r.headers.get('Content-Range', ''))
            assert m and (int(m[1]), int(m[2])) == (start, end), 'Unexpected archive byte range'
            if self.validator:
                assert self.validator == r.headers.get(self.validator_header), 'Archive validator changed'
                assert int(m[3]) == self.size, 'Archive length changed'
            count = end-start+1
            self.network += count
            assert self.network <= MAX_NETWORK, 'CTS module extraction exceeded network budget'
            data = r.read(count+1)
            assert len(data) == count, 'Incomplete archive byte range'
            return data, m.groups(), r.headers

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos
    def seek(self, offset, whence=os.SEEK_SET):
        base = {os.SEEK_SET:0,os.SEEK_CUR:self.pos,os.SEEK_END:self.size}[whence]
        if base+offset < 0: raise OSError('negative archive offset')
        self.pos = base+offset
        return self.pos

    def read(self, size=-1):
        stop=min(self.size,self.pos+size) if size>=0 else self.size
        if self.pos>=stop:return b''
        assert stop-self.pos <= MAX_NETWORK, 'Unbounded ZIP read'
        parts=[]
        while self.pos<stop:
            block = self.pos//BLOCK
            start = block*BLOCK
            if block not in self.cache:
                self.cache[block] = self.response(start,min(self.size-1,start+BLOCK-1))[0]
                if len(self.cache)>4: self.cache.popitem(last=False)
            self.cache.move_to_end(block)
            end=min(stop,start+len(self.cache[block]))
            parts.append(self.cache[block][self.pos-start:end-start])
            self.pos=end
        return b''.join(parts)

def selected(path):
    p=PurePosixPath(path)
    if p.is_absolute() or '..' in p.parts or '\\' in path or len(p.parts)<2 or p.parts[0]!='android-cts':
        return False
    parts=p.parts[1:]
    return (path in PLAN_APK_SHA256 or parts[0]=='tools' or
            parts[0]=='testcases' and len(parts)>1 and
            (parts[1]=='CtsAppTestCases' or
             len(parts)==2 and (parts[1].endswith('.config') or parts[1].startswith('CtsAppTestCases.'))))

def extract(url,dest,receipt,opener=urlopen,origin='https://dl.google.com'):
    dest=Path(dest)
    items=[]
    with RangeArchive(url,opener,origin) as remote, zipfile.ZipFile(remote) as z:
        entries=[x for x in z.infolist() if selected(x.filename) and not x.is_dir()]
        assert any(x.filename=='android-cts/tools/cts-tradefed' for x in entries)
        assert PLAN_APK_SHA256.keys() <= {x.filename for x in entries}, 'An official CTS plan prerequisite APK is missing'
        assert any(re.search(r'/CtsAppTestCases\.config$',x.filename) for x in entries), 'Exact module config missing'
        assert any(re.search(r'/CtsAppTestCases\.apk$',x.filename) for x in entries), 'Exact module APK missing'
        assert sum(x.file_size for x in entries)<=MAX_EXTRACT, 'Selected files exceed disk budget'
        assert len({x.filename for x in entries})==len(entries), 'Duplicate archive path'
        for x in entries:
            mode=x.external_attr>>16
            assert not stat.S_ISLNK(mode), 'Unexpected symlink in selected paths'
            p=dest.joinpath(*PurePosixPath(x.filename).parts)
            p.parent.mkdir(parents=True,exist_ok=True)
            digest=hashlib.sha256()
            with z.open(x) as r,p.open('xb') as w:
                while b:=r.read(1024*1024): w.write(b);digest.update(b)
            p.chmod(0o755 if mode&0o111 else 0o644)
            sha256=digest.hexdigest()
            if x.filename in PLAN_APK_SHA256:
                assert sha256==PLAN_APK_SHA256[x.filename], 'Official CTS plan prerequisite fingerprint differs'
            items.append(dict(path=x.filename,size=x.file_size,sha256=sha256))
        result=dict(url=url,objectBytes=remote.size,receivedBytes=remote.network,
                    validator=remote.validator,selected=items,scope='selected archive members, not a whole-archive hash')
    Path(receipt).write_text(json.dumps(result,indent=2)+'\n')
    print(f"Selected {len(items)} CTS files, received {result['receivedBytes']} of {result['objectBytes']} bytes")
if __name__=='__main__':
    extract(*sys.argv[1:])
