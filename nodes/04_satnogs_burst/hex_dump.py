"""Display raw received SatNOGS frames with observation/station identifiers."""

from satnogs_poller import SNAPSHOT
from shared.hud import panel
from shared.paths import read_snapshot


def lines():
    snapshot = read_snapshot(SNAPSHOT, 45)
    if "error" in snapshot:
        return [snapshot["error"]]
    rows = []
    for frame in snapshot["frames"]:
        try:
            raw = bytes.fromhex(frame.get("frame") or "")
        except (ValueError, TypeError):
            continue
        if not raw:
            continue
        rows.append(f"NORAD {frame.get('norad_cat_id', snapshot['norad'])}  {len(raw)} B"
                    f"  STN {frame.get('station_id') or '--'}  OBS {frame.get('observation_id') or '--'}")
        transmitter = frame.get("transmitter")
        if transmitter:
            rows.append(f"TX {transmitter}")
        rows.extend(f"{offset:04x}  {raw[offset:offset + 8].hex(' ')}"
                    for offset in range(0, len(raw), 8))
        rows.append("")
    return rows or ["NO RAW FRAMES"]


if __name__ == "__main__":
    panel("// SATNOGS / DOWNLINK HEX", lines)
