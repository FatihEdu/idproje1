import os, json, time, glob, urllib.request
from datetime import datetime
from src.stt_engine import Pi5STTParser

WATCH_DIR = os.getenv("FM_WATCH_DIR", "/dev/shm/gelen_sesler")
OUT_JSONL = os.getenv("FM_OUTPUT_JSONL", "/home/pi5/Desktop/fm-hava-durumu/telemetri_cikti.jsonl")
API_URL = os.getenv("BACKEND_API_URL", "http://127.0.0.1:5000/api/telemetri")

def post_to_api(payload: dict) -> bool:
    try:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(API_URL, data=data, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=3) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False

def run_worker():
    os.makedirs(WATCH_DIR, exist_ok=True)
    parser = Pi5STTParser(num_threads=4)
    print(f"[WATCH] '{WATCH_DIR}' aktif...", flush=True)
    while True:
        for job_path in sorted(glob.glob(os.path.join(WATCH_DIR, "*.json"))):
            if time.time() - os.path.getmtime(job_path) < 0.2:
                continue
            try:
                with open(job_path, "r", encoding="utf-8") as f:
                    job = json.load(f)
                wav_path = job.get("audio_path")
                if not wav_path or not os.path.exists(wav_path):
                    continue
                res = parser.process_job(job)
                os.remove(job_path)
                if os.path.exists(wav_path):
                    os.remove(wav_path)
                if res["hava_durumu_anonsu_mu"]:
                    with open(OUT_JSONL, "a", encoding="utf-8") as out:
                        out.write(json.dumps(res, ensure_ascii=False) + "\n")
                    post_to_api(res)
                    print(f"[YAYIN YAKALANDI] {json.dumps(res, ensure_ascii=False)}", flush=True)
                else:
                    print(f"[ELENDİ] ({res['performans']['toplam_sn']}s)", flush=True)
            except Exception as e:
                print(f"[HATA] {job_path}: {e}", flush=True)
                if os.path.exists(job_path):
                    os.remove(job_path)

        for wav_path in sorted(glob.glob(os.path.join(WATCH_DIR, "*.wav"))):
            if time.time() - os.path.getmtime(wav_path) < 0.3:
                continue
            try:
                job = {
                    "schema_version": "1.0",
                    "job_id": os.path.splitext(os.path.basename(wav_path))[0],
                    "audio_path": wav_path,
                    "metadata": {"frekans": "103.000 kHz", "timestamp": datetime.now().isoformat()}
                }
                res = parser.process_job(job)
                if os.path.exists(wav_path):
                    os.remove(wav_path)
                if res["hava_durumu_anonsu_mu"]:
                    with open(OUT_JSONL, "a", encoding="utf-8") as out:
                        out.write(json.dumps(res, ensure_ascii=False) + "\n")
                    post_to_api(res)
                    print(f"[YAYIN YAKALANDI] {json.dumps(res, ensure_ascii=False)}", flush=True)
                else:
                    print(f"[ELENDİ] ({res['performans']['toplam_sn']}s)", flush=True)
            except Exception as e:
                print(f"[HATA] {wav_path}: {e}", flush=True)
                if os.path.exists(wav_path):
                    os.remove(wav_path)
        time.sleep(0.2)

if __name__ == "__main__":
    run_worker()
