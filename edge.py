#!/usr/bin/env python3
"""edge.py — satu stik AirDrum (edge device). Jalankan satu proses per HP / per stik.
Contoh: python edge.py --role left            (auto: Termux > Pythonista > simulator)
        python edge.py --role right --source simulator"""
import argparse, json, math, os, shutil, subprocess, sys, threading, time
from shared import config, processing as P
from shared.edge_core import EdgeCore
from shared.audio import Speaker
from shared.sources import TermuxSource, PythonistaSource, Simulator

DRUMS = ('snare', 'hihat', 'tom')


def pilih_sumber(nama, core):
    if nama == 'auto':
        if shutil.which('termux-sensor'):
            nama = 'termux'
        else:
            try:
                import motion  # noqa: F401  (hanya ada di Pythonista)
                nama = 'pythonista'
            except ImportError:
                nama = 'simulator'
    src = {'termux': TermuxSource, 'pythonista': PythonistaSource}.get(nama)
    return nama, (src() if src else Simulator(core, realtime=True))


def getar(sumber, ms=60):
    if sumber == 'termux':
        subprocess.Popen(['termux-vibrate', '-d', str(ms)], stderr=subprocess.DEVNULL)


def metronom(core, stop, sumber, spk):
    """cetak ketukan (dan getar di Termux) pada ketukan ke-n setelah control diterima"""
    while not stop.is_set():
        c, ver = core.ctrl, core.ver
        if not (c['mode'] == 'train' and c['running']):
            time.sleep(0.1); continue
        ms = P.beat_ms(c['bpm']); k = int((time.time() * 1000 - core.t0) // ms) + 1; tb = core.t0 + k * ms
        while time.time() * 1000 < tb and core.ver == ver and not stop.is_set():
            time.sleep(0.003)
        if core.ver == ver and not stop.is_set():
            print('  tak %d' % (k % 4 + 1), flush=True); spk.click(k % 4 == 0)
            if k % 4 == 0: getar(sumber, 30)


def kalibrasi(core, it, role):
    """rekam 5 ayunan per kelas drum untuk k-NN, simpan ke calib_<role>.json"""
    data = {}
    for d in DRUMS:
        input('Kalibrasi %s: tekan Enter lalu ayunkan stik 5x ... ' % d.upper())
        core.rec = []
        for s in it:
            core.feed(*s)
            if len(core.rec) >= 5: break
        data[d], core.rec = core.rec, None
        print('  %s: %d ayunan terekam' % (d, len(data[d])))
    json.dump(data, open('calib_%s.json' % role, 'w'))
    print('Tersimpan: calib_%s.json. Jalankan lagi dengan --clf knn' % role)


def main():
    ap = argparse.ArgumentParser(description='AirDrum edge (satu stik)')
    ap.add_argument('--role', choices=['left', 'right'], required=True)
    ap.add_argument('--source', choices=['auto', 'termux', 'pythonista', 'simulator'], default='auto')
    ap.add_argument('--clf', choices=['rule', 'knn'], default='rule')
    ap.add_argument('--calibrate', action='store_true', help='rekam data latih k-NN lalu keluar')
    ap.add_argument('--sound', choices=['auto', 'on', 'off'], default='auto', help='suara drum di edge (auto: hidup di HP, mati di simulator)')
    ap.add_argument('--hit-acc', type=float, help='ambang pukulan m/s2 (bawaan dari .env, 12)')
    ap.add_argument('--duration', type=float, help='berhenti setelah N detik (opsional)')
    a = ap.parse_args()
    s = config.settings(); role = a.role
    knn = None
    if a.clf == 'knn':
        knn = P.KNN()
        for d, fs in json.load(open('calib_%s.json' % role)).items():
            for f in fs: knn.add(d, f)
    core = EdgeCore(role, a.hit_acc or s['hit_acc'], a.clf, knn)
    sumber, src = pilih_sumber(a.source, core)
    it = iter(src.samples())
    spk = Speaker(a.sound == 'on' or (a.sound == 'auto' and sumber in ('termux', 'pythonista')))
    if a.calibrate:
        return kalibrasi(core, it, role)

    base = config.base(s['project_id']); cli = config.make_client('airdrum_%s_%04x' % (role, os.getpid() & 0xffff), s)
    cli.will_set('%s/edge/%s/status' % (base, role), json.dumps({'device_id': role, 'state': 'offline'}), qos=1, retain=True)

    def pub(sub, obj, qos=0, retain=False):
        cli.publish('%s/%s' % (base, sub), json.dumps(obj), qos=qos, retain=retain)

    def on_connect(c, u, f, rc, p=None):
        print('[%s] MQTT tersambung (%s:%s) · topic %s/#' % (role, s['host'], s['port'], base), flush=True)
        c.subscribe([(base + '/control', 1), (base + '/feedback/' + role, 1), (base + '/rtt/ping', 0)])
        pub('edge/%s/status' % role, {'device_id': role, 'state': 'online', 'source': sumber}, 1, True)

    def on_message(c, u, msg):
        try: m = json.loads(msg.payload.decode())
        except ValueError: return
        if msg.topic.endswith('/control'):
            if core.apply_control(m, time.time() * 1000):
                print('[%s] CONTROL: %s %d BPM %s' % (role, core.ctrl['mode'], core.ctrl['bpm'], 'jalan' if core.ctrl['running'] else 'berhenti'), flush=True)
        elif msg.topic.endswith('/rtt/ping'):
            pub('rtt/pong/' + role, {'ping_id': m.get('id'), 't_ping': m.get('t'), 'device_id': role})
        else:
            print('[%s] FEEDBACK: %s (%s ms) skor %s · %s' % (role, m.get('result'), m.get('delta_ms'), m.get('score'), m.get('tip')), flush=True)
            if m.get('result') != 'TEPAT': getar(sumber)

    cli.on_connect, cli.on_message = on_connect, on_message
    cli.connect(s['host'], s['port'], keepalive=30); cli.loop_start()
    stop = threading.Event(); threading.Thread(target=metronom, args=(core, stop, sumber, spk), daemon=True).start()
    print('[%s] sumber sensor: %s · klasifikasi: %s · ambang %.1f m/s2 · suara: %s · Ctrl+C untuk berhenti' % (role, sumber, a.clf, core.det.hit_acc, 'hidup' if spk.ok else 'mati'), flush=True)
    mulai = time.time()
    try:
        for smp in it:
            h = core.feed(*smp)
            if h:
                spk.drum(h['drum'], h['velocity']); pub('edge/%s/hit' % role, h, 0)  # bunyi lokal dulu, tanpa menunggu jaringan
                print('[%s] %-5s vel=%3d acc=%4.1f Δ=%s' % (role, h['drum'], h['velocity'], h['peak_acc'], h['delta_ms']), flush=True)
            if a.duration and time.time() - mulai > a.duration: break
    except KeyboardInterrupt:
        pass
    finally:
        stop.set(); pub('edge/%s/status' % role, {'device_id': role, 'state': 'offline'}, 1, True)
        time.sleep(0.3); cli.loop_stop(); cli.disconnect()


if __name__ == '__main__':
    main()
