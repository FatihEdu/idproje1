import os
import wave
import json
import time
import subprocess
import numpy as np
from datetime import datetime
import sherpa_onnx
from huggingface_hub import hf_hub_download
from src.weather_parser import metni_jsona_cevir

class Pi5STTParser:
    """
    FM Weather Telemetry - Türkçe STT & Yapılandırılmış Bilgi Çıkarım Motoru
    Girdi: Pi servisi iş sözleşmesi (schema_version, job_id, audio_path, metadata)
    Çıktı: Yerel API / SQLite katmanı için R3/R8 uyumlu meteoroloji JSON'ı
    """
    def __init__(self, num_threads: int = 4):
        repo_id = "ufakai/ufakzeka-kulak"
        model_yolu = hf_hub_download(repo_id=repo_id, filename="sherpa-onnx-ctc/model.int8.onnx")
        tokens_yolu = hf_hub_download(repo_id=repo_id, filename="sherpa-onnx-ctc/tokens.txt")

        self.recognizer = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
            model=model_yolu,
            tokens=tokens_yolu,
            num_threads=num_threads,
        )

    def _sesi_yukle_16k_mono(self, audio_path: str):
        """44.1 kHz stereo veya farklı formatları 16 kHz mono float32 dizisine dönüştürür."""
        try:
            with wave.open(audio_path, "rb") as wf:
                if wf.getframerate() == 16000 and wf.getnchannels() == 1 and wf.getsampwidth() == 2:
                    frames = wf.readframes(wf.getnframes())
                    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
                    return samples, 16000
        except Exception:
            pass

        cmd = [
            "ffmpeg", "-nostdin", "-threads", "1", "-i", audio_path,
            "-f", "s16le", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", "-"
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
        samples = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
        return samples, 16000

    def process_job(self, job_payload: dict) -> dict:
        """Pi servisi iş sözleşmesini (schema_version, job_id, audio_path, metadata) işler."""
        job_id = job_payload.get("job_id") or os.path.basename(job_payload["audio_path"])
        audio_path = job_payload["audio_path"]
        metadata = job_payload.get("metadata", {})
        zaman = metadata.get("timestamp") or datetime.now().isoformat()

        t0 = time.time()
        samples, sr = self._sesi_yukle_16k_mono(audio_path)

        stream = self.recognizer.create_stream()
        stream.accept_waveform(sr, samples)
        self.recognizer.decode_stream(stream)
        ham_metin = stream.result.text.strip()
        stt_sure = round(time.time() - t0, 3)

        t1 = time.time()
        cikarim = json.loads(metni_jsona_cevir(ham_metin, kaynak_kesit_id=job_id, zaman=zaman))
        cikarim_sure = round(time.time() - t1, 3)

        cikarim["job_id"] = job_id
        cikarim["kaynak_istasyon"] = metadata.get("rds_ps") or metadata.get("frekans", "103.000 kHz")
        cikarim["ham_transkript"] = ham_metin
        cikarim["performans"] = {
            "stt_sn": stt_sure,
            "cikarim_sn": cikarim_sure,
            "toplam_sn": round(stt_sure + cikarim_sure, 3)
        }
        return cikarim

if __name__ == "__main__":
    ornek_is = {
        "schema_version": "1.0",
        "job_id": "kesit_20261203_1400",
        "audio_path": "/home/pi5/Desktop/fm-hava-durumu/test_radyo.wav",
        "metadata": {"frekans": "103.000 kHz", "rds_ps": "TRT FM"}
    }
    parser = Pi5STTParser()
    print(json.dumps(parser.process_job(ornek_is), ensure_ascii=False, indent=2))
