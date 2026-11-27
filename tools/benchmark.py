"""Exercise profile processing on generated audio. Reports software timing only."""
import argparse
from pathlib import Path
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from taverna.dsp import Voice
from taverna.profiles import BUILTINS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--profile", choices=("morca", "ruwvin", "chukrut"))
    parser.add_argument("--real-time", action="store_true", help="Pace blocks at 48 kHz")
    args = parser.parse_args()
    if args.seconds < 1:
        parser.error("--seconds must be positive")
    rate, frames = 48000, 480
    t = np.arange(rate) / rate
    signal = (.16 * np.sin(2*np.pi*123*t) + .05 * np.sin(2*np.pi*246*t)).astype(np.float32)
    for key in ((args.profile,) if args.profile else ("morca", "ruwvin", "chukrut")):
        data = BUILTINS[key]
        voice = Voice(rate)
        voice.configure(data["params"], data["legacy"])
        start, cpu = time.perf_counter(), time.process_time()
        worst, peak = 0., 0.
        for i in range(args.seconds * (rate // frames)):
            offset = i * frames % rate
            begin = time.perf_counter()
            result = voice.process(signal[offset:offset+frames])
            worst = max(worst, time.perf_counter() - begin)
            if not np.isfinite(result).all() or result.size != frames:
                raise RuntimeError(f"Invalid DSP output at block {i}")
            peak = max(peak, float(np.max(np.abs(result))))
            if args.real_time:
                time.sleep(max(0., start + (i + 1) * frames / rate - time.perf_counter()))
        print(f"{key}: {args.seconds} s audio, {time.process_time() - cpu:.3f} CPU s, "
              f"{(time.perf_counter() - start):.3f} wall s, "
              f"{worst * 1000:.2f} ms max DSP block, {peak:.3f} peak FS, "
              f"{voice.pitch_latency / rate * 1000:.1f} ms algorithmic pitch delay/bound")


if __name__ == "__main__":
    main()
