"""Clipped curses drawing and a common live panel loop."""

import curses
import time

from shared.theme import accent


def safe_addstr(screen, y, x, value, attr=0):
    height, width = screen.getmaxyx()
    if 0 <= y < height and 0 <= x < width - 1:
        try:
            screen.addstr(y, x, str(value)[:width - x - 1], attr)
        except curses.error:
            pass


def safe_addch(screen, y, x, char):
    safe_addstr(screen, y, x, char)


def header(screen, title):
    safe_addstr(screen, 0, 1, title, curses.A_BOLD)
    safe_addstr(screen, 1, 1, "=" * min(len(title), screen.getmaxyx()[1]))


def progress_bar(fraction, width):
    filled = int(max(0, min(1, fraction)) * width)
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def init(screen):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    if curses.has_colors():
        curses.start_color()
        curses.init_pair(1, getattr(curses, "COLOR_" + accent().upper()), curses.COLOR_BLACK)
        screen.bkgd(" ", curses.color_pair(1))
    screen.nodelay(True)


def quitting(screen):
    return screen.getch() in (ord("q"), ord("Q"), 27)


def panel(title, lines, interval=1):
    def draw(screen):
        init(screen)
        offset = 0
        while True:
            key = screen.getch()
            if key in (ord("q"), ord("Q"), 27):
                return
            values = list(lines())
            height = max(1, screen.getmaxyx()[0] - 3)
            step = {curses.KEY_DOWN: 1, curses.KEY_UP: -1,
                    curses.KEY_NPAGE: height, curses.KEY_PPAGE: -height}.get(key, 0)
            offset = min(max(0, len(values) - height), max(0, offset + step))
            screen.erase()
            header(screen, title)
            for index, value in enumerate(values[offset:offset+height], 3):
                safe_addstr(screen, index, 1, value)
            screen.refresh()
            time.sleep(interval)

    curses.wrapper(draw)
