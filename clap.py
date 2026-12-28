import audioop
import time
import pyaudio

RATE = 44100
CHUNK = 1024


def wait_for_clap(cancel_event=None, min_threshold=2600):
    """Block until a sharp clap sound is detected, or cancel_event is set.

    Returns True if a clap woke it, False if cancelled (e.g. orb clicked).
    """
    pa = pyaudio.PyAudio()
    stream = pa.open(
        format=pyaudio.paInt16,
        channels=1,
        rate=RATE,
        input=True,
        frames_per_buffer=CHUNK,
    )

    try:
        # Briefly measure room baseline noise (~0.35s)
        samples = []
        for _ in range(15):
            if cancel_event and cancel_event.is_set():
                return False
            data = stream.read(CHUNK, exception_on_overflow=False)
            samples.append(audioop.rms(data, 2))
        baseline = sum(samples) / max(1, len(samples))
        threshold = max(min_threshold, int(baseline * 6.5))

        loud_chunks = 0
        while True:
            if cancel_event and cancel_event.is_set():
                return False

            data = stream.read(CHUNK, exception_on_overflow=False)
            rms = audioop.rms(data, 2)

            if rms >= threshold:
                loud_chunks += 1
            else:
                # A real clap is a short, sharp spike (1 to 14 chunks ≈ 23ms–320ms)
                if 1 <= loud_chunks <= 14:
                    time.sleep(0.25)
                    return True
                loud_chunks = 0
    finally:
        stream.stop_stream()
        stream.close()
        pa.terminate()


if __name__ == "__main__":
    print("Clap your hands to test...")
    if wait_for_clap():
        print("CLAP DETECTED!")
