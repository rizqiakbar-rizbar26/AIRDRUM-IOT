"""sources.py — sumber sensor: Termux (Android), Pythonista (iPhone), Simulator (laptop).
Setiap sumber menghasilkan (t_ms, percepatan_linear_m/s2, alpha, beta, gamma deg/s)."""
import json, math, random, subprocess, time
from . import processing as P

RAD = 57.2958


class TermuxSource:
    def samples(self):
        p = subprocess.Popen(['termux-sensor', '-s', 'accelerometer,gyroscope', '-d', '20'], stdout=subprocess.PIPE, text=True)
        buf, gyro = [], (0.0, 0.0, 0.0)
        try:
            for line in p.stdout:
                buf.append(line)
                if line.rstrip() != '}':
                    continue
                try:
                    obj = json.loads(''.join(buf))
                except ValueError:
                    obj = {}
                buf = []
                for name, v in obj.items():
                    vals, n = v.get('values', [])[:3], name.lower()
                    if len(vals) < 3 or 'uncal' in n or 'linear' in n:
                        continue
                    if 'gyro' in n:
                        gyro = tuple(vals)
                    elif 'accel' in n:   # satu sampel tiap update accelerometer, gyro = nilai terakhir
                        yield (time.time() * 1000, P.linear_accel(*vals), gyro[2] * RAD, gyro[0] * RAD, gyro[1] * RAD)
        finally:
            p.terminate()


class PythonistaSource:
    """modul motion Pythonista tidak punya rotationRate: kecepatan sudut diturunkan dari selisih attitude"""
    def samples(self):
        import motion
        motion.start_updates()
        wrap = lambda d: (d + math.pi) % (2 * math.pi) - math.pi
        prev = None
        try:
            while True:
                t, ua, att = time.time() * 1000, motion.get_user_acceleration(), motion.get_attitude()  # ua dalam g
                if prev and t > prev[0]:
                    dt = (t - prev[0]) / 1000.0
                    roll, pitch, yaw = (math.degrees(wrap(a - b)) / dt for a, b in zip(att, prev[1]))
                    yield (t, P.magnitude(*ua) * P.G, yaw, pitch, roll)
                prev = (t, att)
                time.sleep(1 / 60.0)
        finally:
            motion.stop_updates()


class Simulator:
    """pemain virtual: di mode latihan memukul dekat ketukan sesuai pola tangan; mode bebas acak.
    realtime=False: waktu virtual secepat mungkin (untuk uji otomatis)."""
    AXIS = {'snare': 2, 'hihat': 3, 'tom': 1}   # indeks pada (lin, alpha, beta, gamma) -> sumbu dominan

    def __init__(self, core, realtime=True, seed=None, hz=60, jitter_ms=35.0, duration_ms=None, start_ms=None):
        self.core, self.rt, self.dt, self.jit, self.dur = core, realtime, 1000.0 / hz, jitter_ms, duration_ms
        self.rng, self.pulses, self.truth = random.Random(seed), [], []
        self.now = time.time() * 1000 if realtime else (start_ms or 0.0)
        self.ver, self.last_k = core.ver, -1

    def _plan(self):
        c, role = self.core.ctrl, 'L' if self.core.role == 'left' else 'R'
        if c['mode'] == 'train' and c['running']:
            ms, k = P.beat_ms(c['bpm']), int((self.now - self.core.t0) // P.beat_ms(c['bpm'])) + 1
            k = max(k, self.last_k + 1)          # satu pukulan per ketukan
            while P.expected_hand(c['pattern'], k) != role:
                k += 1
            self.last_k = k
            tp = self.core.t0 + k * ms + self.rng.gauss(0, self.jit)
        else:
            tp = self.now + self.rng.uniform(500, 1100)
        drum = self.rng.choice(['snare', 'hihat', 'tom'])
        self.pulses.append((max(tp, self.now + 5), self.rng.uniform(18, 32), drum))
        self.truth.append(drum)

    def step(self):
        """satu sampel pada waktu self.now"""
        if self.ver != self.core.ver:        # control baru: buang rencana lama
            self.ver, self.last_k, self.pulses = self.core.ver, -1, [p for p in self.pulses if p[0] <= self.now]
        if not any(p[0] > self.now for p in self.pulses):
            self._plan()
        r = self.rng
        lin, rot = abs(r.gauss(0, 0.15)), [abs(r.gauss(0, 3)) for _ in range(4)]
        for tp, amp, drum in self.pulses:
            lin += amp * math.exp(-((self.now - tp) / 18.0) ** 2)
            rot[self.AXIS[drum]] += 300 * math.exp(-((self.now - (tp - 70)) / 45.0) ** 2)
        self.pulses = [p for p in self.pulses if self.now < p[0] + 300]
        return (self.now, lin, rot[1], rot[2], rot[3])

    def samples(self):
        end = None if self.dur is None else self.now + self.dur
        while end is None or self.now < end:
            yield self.step()
            self.now += self.dt
            if self.rt:
                time.sleep(max(0.0, self.now / 1000.0 - time.time()))
