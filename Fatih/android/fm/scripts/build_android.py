#!/usr/bin/env python3
"""Compile against the real API17 stubs, produce DEX035 and a legacy v1 APK.

Requires Java17 runtime, Android SDK Platform17, Build-Tools35 and ECJ3.33.0.
SDK/JAR downloads are private toolchain assets, never application dependencies.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent


def run(args):
    print("+", " ".join(str(s) for s in args), flush=True)
    subprocess.run([str(s) for s in args], check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--android-jar", required=True, type=Path)
    p.add_argument("--build-tools", required=True, type=Path)
    p.add_argument("--ecj", required=True, type=Path)
    p.add_argument("--keystore", type=Path, help="Private keystore; otherwise create a local development key")
    args = p.parse_args()
    android, bt, ecj = args.android_jar.resolve(), args.build_tools.resolve(), args.ecj.resolve()
    out = ROOT / "android/fm-bridge/build"
    if out.exists():
        shutil.rmtree(out)
    (out / "classes").mkdir(parents=True)
    (out / "dex").mkdir()
    source = ROOT / "android/fm-bridge/app/src/main"
    manifest=ET.parse(source/'AndroidManifest.xml').getroot()
    namespace='{http://schemas.android.com/apk/res/android}'
    version=manifest.attrib[namespace+'versionName']
    history=json.loads((ROOT/'android/fm-bridge/icon-history.json').read_text())
    icon_hash=hashlib.sha256((source/'res/drawable-xhdpi/ic_launcher.png').read_bytes()).hexdigest()
    entry=history[version]
    if entry['launcher_sha256']!=icon_hash or entry['version_code']!=int(manifest.attrib[namespace+'versionCode']):
        raise RuntimeError('Icon identity must match this release')
    if any(v['launcher_sha256']==icon_hash for k,v in history.items() if k!=version):
        raise RuntimeError('Each new APK release needs a distinct icon')
    (out/'generated').mkdir()
    run([bt/'aapt2','compile','--dir',source/'res','-o',out/'resources.zip'])
    run([bt/'aapt2','link','-I',android,'--manifest',source/'AndroidManifest.xml','--java',out/'generated','-o',out/'unsigned.apk',out/'resources.zip'])
    files = sorted((source / "java").rglob("*.java"))+sorted((out/'generated').rglob('*.java'))
    run(["java", "-jar", ecj, "-1.7", "-proc:none", "-encoding", "UTF-8", "-bootclasspath", android, "-d", out / "classes", *files])
    with zipfile.ZipFile(out / "classes.jar", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((out / "classes").rglob("*.class")):
            z.write(f, f.relative_to(out / "classes"))
    run(["java", "-cp", bt / "lib/d8.jar", "com.android.tools.r8.D8", "--release", "--min-api", "17", "--lib", android, "--output", out / "dex", out / "classes.jar"])
    dex = (out / "dex/classes.dex").read_bytes()
    if dex[:8] != b"dex\n035\0":
        raise RuntimeError("Legacy Dalvik requires DEX035")
    with zipfile.ZipFile(out / "unsigned.apk", "a", zipfile.ZIP_DEFLATED) as z:
        z.write(out / "dex/classes.dex", "classes.dex")
    run([bt / "zipalign", "-f", "4", out / "unsigned.apk", out / "aligned.apk"])
    key = args.keystore or (ROOT / "private/dev-signing.jks")
    key.parent.mkdir(parents=True, exist_ok=True)
    password = os.environ.get("FMWEATHER_KEY_PASSWORD", "android")
    if not key.exists():
        if args.keystore:
            raise FileNotFoundError("Specified keystore does not exist")
        env = dict(os.environ, FMWEATHER_KEY_PASSWORD=password)
        subprocess.run(["keytool", "-genkeypair", "-keystore", str(key), "-storepass:env", "FMWEATHER_KEY_PASSWORD", "-keypass:env", "FMWEATHER_KEY_PASSWORD", "-alias", "fmweather", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=FM Weather Development,O=Local,C=TR", "-storetype", "JKS"], env=env, check=True)
    apk = out / "FMWeather_Bridge_0.7r8_API17.apk"
    env = dict(os.environ, FMWEATHER_KEY_PASSWORD=password)
    subprocess.run([str(bt / "apksigner"), "sign", "--ks", str(key), "--ks-key-alias", "fmweather", "--ks-pass", "env:FMWEATHER_KEY_PASSWORD", "--key-pass", "env:FMWEATHER_KEY_PASSWORD", "--min-sdk-version", "17", "--v1-signing-enabled", "true", "--v2-signing-enabled", "false", "--v3-signing-enabled", "false", "--out", str(apk), str(out / "aligned.apk")], env=env, check=True)
    run([bt / "apksigner", "verify", "--min-sdk-version", "17", "--verbose", apk])
    run([bt / "aapt2", "dump", "badging", apk])
    print("SHA256", hashlib.sha256(apk.read_bytes()).hexdigest())
    print(apk)


if __name__ == "__main__":
    main()
