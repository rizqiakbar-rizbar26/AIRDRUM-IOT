"""Uji audio: sintesis WAV valid, level velocity, pemutar tiruan (tanpa speaker)."""
import array, os, tempfile, unittest, wave
from shared import audio


def zcr(x):
    return sum(1 for a, b in zip(x, x[1:]) if a * b < 0) / len(x)


class TestAudio(unittest.TestCase):
    def test_sintesis_ketiga_drum(self):
        for d in audio.DRUMS:
            x = audio.synth(d); self.assertGreater(len(x), 1000); self.assertAlmostEqual(max(abs(v) for v in x), 1.0, places=5)
        self.assertGreater(zcr(audio.synth('hihat')), 3 * zcr(audio.synth('tom')))   # hi-hat jauh lebih "tinggi"

    def test_file_wav_valid_dan_level(self):
        with tempfile.TemporaryDirectory() as d:
            f = audio.ensure_files(d); self.assertEqual(len(f), 11)
            with wave.open(f['snare_hard'], 'rb') as w:
                self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, audio.RATE)); hard = w.readframes(w.getnframes())
            with wave.open(f['snare_soft'], 'rb') as w:
                soft = w.readframes(w.getnframes())
            h, f2 = array.array('h', hard), array.array('h', soft)
            self.assertEqual(len(h), len(f2)); self.assertGreater(max(h), 2 * max(f2) * 0.9)   # keras ~2,8x lebih kuat dari pelan
            self.assertEqual(audio.ensure_files(d), f)                    # panggilan ulang tidak membuat file baru

    def test_level_velocity(self):
        self.assertEqual([audio.level_for(v) for v in (1, 42, 43, 85, 86, 127)], ['soft', 'soft', 'med', 'med', 'hard', 'hard'])

    def test_speaker_memilih_file_yang_tepat(self):
        dimainkan = []
        with tempfile.TemporaryDirectory() as d:
            s = audio.Speaker(player=dimainkan.append, folder=d)
            s.drum('tom', 100); s.drum('hihat', 10); s.drum('xyz', 50); s.click(True)
            self.assertEqual([os.path.basename(p) for p in dimainkan], ['tom_hard.wav', 'hihat_soft.wav', 'click_accent.wav'])

    def test_speaker_mati_tidak_error(self):
        s = audio.Speaker(enabled=False); s.drum('snare', 90); s.click(False); self.assertFalse(s.ok)
        def rusak(p): raise OSError('tidak ada speaker')
        with tempfile.TemporaryDirectory() as d:
            audio.Speaker(player=rusak, folder=d).drum('snare', 90)       # tidak boleh melempar


if __name__ == '__main__':
    unittest.main()
