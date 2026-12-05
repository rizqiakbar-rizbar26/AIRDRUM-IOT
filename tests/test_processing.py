"""Unit test processing.py — jalankan: python -m unittest -v"""
import unittest
from shared import processing as P


def alir(det, nilai, dt):
    return [h for h in (det.push(i * dt, a) for i, a in enumerate(nilai)) if h]


class TestProcessing(unittest.TestCase):
    def test_pukulan_terdeteksi_di_puncak(self):
        h = alir(P.HitDetector(), [1, 2, 8, 15, 9, 2, 1], 10)
        self.assertEqual(len(h), 1); self.assertEqual(h[0]['peak_acc'], 15); self.assertEqual(h[0]['t'], 30)

    def test_diam_tidak_memicu(self):
        import math
        self.assertEqual(len(alir(P.HitDetector(), [0.3 + 0.2 * math.sin(i) for i in range(200)], 10)), 0)

    def test_cooldown_150ms(self):
        self.assertEqual(len(alir(P.HitDetector(), [1, 15, 1, 16, 1, 1, 1], 10)), 1)
        self.assertEqual(len(alir(P.HitDetector(), [1, 15] + [1] * 16 + [16, 1, 1], 10)), 2)

    def test_ambang_bisa_diubah(self):
        self.assertEqual(len(alir(P.HitDetector(hit_acc=20), [1, 5, 15, 5, 1], 10)), 0)

    def test_velocity(self):
        self.assertEqual(P.velocity_from_peak(12), 1); self.assertEqual(P.velocity_from_peak(40), 127)
        self.assertEqual(P.velocity_from_peak(99), 127); self.assertTrue(60 < P.velocity_from_peak(26) < 70)

    def test_linear_accel(self):
        self.assertAlmostEqual(P.linear_accel(0, 0, 9.81), 0, places=6)

    def test_klasifikasi_aturan(self):
        k = lambda a, b, g: P.classify_rule([20, a, b, g])
        self.assertEqual(k(10, 300, 20), 'snare'); self.assertEqual(k(10, 20, 300), 'hihat'); self.assertEqual(k(300, 20, 10), 'tom')

    def test_jendela_dan_fitur(self):
        s = [(0, 1, 1, 1), (900, -10, 40, 2), (1000, 10, -60, 4)]
        w = P.window_before(s, 1000); self.assertEqual(len(w), 2)
        self.assertEqual(P.rot_features(w, 18), [18, 10, 50, 3])

    def test_knn(self):
        k = P.KNN()
        ayun = lambda c, j: [18 + j, 300 if c == 'tom' else 20, 300 if c == 'snare' else 20, 300 if c == 'hihat' else 20]
        for c in ('snare', 'hihat', 'tom'):
            for j in range(5):
                k.add(c, ayun(c, j))
        self.assertEqual(k.size(), 15)
        for c in ('snare', 'hihat', 'tom'):
            self.assertEqual(k.predict(ayun(c, 2.5)), c)

    def test_delta_ke_ketukan(self):
        self.assertEqual(P.delta_to_beat(1000, 0, 120), 0); self.assertEqual(P.delta_to_beat(1060, 0, 120), 60)
        self.assertEqual(P.delta_to_beat(1450, 0, 120), -50); self.assertEqual(P.beat_index(1450, 0, 120), 3)

    def test_estimasi_bpm(self):
        self.assertEqual(P.estimate_bpm([0, 500, 1000, 1500]), 120)
        self.assertEqual(P.estimate_bpm([0, 400, 900, 1400, 1900]), 120)
        self.assertIsNone(P.estimate_bpm([0, 500]))

    def test_penilaian(self):
        j = lambda d, h, e: P.judge_hit(d, h, e, 80)['result']
        self.assertEqual(j(10, 'R', 'R'), 'TEPAT'); self.assertEqual(j(-100, 'R', 'R'), 'TERLALU CEPAT')
        self.assertEqual(j(100, 'R', 'R'), 'TERLAMBAT'); self.assertEqual(j(0, 'L', 'R'), 'TANGAN SALAH')
        self.assertEqual(P.expected_hand('RLRL', 5), 'L')

    def test_akurasi_bar(self):
        h = [{'delta_ms': 10}, {'delta_ms': -70}, {'delta_ms': 150}, {'delta_ms': 5, 'hand_ok': False}]
        self.assertEqual(P.bar_accuracy(h, 80), 0.5)

    def test_loop_adaptif(self):
        bpm, st = 90, 0
        for _ in range(3):
            bpm, st, ch = P.adapt_bpm(bpm, st, 0.9); self.assertEqual(bpm, 90)
        bpm, st, ch = P.adapt_bpm(bpm, st, 0.9); self.assertEqual((bpm, st, ch), (95, 0, True))
        self.assertEqual(P.adapt_bpm(95, 2, 0.6), (95, 0, False))
        self.assertEqual(P.adapt_bpm(95, 3, 0.4)[0], 90); self.assertEqual(P.adapt_bpm(60, 0, 0.1)[0], 60)
        self.assertEqual(P.adapt_bpm(140, 3, 1)[0], 140)


if __name__ == '__main__':
    unittest.main()
