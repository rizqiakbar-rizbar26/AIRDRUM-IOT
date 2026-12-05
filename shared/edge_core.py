"""edge_core.py — logika edge tanpa jaringan: sampel sensor -> pukulan (payload MQTT). Mudah diuji."""
from collections import deque
from . import processing as P


class EdgeCore:
    def __init__(self, role, hit_acc=12.0, clf='rule', knn=None):
        self.role, self.clf, self.knn = role, clf, knn
        self.det = P.HitDetector(hit_acc)
        self.win = deque()
        self.ctrl = {'mode': 'free', 'running': False, 'bpm': 90, 'pattern': 'RLRL', 'tolerance_ms': 80}
        self.t0, self.ver, self.last_seq, self.seq, self.hits, self.rec = 0.0, 0, None, 0, [], None

    def apply_control(self, m, now_ms):
        """control dari cloud mengubah perilaku edge; ketukan ke-0 = saat control diterima"""
        seq = m.get('seq')
        if self.last_seq is not None and seq is not None and seq < self.last_seq:
            return False
        self.last_seq = seq
        self.ctrl.update({k: m[k] for k in self.ctrl if k in m})
        self.t0, self.hits, self.ver = now_ms, [], self.ver + 1
        return True

    def feed(self, t, lin, alpha, beta, gamma):
        self.win.append((t, alpha, beta, gamma))
        while self.win and self.win[0][0] < t - 600:
            self.win.popleft()
        h = self.det.push(t, lin)
        if not h:
            return None
        f = P.rot_features(P.window_before(self.win, h['t']), h['peak_acc'])
        if self.rec is not None:          # mode kalibrasi: simpan fitur, jangan kirim
            self.rec.append(f)
            return None
        drum = self.knn.predict(f) if self.clf == 'knn' and self.knn and self.knn.size() >= 3 else P.classify_rule(f)
        train = self.ctrl['mode'] == 'train' and self.ctrl['running']
        c = self.ctrl
        self.hits = (self.hits + [h['t']])[-4:]
        self.seq += 1
        return {'device_id': self.role, 'sequence': self.seq, 'drum': drum,
                'velocity': P.velocity_from_peak(h['peak_acc'], self.det.hit_acc), 'peak_acc': round(h['peak_acc'], 2),
                'delta_ms': round(P.delta_to_beat(h['t'], self.t0, c['bpm'])) if train else None,
                'beat_index': P.beat_index(h['t'], self.t0, c['bpm']) if train else None,
                'bpm_est': P.estimate_bpm(self.hits), 'sent_at_ms': round(h['t'])}
