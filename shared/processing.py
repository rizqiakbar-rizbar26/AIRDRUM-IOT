"""processing.py — pemrosesan data AirDrum (Python murni, tanpa dependensi).
Sampel rotasi berbentuk tuple (t_ms, alpha, beta, gamma) dalam derajat/detik; alpha=sumbu z, beta=sumbu x, gamma=sumbu y."""
import math

G = 9.81


def magnitude(x, y, z):
    return math.sqrt(x * x + y * y + z * z)


def linear_accel(x, y, z):
    """accelerometer (termasuk gravitasi) -> besar percepatan linear, ~0 saat diam"""
    return abs(magnitude(x, y, z) - G)


# ---- A. Deteksi pukulan: puncak lokal >= HIT_ACC, dengan cooldown ----
class HitDetector:
    def __init__(self, hit_acc=12.0, cooldown_ms=150.0):
        self.hit_acc, self.cooldown_ms = hit_acc, cooldown_ms
        self.p1 = self.p2 = None
        self.last = -math.inf

    def push(self, t, a):
        """kembalikan {'t','peak_acc'} saat pukulan terdeteksi (satu sampel setelah puncak), selain itu None"""
        p1, p2, hit = self.p1, self.p2, None
        if p1 and p2 and p1[1] >= self.hit_acc and p1[1] > p2[1] and p1[1] >= a and p1[0] - self.last >= self.cooldown_ms:
            self.last = p1[0]
            hit = {'t': p1[0], 'peak_acc': p1[1]}
        self.p2, self.p1 = p1, (t, a)
        return hit


def velocity_from_peak(peak, hit_acc=12.0, max_acc=40.0):
    r = min(1.0, max(0.0, (peak - hit_acc) / (max_acc - hit_acc)))
    return int(round(1 + 126 * r))


# ---- B. Klasifikasi drum dari jendela 200 ms rotasi sebelum puncak ----
def window_before(samples, t, ms=200.0):
    return [s for s in samples if t - ms <= s[0] <= t]


def rot_features(win, peak):
    n = len(win) or 1
    return [peak] + [sum(abs(s[i]) for s in win) / n for i in (1, 2, 3)]  # [peak, |alpha|, |beta|, |gamma|]


def classify_rule(f):
    """beta dominan = snare, gamma = hi-hat, alpha = tom"""
    a, b, g = f[1], f[2], f[3]
    if b >= a and b >= g:
        return 'snare'
    return 'hihat' if g >= a else 'tom'


class KNN:
    """k-NN sederhana: jarak Euclid, fitur distandarkan dengan simpangan baku data latih"""
    def __init__(self):
        self.data = []

    def add(self, label, f):
        self.data.append((label, list(f)))

    def size(self):
        return len(self.data)

    def predict(self, f, k=3):
        sd = []
        for i in range(len(f)):
            v = [x[1][i] for x in self.data]
            m = sum(v) / len(v)
            sd.append(math.sqrt(sum((a - m) ** 2 for a in v) / len(v)) or 1.0)
        near = sorted((math.sqrt(sum(((a - b) / s) ** 2 for a, b, s in zip(x[1], f, sd))), x[0]) for x in self.data)[:k]
        votes = {}
        for d, l in near:
            votes[l] = votes.get(l, 0) + 1
        best = {l: min(d for d, ll in near if ll == l) for l in votes}
        return sorted(votes, key=lambda l: (-votes[l], best[l]))[0]


# ---- C. Timing: delta ke ketukan terdekat dan estimasi BPM ----
def beat_ms(bpm):
    return 60000.0 / bpm


def beat_index(t, t0, bpm):
    return int(math.floor((t - t0) / beat_ms(bpm) + 0.5))


def delta_to_beat(t, t0, bpm):
    """negatif = terlalu cepat, positif = terlambat"""
    return t - (t0 + beat_index(t, t0, bpm) * beat_ms(bpm))


def estimate_bpm(times):
    t = times[-4:]
    if len(t) < 3:
        return None
    g = sorted(t[i] - t[i - 1] for i in range(1, len(t)))
    med = g[len(g) // 2] if len(g) % 2 else (g[len(g) // 2 - 1] + g[len(g) // 2]) / 2
    return int(round(60000.0 / med))


# ---- Dashboard: penilaian, akurasi bar, loop adaptif ----
def expected_hand(pattern, idx):
    return pattern[idx % len(pattern)] if pattern else None


def judge_hit(delta_ms, hand, expected, tolerance_ms=80):
    tol = tolerance_ms or 80
    if expected and hand != expected:
        return dict(result='TANGAN SALAH', delta_ms=delta_ms, score=0, tip='Giliran tangan ' + ('kiri' if expected == 'L' else 'kanan'))
    if delta_ms is None:
        return dict(result='TEPAT', delta_ms=None, score=100, tip='Mode bebas')
    if delta_ms < -tol:
        return dict(result='TERLALU CEPAT', delta_ms=delta_ms, score=0, tip='Tahan sedikit')
    if delta_ms > tol:
        return dict(result='TERLAMBAT', delta_ms=delta_ms, score=0, tip='Ayun lebih awal')
    return dict(result='TEPAT', delta_ms=delta_ms, score=int(round(100 * (1 - abs(delta_ms) / tol))), tip='Bagus!')


def bar_accuracy(hits, tol):
    """proporsi pukulan dengan tangan benar dan |delta| <= toleransi"""
    if not hits:
        return 0.0
    return sum(1 for h in hits if h.get('hand_ok', True) and h['delta_ms'] is not None and abs(h['delta_ms']) <= tol) / len(hits)


def adapt_bpm(bpm, streak, acc, n=4, lo=60, hi=140, step=5):
    """akurasi >= 80% selama n bar berturut-turut: +step; akurasi < 50%: -step. return (bpm, streak, changed)"""
    streak = streak + 1 if acc >= 0.8 else 0
    if streak >= n:
        return min(hi, bpm + step), 0, True
    if acc < 0.5:
        return max(lo, bpm - step), 0, True
    return bpm, streak, False
