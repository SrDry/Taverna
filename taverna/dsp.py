"""Streaming mono DSP. The legacy path follows the Taverna 1.x transfer functions."""
import numpy as np
from scipy.signal import lfilter

from . import _stretch
from .profiles import DEFAULTS


def db(value):
    return 10 ** (value / 20)


class Voice:
    def __init__(self, rate):
        self.rate = rate
        self.sweep = max(2, round(rate * .04))
        self.offset = max(1, round(rate * 64 / 48000))
        self.ring = np.zeros(max(8192, 4 * self.sweep), np.float32)
        self.write = 0
        self.phase = 0.
        self.low = np.zeros(1)
        self.high = np.zeros(1)
        self.middle = np.zeros(1)
        self.delay = np.zeros(round(rate * .1), np.float32)
        self.di = 0
        self.env = 0.
        self.gate_gain = 1.
        self.comp_gain = 1.
        self.spectral = None
        self.room = [ShortDelay(rate, seconds) for seconds in (.0297, .0371, .0411, .0533)]
        self.configure(DEFAULTS, False)

    def configure(self, params, legacy):
        active = not legacy and bool(params["pitch"] or params["formants"])
        if active:
            if self.spectral is None:
                self.spectral = _stretch.create(self.rate)
            _stretch.configure(self.spectral, params["pitch"], params["formants"])
        else:
            self.spectral = None
        self.p = params
        self.legacy = legacy
        self.ratio = 2 ** (params["pitch"] / 12)
        self.pre = db(params["input_gain"])
        self.post = db(params["output_gain"])
        self.eq = [db(params[key]) - 1 for key in ("bass", "mid", "treble")]

    @property
    def pitch_latency(self):
        if self.spectral is not None:
            return _stretch.latency(self.spectral)
        if self.legacy and abs(self.p["pitch"]) >= .01:
            return self.offset + self.sweep  # Maximum tap delay.
        return 0

    def shift(self, x):
        size = len(self.ring)
        n = len(x)
        if n > size - self.sweep - self.offset - 2:
            cut = size // 2
            return np.concatenate([self.shift(x[i:i+cut]) for i in range(0, n, cut)])
        indices = self.write + np.arange(n)
        self.ring[indices % size] = x
        self.write = (self.write + n) % size
        if abs(self.p["pitch"]) < .01:
            return x.astype(np.float64)
        phase = (self.phase + np.arange(1, n + 1) * (1 - self.ratio) / self.sweep) % 1
        self.phase = phase[-1]
        wa = np.sin(np.pi * phase) ** 2

        def read(p):
            tap = indices - self.offset - self.sweep * p
            lower = np.floor(tap).astype(np.int64)
            fraction = tap - lower
            return self.ring[lower % size] * (1 - fraction) + self.ring[(lower + 1) % size] * fraction

        return read(phase) * wa + read((phase + .5) % 1) * (1 - wa)

    def lowpass(self, x, at_48k, memory):
        decay = (1 - at_48k) ** (48000 / self.rate)
        filtered, memory[:] = lfilter([1 - decay], [1, -decay], x, zi=memory)
        return filtered

    def echo(self, x, amount):
        # Chunks never cross the delay-line wrap, preserving legacy float32 feedback.
        y = x.copy()
        index = 0
        while index < len(x):
            n = min(len(self.delay) - self.di, len(x) - index)
            span = slice(index, index + n)
            taps = slice(self.di, self.di + n)
            delayed = self.delay[taps].astype(np.float64)
            self.delay[taps] = x[span] + delayed * .28
            y[span] += delayed * amount
            self.di = (self.di + n) % len(self.delay)
            index += n
        return y

    def process(self, x, bypass=False, mute=False):
        if not len(x):
            return x.copy()
        if mute:
            return np.zeros_like(x)
        x = np.nan_to_num(x, nan=0., posinf=0., neginf=0.)
        if bypass:
            return np.clip(x, -.95, .95).astype(np.float32)
        p = self.p
        source = np.ascontiguousarray(x * self.pre, dtype=np.float32)
        if self.spectral is not None:
            shifted = np.empty_like(source)
            _stretch.process(self.spectral, source, shifted)
            y = shifted.astype(np.float64)
        elif self.legacy:
            y = self.shift(source)
        else:
            y = source.astype(np.float64)
        low = self.lowpass(y, .025, self.low)
        high = self.lowpass(y, .35, self.high)
        bass, mid, treble = self.eq
        filtered = y + low * bass + (y - high) * treble
        if mid or p["resonance"]:
            middle = self.lowpass(y, .13, self.middle) - low
            filtered += middle * (mid + p["resonance"] * .015)
        y = filtered
        if p["grit"]:
            y = np.tanh(y * (1 + p["grit"] * .045)) / (1 + p["grit"] * .012)
        if self.legacy:
            if p["comp"]:
                peak = np.abs(y)
                y = np.sign(y) * (np.minimum(peak, .18) + np.maximum(0, peak - .18) / (1 + p["comp"] * .05))
        else:
            decay = np.exp(-1 / (.022 * self.rate))
            env, state = lfilter([1 - decay], [1, -decay], np.abs(y), zi=[self.env])
            self.env = state[0]
            if p["gate"] > -80:
                target = np.clip((env / db(p["gate"]) - .5) * 2, .03, 1.)
                decay = np.exp(-1 / (.025 * self.rate))
                gain, state = lfilter([1 - decay], [1, -decay], target, zi=[self.gate_gain])
                self.gate_gain = state[0]
                y *= gain
            if p["comp"]:
                target = (np.maximum(env, .13) / .13) ** (-p["comp"] * .008)
                decay = np.exp(-1 / (.015 * self.rate))
                gain, state = lfilter([1 - decay], [1, -decay], target, zi=[self.comp_gain])
                self.comp_gain = state[0]
                y *= gain
        if self.legacy:
            y = self.echo(y, p["verb"] * .005)
        elif p["verb"]:
            reflections = sum(line.process(y) for line in self.room)
            y = y + reflections * p["verb"] * .0014
        y *= self.post
        if self.legacy:
            return np.clip(y, -.95, .95).astype(np.float32)
        # The limiter is linear below -1.7 dBFS and approaches .95 above it.
        magnitude = np.abs(y)
        over = magnitude > .82
        y[over] = np.sign(y[over]) * (.82 + .13 * np.tanh((magnitude[over] - .82) / .13))
        return y.astype(np.float32)


class ShortDelay:
    """One feedback delay in the room ambience network."""
    def __init__(self, rate, seconds):
        self.samples = np.zeros(round(rate * seconds))
        self.position = 0

    def process(self, source):
        result = np.empty_like(source)
        index = 0
        while index < len(source):
            n = min(len(self.samples) - self.position, len(source) - index)
            span = slice(index, index + n)
            taps = slice(self.position, self.position + n)
            result[span] = self.samples[taps]
            self.samples[taps] = source[span] + .35 * result[span]
            self.position = (self.position + n) % len(self.samples)
            index += n
        return result
