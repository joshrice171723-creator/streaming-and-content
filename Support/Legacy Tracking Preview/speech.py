"""Measure a speech envelope in short blocks. Discard the audio samples."""

from math import log10, sqrt


def speech_level(rms, floor, gate_db=-48):
    gate = max(10 ** (gate_db / 20), floor * 3.2)
    return (max(0, rms - gate) / (rms + .014)) ** .70


def read_microphone(stop, enabled, emit, noise_gate=lambda: -48):
    try:
        import numpy as np
        import sounddevice as sd
    except (ImportError, OSError):
        emit("microphone", state="unavailable")
        return

    while not stop.is_set():
        if not enabled.wait(.15) or stop.is_set():
            continue
        try:
            host = next((host for host in sd.query_hostapis() if host["name"] == "Windows WASAPI"), None)
            device = host["default_input_device"] if host else sd.default.device[0]
            rate = round(sd.query_devices(device, "input")["default_samplerate"])
            block = round(rate * .01)
            floor = .002
            prior = 0.0
            above_gate = 0
            blocks_since_send = 0
            meter_blocks = 0
            history = np.zeros(block * 3, dtype=np.float32)
            window = np.hanning(history.size)
            frequencies = np.fft.rfftfreq(history.size, 1 / rate)
            voice_band = (frequencies >= 180) & (frequencies <= 1100)
            bright_band = (frequencies >= 1150) & (frequencies <= 2850)
            with sd.InputStream(device=device, channels=1, samplerate=rate, blocksize=block, latency="low") as stream:
                emit("microphone", state="ready")
                while enabled.is_set() and not stop.is_set():
                    samples, _ = stream.read(block)
                    rms = sqrt(float(np.mean(samples * samples)))
                    db = max(-90, round(20 * log10(max(rms, .00001)), 1))
                    if rms < floor * 2.6:
                        floor = floor * .97 + rms * .03
                    level = speech_level(rms, floor, noise_gate())
                    above_gate = above_gate + 1 if level > 0 else 0
                    level = level if above_gate >= 2 else 0
                    history[:-block] = history[block:]
                    history[-block:] = samples[:, 0]
                    blocks_since_send += 1
                    meter_blocks += 1
                    if abs(level - prior) > .028 or (blocks_since_send >= 4 and (level or prior)) or meter_blocks >= 9:
                        shape = 0.0
                        if level > .1:
                            power = abs(np.fft.rfft(history * window)) ** 2
                            low, high = float(power[voice_band].sum()), float(power[bright_band].sum())
                            if low + high > .001:
                                shape = min(.75, max(-.75, (high / (low + high) - .25) * 2.4))
                        emit("voice", level=round(level, 3), db=db, shape=round(shape, 3))
                        prior, blocks_since_send = level, 0
                        meter_blocks = 0
        except (sd.PortAudioError, OSError, ValueError):
            emit("microphone", state="unavailable")
            while enabled.is_set() and not stop.wait(.15):
                pass
        else:
            if not stop.is_set():
                emit("microphone", state="off")
