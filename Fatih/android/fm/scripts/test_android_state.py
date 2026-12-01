#!/usr/bin/env python3
"""Run the production RDS callback-state regression without an Android emulator."""
import argparse
from pathlib import Path
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--ecj',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory(prefix='fm-rds-state-') as temp:
    source=root/'android/fm-bridge/app/src/main/java/com/fmweather/grandneo/bridge07'
    files=[source/(name+'.java') for name in ('RdsState','RdsControl','StatusObservation','FrequencyInput','LiveReading','RadioStartup','VolumeControl','RadioAudio','PcmQueue','RecordingFile')]
    files += [root/'tests/android/RdsStateTest.java',root/'tests/android/RdsExtendedTest.java',root/'tests/android/LiveStateTest.java',root/'tests/android/VolumeControlTest.java']
    files += [root/'tests/android/RadioAudioTest.java',root/'tests/android/PcmQueueTest.java',root/'tests/android/RecordingFileTest.java']
    subprocess.run(['java','-jar',str(a.ecj.resolve()),'-1.7','-proc:none','-encoding','UTF-8','-d',temp,*map(str,files)],check=True)
    subprocess.run(['java','-cp',temp,'com.fmweather.grandneo.bridge07.RdsStateTest'],check=True)
    subprocess.run(['java','-cp',temp,'com.fmweather.grandneo.bridge07.LiveStateTest'],check=True)
    subprocess.run(['java','-cp',temp,'com.fmweather.grandneo.bridge07.VolumeControlTest'],check=True)
    subprocess.run(['java','-cp',temp,'com.fmweather.grandneo.bridge07.RadioAudioTest'],check=True)
    subprocess.run(['java','-cp',temp,'com.fmweather.grandneo.bridge07.PcmQueueTest'],check=True)
    subprocess.run(['java','-cp',temp,'com.fmweather.grandneo.bridge07.RecordingFileTest'],check=True)
    subprocess.run(['java','-cp',temp,'com.fmweather.grandneo.bridge07.RdsExtendedTest'],check=True)
