"""audio.py — suara drum disintesis sendiri (file WAV, hanya pustaka standar) + pemutar lintas platform.
Windows: winsound · macOS: afplay · Termux: play-audio / termux-media-player · Linux: paplay/aplay · iPhone: Pythonista sound."""
import array, math, os, random, shutil, subprocess, sys, tempfile, wave

RATE = 22050
DRUMS = ('snare', 'hihat', 'tom')
LEVELS = {'soft': 0.35, 'med': 0.65, 'hard': 1.0}


def level_for(velocity):
    return 'soft' if velocity < 43 else 'med' if velocity < 86 else 'hard'


def _norm(x):
    p = max(abs(v) for v in x) or 1.0
    return [v / p for v in x]


def synth(drum, seed=1):
    """kembalikan sampel float -1..1 untuk 'snare' | 'hihat' | 'tom'"""
    r, e = random.Random(seed), lambda i, t: math.exp(-i / (RATE * t))
    if drum == 'hihat':                       # derau yang disaring high-pass (selisih sampel), peluruhan cepat
        prev, out = 0.0, []
        for i in range(int(RATE * 0.09)):
            x = r.uniform(-1, 1); out.append((x - prev) * e(i, 0.02)); prev = x
    elif drum == 'tom':                       # sinus yang frekuensinya turun 220 -> 90 Hz
        ph, out = 0.0, []
        for i in range(int(RATE * 0.3)):
            ph += 2 * math.pi * (90 + 130 * e(i, 0.06)) / RATE; out.append(math.sin(ph) * e(i, 0.09))
    else:                                     # snare: derau + nada 180 Hz
        out = [0.7 * r.uniform(-1, 1) * e(i, 0.04) + 0.5 * math.sin(2 * math.pi * 180 * i / RATE) * e(i, 0.03) for i in range(int(RATE * 0.2))]
    return _norm(out)


def click_samples(accent):
    f = 1500 if accent else 1000
    return _norm([math.sin(2 * math.pi * f * i / RATE) * math.exp(-i / (RATE * 0.012)) for i in range(int(RATE * 0.05))])


def write_wav(path, samples, gain=1.0):
    a = array.array('h', (int(max(-1, min(1, s * gain)) * 30000) for s in samples))
    if sys.byteorder == 'big':
        a.byteswap()
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(a.tobytes())


def ensure_files(folder=None):
    """buat file WAV (3 drum x 3 level + 2 klik) sekali saja, kembalikan {nama: path}"""
    folder = folder or os.path.join(tempfile.gettempdir(), 'airdrum_sounds')
    os.makedirs(folder, exist_ok=True)
    files = {}
    for d in DRUMS:
        base = synth(d)
        for lv, g in LEVELS.items():
            p = files['%s_%s' % (d, lv)] = os.path.join(folder, '%s_%s.wav' % (d, lv))
            if not os.path.exists(p): write_wav(p, base, g)
    for n, acc in (('click_accent', True), ('click_normal', False)):
        p = files[n] = os.path.join(folder, n + '.wav')
        if not os.path.exists(p): write_wav(p, click_samples(acc), 0.6)
    return files


def _detect_player():
    """kembalikan fungsi play(path) untuk platform ini, atau None"""
    quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if sys.platform.startswith('win'):
        import winsound
        return lambda p: winsound.PlaySound(p, winsound.SND_FILENAME | winsound.SND_ASYNC)
    for cmd in (['afplay'], ['play-audio'], ['paplay'], ['aplay', '-q'], ['termux-media-player', 'play']):
        if shutil.which(cmd[0]):
            return lambda p, c=cmd: subprocess.Popen(c + [p], **quiet)
    try:
        import sound                          # Pythonista (iPhone)
        keep = []
        def play(p):
            keep.append(sound.Player(p)); keep[-1].play(); del keep[:-8]
        return play
    except ImportError:
        return None


class Speaker:
    """Speaker().drum('snare', 90) · Speaker().click(accent=True). Tidak pernah membuat program berhenti bila audio gagal."""
    def __init__(self, enabled=True, player=None, folder=None):
        self.ok, self.files, self.player = False, {}, None
        if not enabled:
            return
        try:
            self.player = player or _detect_player()
            self.files = ensure_files(folder) if self.player else {}
            self.ok = bool(self.player)
        except Exception as ex:
            print('[audio] dimatikan:', ex)

    def _play(self, key):
        if self.ok:
            try: self.player(self.files[key])
            except Exception: pass

    def drum(self, name, velocity=64):
        if name in DRUMS:
            self._play('%s_%s' % (name, level_for(velocity)))

    def click(self, accent=False):
        self._play('click_accent' if accent else 'click_normal')
