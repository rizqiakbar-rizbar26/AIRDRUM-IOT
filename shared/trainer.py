"""trainer.py — logika dashboard: penilaian pukulan, skor, akurasi per bar, loop adaptif BPM (tanpa UI)."""
import time
from collections import deque
from . import processing as P

ROLES = ('left', 'right')
DRUMS = ('snare', 'hihat', 'tom')


class Trainer:
    def __init__(self):
        self.ctrl = {'mode': 'free', 'running': False, 'bpm': 90, 'pattern': 'RLRL', 'tolerance_ms': 80}
        self.streak, self.n, self.score, self.last = 0, 0, 0, '-'
        self.deltas, self.rows, self.bar_log = deque(maxlen=30), deque(maxlen=10), deque(maxlen=8)
        self.counts = {d: 0 for d in DRUMS}
        self.dev = {r: dict(state='belum ada', n=0, rtt=None, drum=None, vel=None, peak=None, bpm=None) for r in ROLES}
        self.reset_bar()

    def reset_bar(self):
        self.bar_idx, self.bar_hits = None, []

    def set_control(self, patch, now_ms=None):
        self.ctrl.update(patch)
        self.ctrl['seq'] = int(now_ms if now_ms is not None else time.time() * 1000)
        self.reset_bar()
        return dict(self.ctrl)

    def on_hit(self, role, m, adaptive=True):
        """return (feedback, patch). patch = {'bpm': ...} bila loop adaptif mengubah tempo"""
        d, c = self.dev[role], self.ctrl
        drum = m.get('drum') if m.get('drum') in DRUMS else '?'
        d.update(state='online', n=d['n'] + 1, drum=drum, vel=m.get('velocity', 0), peak=m.get('peak_acc', 0), bpm=m.get('bpm_est'))
        hand = 'L' if role == 'left' else 'R'
        train = c['mode'] == 'train' and c['running'] and m.get('delta_ms') is not None and m.get('beat_index') is not None
        j = P.judge_hit(m['delta_ms'] if train else None, hand, P.expected_hand(c['pattern'], m['beat_index']) if train else None, c['tolerance_ms'])
        self.n, self.score, self.last = self.n + 1, self.score + j['score'], j['result']
        if drum in self.counts:
            self.counts[drum] += 1
        patch = None
        if train:
            self.deltas.append((m['delta_ms'], hand))
            bi = m['beat_index'] // 4
            if self.bar_idx is not None and bi > self.bar_idx:
                patch = self._close_bar(adaptive)
            if patch is None and (self.bar_idx is None or bi >= self.bar_idx):
                self.bar_idx = bi
                self.bar_hits.append({'delta_ms': m['delta_ms'], 'hand_ok': j['result'] != 'TANGAN SALAH'})
        self.rows.appendleft((role, drum, d['vel'], j['delta_ms'], j['result'], j['score']))
        return j, patch

    def _close_bar(self, adaptive):
        hits, tol, bpm = self.bar_hits, self.ctrl['tolerance_ms'], self.ctrl['bpm']
        self.reset_bar()
        if not hits:
            return None
        acc = P.bar_accuracy(hits, tol)
        new, self.streak, changed = P.adapt_bpm(bpm, self.streak, acc)
        self.bar_log.appendleft('Bar: %d%% (%d pukulan) · %d BPM%s' % (round(acc * 100), len(hits), bpm, ' → %d' % new if changed and adaptive else ''))
        return {'bpm': new} if changed and adaptive and new != bpm else None
