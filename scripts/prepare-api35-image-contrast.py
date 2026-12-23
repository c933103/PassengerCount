#!/usr/bin/env python3
"""Produce an isolated test copy from the exact original acceptance script."""
from pathlib import Path
import argparse, hashlib, json, xml.etree.ElementTree as ET

BASE_BLOB = "df900a591122c31c94c73a5345a44db39327c44c"
VARIANTS = {
    "google-apis": ("google_apis", "9"),
    "aosp-default": ("default", "2"),
    "google-play": ("google_apis_playstore", "9"),
    "google-apis-16k": ("google_apis_ps16k", "5"),
}
IMAGE = "system-images;android-35;google_apis;x86_64"
DIRECTORY = "system-images/android-35/google_apis/x86_64"
BEFORE_EMULATOR = 'if ! "$EMULATOR" -version > "$OUT/emulator-version.txt" 2>&1; then'
BEFORE_ACCEL = 'if ! "$EMULATOR" -accel-check > "$OUT/acceleration.txt" 2>&1; then'
FINGERPRINT = 'adb shell getprop ro.build.fingerprint > "$OUT/device-fingerprint.txt"'
ACCEPTANCE = 'if adb shell pm path "$PACKAGE" | grep -q \'^package:\'; then'

def blob(b):
    return hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()

def select(variant):
    tag, revision = VARIANTS[variant]
    return f"system-images;android-35;{tag};x86_64", f"system-images/android-35/{tag}/x86_64", revision

def render(source, variant):
    if blob(source) != BASE_BLOB:
        raise ValueError("original acceptance script is not the qualified integration blob")
    img, path, _ = select(variant)
    text=source.decode("utf-8")
    assert text.count(IMAGE)==1 and text.count(DIRECTORY)==2
    assert text.count(BEFORE_EMULATOR)==1 and text.count(BEFORE_ACCEL)==1 and text.count(FINGERPRINT)==1
    text=text.replace(IMAGE,img).replace(DIRECTORY,path)
    text=text.replace(BEFORE_EMULATOR,
        'python3 "$ROOT/scripts/prepare-api35-image-contrast.py" verify "$PASSENGER_IMAGE_VARIANT" '
        f'"$ANDROID_HOME/{path}" "$OUT/image-contrast-identity.json"\n'+BEFORE_EMULATOR)
    text=text.replace(BEFORE_ACCEL,
        'grep -Fq "Android emulator version 37.3.10.0 (build_id 16970787)" "$OUT/emulator-version.txt" || '
        '{ echo "IMAGE_CONTRAST_EMULATOR_MISMATCH" | tee "$OUT/blocker.txt"; exit 2; }\n'+BEFORE_ACCEL)
    text=text.replace(FINGERPRINT,FINGERPRINT+'\n'+
        'adb shell getconf PAGE_SIZE > "$OUT/device-page-size.txt"\n'
        'grep -Eq "^[0-9]+[[:space:]]*$" "$OUT/device-page-size.txt"\n')
    baseline=source.decode("utf-8")
    assert text[text.index(ACCEPTANCE):] == baseline[baseline.index(ACCEPTANCE):], "original installed test body changed"
    return text.encode("utf-8")

def local_name(s):
    return s.rsplit("}",1)[-1]

def validate_image(variant, directory):
    package, _, revision=select(variant)
    path=Path(directory)
    metadata=(path/"package.xml").read_bytes()
    root=ET.fromstring(metadata)
    nodes=[e for e in root.iter() if local_name(e.tag)=="localPackage"]
    if len(nodes)!=1 or nodes[0].get("path")!=package:
        raise ValueError("wrong package.xml localPackage identity")
    rev=[e for e in nodes[0] if local_name(e.tag)=="revision"]
    if len(rev)!=1:
        raise ValueError("missing unique package revision")
    parts={local_name(e.tag): (e.text or "").strip() for e in rev[0]}
    if parts.get("major")!=revision or any(parts.get(k,"0")!="0" for k in ("minor","micro","preview")):
        raise ValueError("package revision differs from selected official catalogue")
    props=(path/"source.properties").read_bytes()
    values={}
    for line in props.decode("utf-8").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        k,v=line.split("=",1)
        k,v=k.strip(),v.strip()
        if k in values:
            raise ValueError("duplicate source.properties key")
        values[k]=v
    if values.get("AndroidVersion.ApiLevel")!="35" or values.get("SystemImage.Abi")!="x86_64" or values.get("Pkg.Revision") not in (revision,revision+".0.0"):
        raise ValueError("source.properties API, ABI or revision mismatch")
    if not (path/"system.img").is_file() or (path/"system.img").stat().st_size<=0:
        raise ValueError("missing system image")
    return {"variant":variant,"package":package,"revision":revision,
            "packageXmlSha256":hashlib.sha256(metadata).hexdigest(),
            "sourcePropertiesSha256":hashlib.sha256(props).hexdigest(),
            "systemImageBytes":(path/"system.img").stat().st_size,
            "source":"official sdkmanager package selected on disposable runner"}

def main():
    cli=argparse.ArgumentParser()
    sub=cli.add_subparsers(dest="mode",required=True)
    for cmd in ("prepare","verify"):
        p=sub.add_parser(cmd)
        p.add_argument("variant",choices=VARIANTS)
        p.add_argument("source",type=Path)
        p.add_argument("dest",type=Path)
    args=cli.parse_args()
    if args.mode=="prepare":
        content=render(args.source.read_bytes(),args.variant)
    else:
        content=(json.dumps(validate_image(args.variant,args.source),indent=2)+"\n").encode()
    with args.dest.open("xb") as out:
        out.write(content)
if __name__=="__main__":
    main()
