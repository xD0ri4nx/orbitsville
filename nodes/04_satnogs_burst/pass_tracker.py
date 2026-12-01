"""Track the selected spacecraft from the configured ground observer."""

import os

from satnogs_poller import DEFAULT_NORAD
from shared.ephem_utils import PassTracker, pass_lines
from shared.hud import panel


def main():
    tracker = PassTracker(int(os.environ.get("ORB_NORAD", DEFAULT_NORAD)))

    def lines():
        return pass_lines(tracker.current())

    panel("// SATNOGS / ORBITAL PASS", lines)


if __name__ == "__main__":
    main()
