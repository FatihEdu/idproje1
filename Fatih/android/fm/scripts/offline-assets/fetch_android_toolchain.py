#!/usr/bin/env python3
"""Installation-time, pinned Android tool downloads (Linux x86_64 builder)."""
import argparse
import hashlib
import json
import os
import urllib.request
import zipfile
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("destination",type=Path)
p.add_argument("--accept-sdk-license",action="store_true",help="Android SDK License: https://developer.android.com/studio/terms")
a=p.parse_args()
if not a.accept_sdk_license:p.error("Read the SDK license; pass --accept-sdk-license if accepted.")
root=Path(__file__).resolve().parents[2]
lock=json.loads((root/'third_party/android-toolchain.lock.json').read_text())
a.destination.mkdir(parents=True,exist_ok=True)
for key in ('platform','build_tools','ecj'):
 item=lock[key];path=a.destination/Path(item['url']).name
 if not path.exists():
  tmp=path.with_suffix('.download')
  with urllib.request.urlopen(item['url'],timeout=120) as src,tmp.open('wb') as dst:
   while data:=src.read(1024*1024):dst.write(data)
  os.replace(tmp,path)
 if hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:raise SystemExit('Checksum mismatch: '+path.name)
 if path.suffix=='.zip':
  with zipfile.ZipFile(path) as z:
   for name in z.namelist():
    if not (a.destination/'sdk'/name).resolve().is_relative_to((a.destination/'sdk').resolve()):raise SystemExit('Unsafe archive')
   z.extractall(a.destination/'sdk')
  if key=='build_tools':
   for name in ('aapt2','apksigner','zipalign'):
    f=a.destination/'sdk'/item['archive_root']/name
    f.chmod(f.stat().st_mode|0o111)
 print(key,'OK')
