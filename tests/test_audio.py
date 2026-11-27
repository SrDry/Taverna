import unittest
from unittest.mock import patch

import numpy as np

from taverna.audio import Audio, Bridge, Device, Take
from taverna.profiles import DEFAULTS


class CallbackStream:
    def __init__(self, callback, **kwargs):
        self.callback = callback
        self.active = False

    def start(self):
        self.active = True

    def close(self):
        self.active = False


class Backend:
    InputStream = OutputStream = CallbackStream
    WasapiSettings = dict

    @staticmethod
    def check_input_settings(**kwargs):
        pass

    check_output_settings = check_input_settings


class Routing(unittest.TestCase):
    def setUp(self):
        self.mic = Device(0, "USB mic", "MME", 44100, 1, 0)
        self.out = Device(1, "CABLE Input", "Windows WASAPI", 48000, 0, 2)
        self.monitor = Device(2, "Headphones", "Windows WASAPI", 48000, 0, 2)

    def test_independent_streams_record_mute_and_playback(self):
        audio = Audio()
        audio.packet = DEFAULTS, False, False, False, False, .7
        with patch("taverna.audio.backend", return_value=Backend()):
            audio.start(self.mic, self.out, self.monitor, 20)
            self.assertTrue(audio.healthy)
            out, monitor, mic = audio.streams
            audio.take = Take(44100)
            mono = np.full((441, 1), .25, np.float32)
            work = np.zeros((480, 2), np.float32)
            for _ in range(10):
                mic.callback(mono, 441, None, False)
                out.callback(work, 480, None, False)
                monitor.callback(np.zeros_like(work), 480, None, False)
            self.assertGreater(np.max(work), .1)
            self.assertEqual(audio.take.length, 4410)
            audio.take.active = False
            audio.playing(True)
            monitor.callback(work, 480, None, False)
            self.assertGreater(np.max(work), .1)
            audio.packet = DEFAULTS, False, False, True, True, .7
            out.callback(work, 480, None, False)
            self.assertFalse(np.any(work))
            audio.stop()
            self.assertFalse(any(s.active for s in (out, monitor, mic)))

    def test_virtual_monitor_rejected(self):
        with self.assertRaisesRegex(ValueError, "feedback"):
            Audio().start(self.mic, self.out, self.out, 20)

    def test_drift_with_independent_clocks(self):
        buffer = Bridge(44100, 48000, 20)
        for block in range(3000):
            buffer.push(np.ones(442 if block % 8 == 0 else 441, np.float32))
            output = buffer.pull(480)
            if block > 5:
                self.assertTrue(np.allclose(output, 1))
        self.assertEqual(buffer.dropouts, 0)
        self.assertLess(buffer.write - buffer.read, 1400)
