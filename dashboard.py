#!/usr/bin/env python3
"""dashboard.py — dashboard AirDrum (Tkinter, jalan di laptop). Kontrol latihan, status dua stik, skor, grafik delta.
Jalankan: python dashboard.py"""
import json, queue, time
import tkinter as tk
from tkinter import ttk
from shared import config
from shared.audio import Speaker
from shared.trainer import Trainer, ROLES


class App:
    def __init__(self):
        self.s, self.tr, self.q, self.cli, self.up, self.ping = config.settings(), Trainer(), queue.Queue(), None, False, 0
        r = self.root = tk.Tk(); r.title('AirDrum · Dashboard')
        v = self.v = {k: tk.StringVar(value=x) for k, x in dict(pid=self.s['project_id'], host=self.s['host'], port=str(self.s['port']),
                      mode='free', bpm='90', pat='RLRL', tol='80').items()}
        self.adapt = tk.BooleanVar(value=True)
        self.spk = Speaker(); self.snd = tk.BooleanVar(value=self.spk.ok)
        f = ttk.LabelFrame(r, text='Koneksi'); f.pack(fill='x', padx=8, pady=4)
        for i, (t, k) in enumerate((('PROJECT_ID', 'pid'), ('Host', 'host'), ('Port', 'port'))):
            ttk.Label(f, text=t).grid(row=0, column=2 * i, padx=4); ttk.Entry(f, textvariable=v[k], width=18 if k != 'port' else 6).grid(row=0, column=2 * i + 1)
        ttk.Button(f, text='Sambung', command=self.connect).grid(row=0, column=6, padx=6)
        self.cst = ttk.Label(f, text='Belum tersambung'); self.cst.grid(row=1, column=0, columnspan=7, sticky='w', padx=4)
        c = ttk.LabelFrame(r, text='Kontrol latihan (topic control)'); c.pack(fill='x', padx=8, pady=4)
        ttk.Label(c, text='Mode').grid(row=0, column=0); ttk.Combobox(c, textvariable=v['mode'], values=('free', 'train'), width=7, state='readonly').grid(row=0, column=1)
        ttk.Label(c, text='BPM').grid(row=0, column=2); ttk.Spinbox(c, textvariable=v['bpm'], from_=60, to=140, increment=5, width=5).grid(row=0, column=3)
        ttk.Label(c, text='Pola L/R').grid(row=0, column=4); ttk.Entry(c, textvariable=v['pat'], width=8).grid(row=0, column=5)
        ttk.Label(c, text='Toleransi ms').grid(row=0, column=6); ttk.Spinbox(c, textvariable=v['tol'], from_=20, to=200, increment=10, width=5).grid(row=0, column=7)
        for i, (t, fn) in enumerate((('Terapkan', lambda: self.kirim({})), ('Mulai', lambda: self.kirim({'running': True})), ('Henti', lambda: self.kirim({'running': False, 'mode': self.tr.ctrl['mode']})))):
            ttk.Button(c, text=t, command=fn).grid(row=1, column=2 * i, columnspan=2, pady=4, sticky='ew')
        ttk.Checkbutton(c, text='Loop adaptif (≥80% selama 4 bar: +5 BPM · <50%: -5 BPM)', variable=self.adapt).grid(row=2, column=0, columnspan=8, sticky='w')
        ttk.Checkbutton(c, text='Suara drum di laptop' + ('' if self.spk.ok else ' (pemutar tidak ditemukan)'), variable=self.snd).grid(row=3, column=0, columnspan=8, sticky='w')
        p = ttk.Frame(r); p.pack(fill='x', padx=8)
        self.lbl = {k: tk.Label(p, justify='left', anchor='nw', font=('Menlo', 10), width=34, height=9, relief='groove') for k in ('left', 'right', 'skor')}
        for w in self.lbl.values(): w.pack(side='left', expand=True, fill='both', padx=2)
        self.cv = tk.Canvas(r, width=860, height=140, bg='#1b1b1f'); self.cv.pack(padx=8, pady=4)
        self.log = tk.Text(r, height=12, width=100, font=('Menlo', 10)); self.log.pack(padx=8, pady=4)
        r.after(100, self.poll); r.after(5000, self.ukur_rtt)

    # ---- MQTT ----
    def pub(self, sub, obj, qos=0, retain=False):
        if self.cli and self.up:
            self.cli.publish('%s/%s' % (config.base(self.v['pid'].get()), sub), json.dumps(obj), qos=qos, retain=retain)

    def connect(self):
        if self.cli:
            self.cli.loop_stop(); self.cli.disconnect()
        b = config.base(self.v['pid'].get()); s = dict(self.s, host=self.v['host'].get(), port=int(self.v['port'].get()))
        self.cli = cli = config.make_client('airdrum_dash_%x' % int(time.time()), s)

        def on_connect(c, u, f, rc, p=None):
            c.subscribe([(b + '/edge/+/hit', 1), (b + '/edge/+/status', 1), (b + '/rtt/pong/+', 0)]); self.q.put(('conn', True, b))

        def on_message(c, u, msg):
            try: m = json.loads(msg.payload.decode())
            except ValueError: return
            p = msg.topic[len(b) + 1:].split('/')
            if p[0] == 'edge' and p[1] in ROLES: self.q.put((p[2], p[1], m))
            elif p[0] == 'rtt' and p[1] == 'pong' and p[2] in ROLES: self.q.put(('pong', p[2], m))
        cli.on_connect, cli.on_message = on_connect, on_message
        cli.on_disconnect = lambda *a: (setattr(self, 'up', False), self.q.put(('conn', False, b)))
        self.cst.config(text='Menyambung ke %s:%s ...' % (s['host'], s['port']))
        cli.connect_async(s['host'], s['port'], keepalive=30); cli.loop_start()

    def ukur_rtt(self):
        self.ping += 1; self.pub('rtt/ping', {'id': self.ping, 't': time.time() * 1000}); self.root.after(5000, self.ukur_rtt)

    # ---- kontrol ----
    def kirim(self, extra):
        pat = ''.join(ch for ch in self.v['pat'].get().upper() if ch in 'LR') or 'RLRL'
        clamp = lambda x, lo, hi, d: min(hi, max(lo, int(x) if str(x).isdigit() else d))
        patch = dict(mode=self.v['mode'].get(), bpm=clamp(self.v['bpm'].get(), 60, 140, 90), pattern=pat, tolerance_ms=clamp(self.v['tol'].get(), 20, 200, 80), **extra)
        self.v['pat'].set(pat); self.v['bpm'].set(patch['bpm']); self.tr.streak = 0
        self.pub('control', self.tr.set_control(patch), 1, True)

    # ---- pesan masuk (dipanggil di thread Tk, bukan thread MQTT) ----
    def poll(self):
        try:
            while True:
                kind, a, b = self.q.get_nowait()
                if kind == 'conn':
                    self.up = a; self.cst.config(text='Tersambung · topic %s/#' % b if a else 'Terputus, mencoba lagi ...')
                elif kind == 'hit':
                    fb, patch = self.tr.on_hit(a, b, self.adapt.get())
                    if self.snd.get(): self.spk.drum(self.tr.dev[a]['drum'], b.get('velocity', 64))
                    self.pub('feedback/' + a, {k: fb[k] for k in ('result', 'delta_ms', 'score', 'tip')}, 1)
                    self.log.insert('1.0', '%-5s %-5s Δ=%-5s %-13s skor %s\n' % (a, self.tr.dev[a]['drum'], fb['delta_ms'], fb['result'], fb['score']))
                    if patch:
                        self.v['bpm'].set(patch['bpm']); self.pub('control', self.tr.set_control(patch), 1, True)
                elif kind == 'status':
                    self.tr.dev[a]['state'] = str(b.get('state', '?'))
                elif kind == 'pong' and isinstance(b.get('t_ping'), (int, float)):
                    self.tr.dev[a]['rtt'] = round(time.time() * 1000 - b['t_ping'])
        except queue.Empty:
            pass
        self.render(); self.root.after(100, self.poll)

    def render(self):
        t = self.tr
        for r in ROLES:
            d = t.dev[r]
            self.lbl[r].config(text='STIK %s\nStatus   : %s\nPukulan  : %d\nDrum     : %s\nVelocity : %s\nPeak acc : %s\nBPM est  : %s\nRTT      : %s' % (
                r.upper(), d['state'], d['n'], d['drum'] or '-', d['vel'] if d['vel'] is not None else '-', '%.1f' % d['peak'] if d['peak'] is not None else '-',
                d['bpm'] or '-', '%d ms' % d['rtt'] if d['rtt'] is not None else '-'), fg='#16a34a' if d['state'] == 'online' else '#b91c1c')
        self.lbl['skor'].config(text='SKOR\nRata-rata : %s\nTotal     : %d\nTerakhir  : %s\nMode      : %s (%s)\nBPM aktif : %d\nStreak    : %d/4\nSn/Hh/Tom : %s\n%s' % (
            '%.1f' % (t.score / t.n) if t.n else '-', t.n, t.last, t.ctrl['mode'], 'jalan' if t.ctrl['running'] else 'berhenti', t.ctrl['bpm'], t.streak,
            '/'.join(str(t.counts[k]) for k in t.counts), t.bar_log[0] if t.bar_log else ''))
        c, w, h, tol = self.cv, 860, 140, t.ctrl['tolerance_ms']; m = max(150, tol * 1.5); y = lambda x: h / 2 - x / m * (h / 2 - 8)
        c.delete('all'); c.create_rectangle(0, y(tol), w, y(-tol), fill='#14532d', outline=''); c.create_line(0, y(0), w, y(0), fill='#666')
        for i, (d, hand) in enumerate(t.deltas):
            x, yy = (i + .5) * w / 30, y(max(-m, min(m, d))); c.create_oval(x - 5, yy - 5, x + 5, yy + 5, fill='#60a5fa' if hand == 'L' else '#fb923c', outline='')
        c.create_text(8, 8, anchor='nw', fill='#9ca3af', text='Delta ke ketukan (30 terakhir) · biru=kiri, oranye=kanan, hijau=zona tepat')

    def run(self):
        self.root.mainloop()


if __name__ == '__main__':
    App().run()
