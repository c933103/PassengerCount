"""Fetch pinned dependencies once, and derive the disposable fixture helper."""
import hashlib, pathlib, re, subprocess, sys

src, dst, dependencies, receipt = map(pathlib.Path, sys.argv[1:])
raw = src.read_bytes()
assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == "20d4f672b088f77f3a473d7ecbbf0dba70823194"
source = raw.decode()
old = 'fetch() { curl -fLsS --retry 2 --max-time 45 "$1" -o "$E/lib/$2"; printf \'%s  %s\\n\' "$3" "$E/lib/$2" | sha256sum -c -; }'
new = 'fetch() { cp -- "${PC_FIXTURE_DEPENDENCIES:?}/$2" "$E/lib/$2"; printf \'%s  %s\\n\' "$3" "$E/lib/$2" | sha256sum -c -; }'
assert source.count(old) == 1
derived = source.replace(old,new,1)
assert derived.replace(new,old,1).encode() == raw
deps = re.findall(r"^fetch (https://[^ ]+) ([a-z0-9-]+\.jar) ([a-f0-9]{64})$", source, re.M)
assert len(deps) == 3
dependencies.mkdir(parents=True,exist_ok=True)
for url, name, sha in deps:
    path = dependencies / name
    if not path.is_file():
        tmp = path.with_suffix(".pending")
        subprocess.run(["curl","-fLsS","--retry","3","--retry-max-time","180","--max-time","60",url,"-o",str(tmp)],check=True)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != sha:
            raise ValueError("Downloaded digest mismatch: " + name)
        tmp.replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError("Cached digest mismatch: " + name)
receipt.write_text("".join(f"{sha}  {name}  {url}\n" for url,name,sha in deps))
dst.write_text(derived)
