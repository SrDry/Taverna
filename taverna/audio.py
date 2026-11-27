"""Independent PortAudio streams and bounded asynchronous playback buffers."""
from dataclasses import dataclass
from math import ceil, gcd
import os
import sys
import threading
import time

import numpy as np
from scipy.signal import butter, resample_poly, sosfilt

from .dsp import Voice


def backend():
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        os.environ.pop("SD_ENABLE_ASIO", None)
    import sounddevice as sd
    return sd


@dataclass(frozen=True)
class Device:
    index: int
    name: str
    host: str
    rate: int
    inputs: int
    outputs: int

    @property
    def key(self):
        return f"{self.name} [{self.host}]"

    @property
    def virtual(self):
        name = self.name.casefold()
        return any(s in name for s in ("cable input", "cable output", "vb-audio", "vb-cable", "blackhole"))


def devices(refresh=False):
    sd = backend()
    if refresh:
        # PortAudio can cache the MME endpoint list until reinitialized.
        # Call this exclusively with all streams closed.
        sd._terminate()
        sd._initialize()
    hosts = sd.query_hostapis()
    result = [Device(i, d["name"], hosts[d["hostapi"]]["name"], round(d["default_samplerate"]),
                     d["max_input_channels"], d["max_output_channels"])
              for i, d in enumerate(sd.query_devices())]
    return sorted(result, key=lambda d: {"Windows WASAPI": 0, "Core Audio": 0, "MME": 1}.get(d.host, 2))


def options(device, input_stream):
    sd = backend()
    extra = sd.WasapiSettings(exclusive=False) if device.host == "Windows WASAPI" else None
    available = device.inputs if input_stream else device.outputs
    check = sd.check_input_settings if input_stream else sd.check_output_settings
    for channels in tuple(dict.fromkeys((1, min(available, 2), available))):
        try:
            kwargs = dict(device=device.index, samplerate=device.rate, dtype="float32",
                          channels=channels, extra_settings=extra)
            check(**kwargs)
            return kwargs
        except sd.PortAudioError:
            continue
    raise RuntimeError(f"Unsupported audio format: {device.key}")


class Bridge:
    """Single producer and consumer. Small rate adjustments keep the queue centered."""
    def __init__(self, source, destination, milliseconds):
        self.nominal = source / destination
        self.target = max(64, round(source * milliseconds / 1000))
        self.data = np.zeros(max(4096, self.target * 8), np.float32)
        self.read = 0.
        self.write = 0
        self.primed = False
        self.dropouts = 0
        self.lock = threading.Lock()
        self.lowpass = butter(4, .9 / self.nominal, output="sos") if self.nominal > 1.03 else None
        self.filter_state = np.zeros((2, 2))

    def push(self, chunk):
        if self.lowpass is not None:
            chunk, self.filter_state = sosfilt(self.lowpass, chunk, zi=self.filter_state)
        with self.lock:
            if len(chunk) >= len(self.data):
                chunk = chunk[-len(self.data) + 1:]
            end = self.write + len(chunk)
            self.data[np.arange(self.write, end) % len(self.data)] = chunk
            self.write = end
            if end - self.read >= len(self.data):
                self.read = float(end - self.target)
                self.dropouts += 1

    def pull(self, frames):
        result = np.zeros(frames, np.float32)
        with self.lock:
            buffered = self.write - self.read
            if not self.primed:
                if buffered < self.target + ceil(frames * self.nominal):
                    return result
                self.primed = True
            correction = np.clip((buffered - self.target - frames * self.nominal) / self.target * .006, -.012, .012)
            step = self.nominal * (1 + correction)
            count = min(frames, max(0, ceil((buffered - 1) / step)))
            positions = self.read + np.arange(count) * step
            left = positions.astype(np.int64)
            fraction = positions - left
            result[:count] = (self.data[left % len(self.data)] * (1 - fraction)
                              + self.data[(left + 1) % len(self.data)] * fraction)
            self.read += count * step
            if count < frames:
                self.primed = False
                self.dropouts += 1
        return result


class Take:
    def __init__(self, rate):
        self.rate = rate
        self.dry = np.empty(rate * 15, np.float32)
        self.wet = np.empty_like(self.dry)
        self.length = 0
        self.active = True

    def add(self, dry, wet):
        n = min(len(dry), len(self.dry) - self.length)
        span = slice(self.length, self.length + n)
        self.dry[span] = dry[:n]
        self.wet[span] = wet[:n]
        self.length += n
        self.active = self.length < len(self.dry)


