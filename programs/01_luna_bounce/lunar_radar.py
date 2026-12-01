import curses
import time

from shared.bus import Subscription
from shared.hud import header, init, progress_bar, quitting, safe_addstr
from shared.render3d import moon


def main(screen):
    init(screen)
    ephemeris, echoes = Subscription("moon"), Subscription("echo")
    data = {}
    flash_until = 0
    while not quitting(screen):
        data = ephemeris.latest() or data
        if echoes.latest():
            flash_until = time.monotonic()+1
        screen.erase()
        header(screen,"// LUNA / EME RADAR")
        if time.time()-data.get("updated",0) < 4:
            rtt = data["rtt_sec"]
            rows = [f"RTT {rtt*1000:.0f} ms  {data['illumination']:.0%} lit",
                    *moon(data["illumination"],data["limb_angle"],data["libration"])]
            if data["in_beam"]:
                rows.append("RTT cycle "+progress_bar(time.monotonic()%rtt/rtt,18))
            else:
                rows.append("OCCLUDED")
            if time.monotonic()<flash_until:
                rows.insert(0,"Q65 DECODE RECEIVED")
        else:
            rows = ["WAITING FOR LUNAR EPHEMERIS"]
        for y,line in enumerate(rows,2):
            safe_addstr(screen,y,1,line)
        screen.refresh()
        time.sleep(0.1)


if __name__ == "__main__":
    curses.wrapper(main)
