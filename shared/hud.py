"""Clipped curses drawing and a common live panel loop."""

import curses
import time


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
    screen.nodelay(True)


def quitting(screen):
    return screen.getch() in (ord("q"), ord("Q"), 27)


def panel(title, lines, interval=1):
    def draw(screen):
        init(screen)
        while not quitting(screen):
            screen.erase()
            header(screen, title)
            for index, value in enumerate(lines(), 3):
                safe_addstr(screen, index, 1, value)
            screen.refresh()
            time.sleep(interval)

    curses.wrapper(draw)