class Audio:
    def __init__(self):
        self.streams = []
        self.bridges = []
        self.take = None
        self.playback = None
        self.packet = None
        self.meter = (0., 0.)
        self.generation = 0
        self.flags = 0
        self.failure = None
        self.last_capture = 0.

    def start(self, mic, output, monitor, buffer_ms):
        if mic.virtual or (monitor and monitor.virtual) or (output and monitor and output.index == monitor.index):
            raise ValueError("feedback")
        if not (output or monitor):
            raise ValueError("routing")
        self.stop()
        sd = backend()
        self.rate = mic.rate
        self.voice = Voice(mic.rate)
        self.last_settings = None
        self.was_dry = False
        self.flags = 0
        self.failure = None
        self.generation += 1
        try:
            for device, local in ((output, False), (monitor, True)):
                if device is None:
                    continue
                bridge = Bridge(mic.rate, device.rate, buffer_ms)
                self.bridges.append((bridge, local))
                stream = sd.OutputStream(**options(device, False), blocksize=0, latency="low",
                                         callback=self.output_callback(bridge, local))
                self.streams.append(stream)
            stream = sd.InputStream(**options(mic, True), blocksize=0, latency="low", callback=self.capture)
            self.streams.append(stream)
            self.last_capture = time.monotonic()
            for stream in self.streams:
                stream.start()
        except Exception:
            self.stop()
            raise

    def capture(self, data, frames, timing, status):
        try:
            self.last_capture = time.monotonic()
            self.flags += bool(status)
            params, legacy, bypass, mute, _, _ = self.packet
            dry = data[:, 0]
            if self.was_dry and not (bypass or mute):
                self.voice = Voice(self.rate)
                self.last_settings = None
            self.was_dry = bypass or mute
            settings = (params, legacy)
            if settings != self.last_settings:
                self.voice.configure(params, legacy)
                self.last_settings = settings
            wet = self.voice.process(dry, bypass=bypass, mute=mute)
            take = self.take
            if take is not None and take.active:
                take.add(np.zeros_like(dry) if mute else dry, wet)
            self.meter = (float(np.max(np.abs(dry))), float(np.max(np.abs(wet))))
            for bridge, _ in self.bridges:
                bridge.push(wet)
        except Exception as error:
            self.failure = error
            raise backend().CallbackAbort from error

    def output_callback(self, bridge, local):
        def callback(data, frames, timing, status):
            try:
                self.flags += bool(status)
                chunk = bridge.pull(frames)
                _, _, _, mute, listen, volume = self.packet
                playback = self.playback if local else None
                if playback is not None:
                    samples, pos = playback
                    n = min(frames, len(samples) - pos)
                    chunk.fill(0)
                    chunk[:n] = samples[pos:pos+n] * volume
                    if self.playback is playback:
                        self.playback = (samples, pos + n) if pos + n < len(samples) else None
                elif local:
                    chunk *= volume if listen else 0.
                if mute:
                    chunk.fill(0)
                data[:] = chunk[:, None]
            except Exception as error:
                self.failure = error
                raise backend().CallbackAbort from error
        return callback

    def playing(self, wet):
        take = self.take
        if not self.streams or take is None or not take.length:
            raise ValueError("record_first")
        for bridge, local in self.bridges:
            if local:
                rate = round(self.rate / bridge.nominal)
                divisor = gcd(rate, take.rate)
                source = (take.wet if wet else take.dry)[:take.length]
                samples = resample_poly(source, rate // divisor, take.rate // divisor)
                self.playback = (np.clip(samples, -.95, .95), 0)
                return
        raise ValueError("headphones_first")

    @property
    def healthy(self):
        try:
            return bool(self.streams) and self.failure is None and all(s.active for s in self.streams) and time.monotonic() - self.last_capture < 2
        except Exception:
            return False

    def stop(self):
        # Close capture first, leaving consumers with valid buffer references.
        for stream in reversed(self.streams):
            try:
                stream.close()
            except Exception:
                pass
        self.streams.clear()
        self.bridges.clear()
        if self.take is not None:
            self.take.active = False
        self.meter = (0., 0.)
        self.playback = None
