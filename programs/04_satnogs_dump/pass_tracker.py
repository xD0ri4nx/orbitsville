"""Rank the monitored CubeSats by visibility at the observer's QTH."""
import os

from satnogs_poller import DEFAULT_NORAD
from shared.ephem_utils import PassTracker, pass_lines
from shared.hud import panel
from shared.paths import publish


def main():
    pinned = os.getenv("ORB_NORAD")
    catalog = [int(pinned)] if pinned else [DEFAULT_NORAD, 39444, 43770]
    trackers = [PassTracker(n) for n in catalog]

    def lines():
        samples = [t.current() for t in trackers]
        available = [p for p in samples if "error" not in p]
        if not available:
            return [f"{t.norad}  {p['error']}" for t,p in zip(trackers,samples)]
        # Select the highest visible satellite, otherwise the next predicted rise.
        visible = [p for p in available if p["el"] > 0]
        selected = (max(visible, key=lambda p: p["el"]) if visible else
                    min(available, key=lambda p: p["event_at"] or float("inf")))
        publish("satnogs-target.json", norad=selected["norad"])
        return pass_lines(selected) + [f"{p['name']}  EL {p['el']:+.1f}°"
                                       for p in available if p != selected]

    panel("// SATNOGS / ORBITAL PASS", lines)


if __name__ == "__main__":
    main()
