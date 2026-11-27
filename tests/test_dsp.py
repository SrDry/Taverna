from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from scipy.io import wavfile
from scipy.signal import find_peaks, welch

from prototype_reference import Engine
from taverna.dsp import Voice
from taverna.profiles import BUILTINS, DEFAULTS, LEGACY_KEYS


RATE = 48000


def render(engine, x, block=480):
    return np.concatenate([engine.process(x[i:i+block]) for i in range(0, len(x), block)])


def speech_like():
    """Deterministic voiced harmonics, a fricative cluster, and pauses."""
    rng = np.random.default_rng(77)
    t = np.arange(RATE) / RATE
    f0 = 124 + 16*np.sin(2*np.pi*t*1.3)
    phase = np.cumsum(f0) * (2*np.pi/RATE)
    voiced = sum(np.sin(phase * n) / n for n in range(1, 28))
    envelope = np.maximum(0, np.sin(2*np.pi*3*t)) ** .8
    noise = rng.standard_normal(len(t))
    fricative = (t >= .26) & (t < .32)
    return (voiced * envelope * .15 + noise * fricative * .035).astype(np.float32)


class DSP(unittest.TestCase):
    def test_morca_matches_original(self):
        # Full payload is compared across ring/delay wraps and multiple block sizes.
        with TemporaryDirectory() as directory:
            fixture = Path(directory) / "voice.wav"
            wavfile.write(fixture, RATE, speech_like())
            rate, samples = wavfile.read(fixture)
        params = BUILTINS["morca"]["params"]
        old = Engine()
        old.params = tuple(params[key] for key in LEGACY_KEYS) + (True, .5, False)
        expected = render(old, samples, 480)
        new = Voice(rate)
        new.configure(params, True)
        actual = render(new, samples, 256)
        error = float(np.max(np.abs(actual - expected)))
        print(f"\nMorca: maximum absolute error versus prototype: {error:.3g} FS")
        self.assertTrue(np.allclose(actual, expected, atol=2e-6, rtol=1e-5))

    def test_spectral_pitch_duration_and_tone(self):
        t = np.arange(RATE * 2) / RATE
        source = (.25 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        for pitch in (-4., 3., 8.):
            engine = Voice(RATE)
            engine.configure(DEFAULTS | {"pitch": pitch}, False)
            out = render(engine, source, 257)
            self.assertEqual(len(out), len(source))
            steady = out[RATE // 4:]
            power = np.abs(np.fft.rfft(steady * np.hanning(len(steady)))) ** 2
            peak = int(np.argmax(power))
            expected = 220 * 2 ** (pitch / 12)
            deviation_cents = 1200 * np.log2((peak * RATE / len(steady)) / expected)
            self.assertLess(abs(deviation_cents), 30)
            self.assertGreater(np.sqrt(np.mean(steady ** 2)), .025)
            self.assertLess(np.max(np.abs(steady)), .7)
            peaks, _ = find_peaks(power)
            artifact = max((power[i] for i in peaks if abs(i - peak) > 5), default=0)
            self.assertLess(artifact / power[peak], .08)

    def test_formant_control_changes_timbre(self):
        source = speech_like()
        outs = []
        for amount in (-3., 0., 3.):
            engine = Voice(RATE)
            engine.configure(DEFAULTS | {"pitch": -2., "formants": amount}, False)
            outs.append(render(engine, source))
        for reference, alternate in ((outs[1], outs[0]), (outs[1], outs[2])):
            _, a = welch(reference, RATE, nperseg=2048)
            _, b = welch(alternate, RATE, nperseg=2048)
            self.assertFalse(np.allclose(a, b, rtol=.05, atol=1e-9))
            self.assertTrue(np.isfinite(alternate).all())

    def test_silence_mute_bypass_and_limiter(self):
        engine = Voice(RATE)
        engine.configure(DEFAULTS | {"input_gain": 18, "output_gain": 12, "verb": 100,
                                     "grit": 100, "gate": -42, "pitch": -4}, False)
        self.assertLess(float(np.max(np.abs(render(engine, np.zeros(48000, np.float32))))), 1e-6)
        voice = np.full(5000, .90, np.float32)
        np.testing.assert_array_equal(engine.process(voice, bypass=True), voice)
        self.assertFalse(np.any(engine.process(voice, mute=True)))
        result = render(engine, 2 * voice)
        self.assertTrue(np.isfinite(result).all())
        self.assertLessEqual(float(np.max(np.abs(result))), .951)
