import time
from collections import deque

from shared.bus import Subscription
from shared.hud import panel


def main():
    subscription = Subscription("spectrum")
    rows = deque(maxlen=50)
    last = 0
    def lines():
        nonlocal last
        event = subscription.latest()
        if event:
            last = time.monotonic()
            rows.appendleft(event["row"])
        if time.monotonic()-last > 2:
            rows.clear()
            return ["NO CARRIER / waiting for receiver PCM"]
        return ["0 Hz                 audio spectrum                 4 kHz",*rows]
    panel("// LUNA / 512-POINT FFT",lines,0.1)


if __name__ == "__main__":
    main()
