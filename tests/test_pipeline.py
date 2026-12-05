"""Uji integrasi tanpa jaringan/perangkat: simulator -> EdgeCore -> Trainer (loop dua arah dan adaptif)."""
import unittest
from shared.edge_core import EdgeCore
from shared.sources import Simulator
from shared.trainer import Trainer


def kontrol(**kw):
    return dict({'mode': 'train', 'running': True, 'bpm': 120, 'pattern': 'RLRL', 'tolerance_ms': 80}, **kw)


class TestPipeline(unittest.TestCase):
    def test_edge_mendeteksi_dan_mengklasifikasi(self):
        core = EdgeCore('left'); core.apply_control(dict(kontrol(), seq=1), 0)
        sim = Simulator(core, realtime=False, seed=1, duration_ms=20000)
        hits = [h for h in (core.feed(*s) for s in sim.samples()) if h]
        self.assertTrue(15 <= len(hits) <= 25, len(hits))                 # ~20 pukulan pada ketukan ganjil
        benar = sum(1 for h, d in zip(hits, sim.truth) if h['drum'] == d)
        self.assertGreaterEqual(benar / len(hits), 0.9)
        ds = sorted(abs(h['delta_ms']) for h in hits)
        self.assertLess(ds[len(ds) // 2], 60)                             # median |delta| kecil
        self.assertTrue(all(h['beat_index'] % 2 == 1 for h in hits))      # stik kiri hanya di ketukan L

    def test_control_mengubah_perilaku_edge(self):
        core = EdgeCore('right')
        self.assertTrue(core.apply_control({'seq': 5, 'bpm': 100, 'mode': 'train', 'running': True}, 1000))
        self.assertEqual(core.ctrl['bpm'], 100); self.assertEqual(core.t0, 1000)
        self.assertFalse(core.apply_control({'seq': 4, 'bpm': 60}, 2000))  # control lama diabaikan
        self.assertEqual(core.ctrl['bpm'], 100)

    def test_mode_bebas_tanpa_delta(self):
        core = EdgeCore('left'); sim = Simulator(core, realtime=False, seed=2, duration_ms=5000)
        hits = [h for h in (core.feed(*s) for s in sim.samples()) if h]
        self.assertTrue(hits and all(h['delta_ms'] is None for h in hits))

    def test_loop_adaptif_menaikkan_bpm(self):
        tr, cores = Trainer(), {r: EdgeCore(r) for r in ('left', 'right')}
        sims = {r: Simulator(c, realtime=False, seed=i, jitter_ms=25) for i, (r, c) in enumerate(cores.items())}
        ctrl = tr.set_control(kontrol(bpm=100), 0)
        for c in cores.values(): c.apply_control(ctrl, 0)
        for i in range(60 * 60):                                        # 60 detik pada 60 Hz
            for r, sim in sims.items():
                h = cores[r].feed(*sim.step())
                if h:
                    fb, patch = tr.on_hit(r, h)
                    if patch:
                        ctrl = tr.set_control(patch, sim.now)
                        for c in cores.values(): c.apply_control(ctrl, sim.now)
                sim.now += sim.dt
        self.assertGreater(tr.ctrl['bpm'], 100)
        self.assertGreater(tr.score / tr.n, 70)
        self.assertTrue(any('→' in b for b in tr.bar_log))

    def test_bar_buruk_menurunkan_bpm(self):
        tr = Trainer(); tr.set_control(kontrol(bpm=100, tolerance_ms=50), 0)
        patch = None
        for bar in range(2):
            for k in range(4):                                          # semua pukulan terlalu cepat 120 ms
                _, p = tr.on_hit('left' if (bar * 4 + k) % 2 else 'right',
                                 {'drum': 'snare', 'delta_ms': -120, 'beat_index': bar * 4 + k}); patch = patch or p
        self.assertEqual(patch, {'bpm': 95})


if __name__ == '__main__':
    unittest.main()
