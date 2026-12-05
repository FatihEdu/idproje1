"""Optional end-to-end test: Python playwright + chromium + backend dependencies."""
import os, sys, time, tempfile, subprocess, socket
from pathlib import Path
from urllib.request import urlopen, Request
import json
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
backend=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root.parent/'Izzet'

def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); return sock.getsockname()[1]

def ready(url):
    for _ in range(100):
        try:
            with urlopen(url,timeout=1): return
        except OSError: time.sleep(.1)
    raise RuntimeError(f'Server unavailable: {url}')

def post(url,data):
    req=Request(url,data=json.dumps(data).encode(),headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=5) as r: return r.status

with tempfile.TemporaryDirectory() as tmp:
    bp,fp=port(),port(); base=f'http://127.0.0.1:{bp}'; front=f'http://127.0.0.1:{fp}'
    env={**os.environ,'FM_DB_PATH':str(Path(tmp)/'test.db'),'FM_API_TOKEN':'','FM_AUTH_REQUIRE_READ':'false','FM_CORS_ORIGINS':'*'}
    def start_backend():
        return subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(bp)],cwd=backend,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    b=start_backend(); f=subprocess.Popen([sys.executable,'-m','http.server',str(fp),'--bind','127.0.0.1'],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        ready(base+'/api/health');ready(front)
        sys.path.insert(0,str(backend/'tests'))
        sys.path.insert(0,str(backend))
        from test_backend import make_telemetry,make_bulletin
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
            page=browser.new_page(); errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(front+'/technical.html',timeout=10000);assert 'FM Weather' in page.title(),page.title();page.fill('#origin',base);page.locator('#connect button[type=submit], #connect button').first.click()
            page.wait_for_function("document.querySelector('#status').textContent.includes('WebSocket: Bağlı') && document.querySelector('#status').textContent.includes('REST: Başarılı')")
            page.wait_for_function("document.querySelector('#telemetry').textContent.includes('unknown')")
            print('PASS empty startup and REST/WS connection',flush=True)
            assert post(base+'/api/telemetry/radio',make_telemetry('browser-a',snr_raw=23,rssi_raw=-78))==201
            page.wait_for_function("document.querySelector('#history').textContent.includes('23') && document.querySelector('#telemetry').textContent.includes('browser-a')")
            print('PASS live telemetry',flush=True)
            assert post(base+'/api/telemetry/radio',make_telemetry('browser-b',fm_valid=False,errors={'fm':'timeout'}))==201
            page.wait_for_function("document.querySelector('#telemetry').textContent.includes('browser-b') && document.querySelector('#telemetry').textContent.includes('timeout')")
            assert '—' in page.locator('#history tr').first.inner_text(); assert page.locator('#snr-chart circle').count()==1
            print('PASS invalid FM / missing readings',flush=True)
            assert post(base+'/api/telemetri',make_bulletin('browser-weather',forecasts=[('İstanbul',9,6,12,'Bulutlu',False)]))==201
            page.wait_for_function("document.querySelector('#cities').textContent.includes('İstanbul') && document.querySelector('#bulletin').textContent.includes('browser-weather')")
            page.wait_for_function("document.querySelectorAll('#city option').length === 81");page.select_option('#city','İstanbul');page.click('#city-refresh');page.wait_for_function("document.querySelector('#city-detail').textContent.includes('history') && document.querySelector('#city-detail').textContent.includes('İstanbul')");page.click('#bulletin-refresh');page.wait_for_function("document.querySelector('#bulletin-list button') !== null");page.locator('#bulletin-list button').first.click();page.wait_for_function("document.querySelector('#bulletin-detail').textContent.includes('browser-weather')");page.select_option('#range','5');page.wait_for_function("document.querySelector('#history-status').textContent.includes('Sorgu zamanı')");page.select_option('#range','live')
            print('PASS bulletin update and Turkish city query',flush=True)
            b.terminate();b.wait(timeout=8)
            page.wait_for_function("document.querySelector('#status').textContent.includes('Yeniden bağlanıyor')",timeout=15000)
            b=start_backend();ready(base+'/api/health')
            page.wait_for_function("document.querySelector('#status').textContent.includes('WebSocket: Bağlı') && document.querySelector('#status').textContent.includes('REST: Başarılı')",timeout=30000)
            assert post(base+'/api/telemetry/radio',make_telemetry('browser-c',snr_raw=19))==201
            page.wait_for_function("document.querySelector('#telemetry').textContent.includes('browser-c')")
            print('PASS server restart and reconnect',flush=True)
            page.click('#disconnect');page.wait_for_function("document.querySelector('#status').textContent.includes('WebSocket: Kapalı')")
            assert not errors,errors
            print('PASS manual disconnect; no uncaught JS errors',flush=True)
            browser.close()
    finally:
        for process in (b,f):
            if process.poll() is None: process.terminate();process.wait(timeout=10)
