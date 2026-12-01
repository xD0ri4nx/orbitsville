#!/usr/bin/env python3
"""
Orbitsville EME Radar & Wireframe Vector Display (Pane 3)
"""

import curses
import math
import time


from shared.hud import header, init, progress_bar, quitting, safe_addch, safe_addstr
from shared.paths import cache_dir, read_snapshot


def draw_wireframe_moon(
    stdscr, center_y: int, center_x: int, radius: int, angle: float
) -> None:
    # Latitude rings
    num_lat = 7
    for i in range(1, num_lat):
        lat = (math.pi / num_lat) * i - (math.pi / 2)
        r_ring = radius * math.cos(lat)
        y_offset = int(radius * math.sin(lat) * 0.55)

        for deg in range(0, 360, 20):
            rad = math.radians(deg + angle)
            x = int(r_ring * math.cos(rad))
            y = int(y_offset + (r_ring * math.sin(rad) * 0.2))
            safe_addch(stdscr, center_y + y, center_x + x, ".")

    # Longitude ribs
    num_lon = 8
    for i in range(num_lon):
        lon_angle = math.radians((i * (180 / num_lon)) + angle)
        for deg in range(-90, 90, 15):
            rad = math.radians(deg)
            y = int(radius * math.sin(rad) * 0.55)
            x = int(radius * math.cos(rad) * math.sin(lon_angle))
            char = ":" if math.cos(lon_angle) >= 0 else "."
            safe_addch(stdscr, center_y + y, center_x + x, char)

    # Outer horizon silhouette
    for deg in range(0, 360, 10):
        rad = math.radians(deg)
        x = int(radius * math.cos(rad))
        y = int(radius * math.sin(rad) * 0.55)
        safe_addch(stdscr, center_y + y, center_x + x, "o")


def main(stdscr) -> None:
    init(stdscr)
    directory = cache_dir()
    while not quitting(stdscr):
        stdscr.erase()
        height, width = stdscr.getmaxyx()
        header(stdscr, "// EME RADAR / 25M DISH VECTOR")
        data = read_snapshot("luna_ephem.json", 4, directory)
        if "error" in data:
            safe_addstr(stdscr, 3, 1, data["error"])
        else:
            rtt = data["rtt_sec"]
            visible = data["in_beam"]
            phase = (time.monotonic() % rtt) / rtt
            safe_addstr(stdscr, 3, 1, f"RTT {rtt:.3f} s   " +
                        ("ABOVE HORIZON" if visible else "OCCLUDED"))
            if height >= 11 and width >= 32:
                moon_x, moon_y = int(width * 0.72), height // 2 + 1
                radius = min(width // 7, (height - 5) // 2)
                draw_wireframe_moon(stdscr, moon_y, moon_x, radius, data["az"])
                dish_x, dish_y = 2, height - 3
                safe_addstr(stdscr, dish_y, dish_x, "[(=)]")
                if visible:
                    for step in range(1, 15):
                        ratio = step / 15
                        x = int(dish_x + 6 + ratio * (moon_x - radius - dish_x - 6))
                        y = int(dish_y + ratio * (moon_y - dish_y))
                        safe_addch(stdscr, y, x, "*" if abs(ratio - phase) < 0.07 else ".")
                    safe_addstr(stdscr, height - 1, 1,
                                "RTT CYCLE " + progress_bar(phase, min(24, width - 15)))
        stdscr.refresh()
        time.sleep(0.1)


if __name__ == "__main__":
    curses.wrapper(main)
