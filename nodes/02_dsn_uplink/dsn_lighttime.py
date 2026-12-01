"""Round-trip signal times reported by DSN Now for active spacecraft."""

from dsn_poller import live_feed
from shared.hud import panel


def lines():
    feed = live_feed()
    if "error" in feed:
        return [feed["error"]]
    targets = {}
    for link in feed["links"]:
        name = link["target"]
        if name not in targets or targets[name] is None:
            targets[name] = link["rtlt"]
    rows = []
    for name, seconds in sorted(targets.items()):
        if seconds is None:
            rows.append(f"{name:<8} RTLT unavailable")
        else:
            hours, remaining = divmod(seconds, 3600)
            minutes, seconds_part = divmod(remaining, 60)
            rows.append(f"{name:<8} {hours:02.0f}h {minutes:02.0f}m {seconds_part:05.2f}s")
    return rows or ["NO CARRIER"]


if __name__ == "__main__":
    panel("// DSN NOW / ROUND-TRIP LIGHT TIME", lines)
