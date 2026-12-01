"""Unicode Braille framebuffer in dot coordinates."""
import math

DENSITY = " ░▒▓█"
DOTS = ((1, 8), (2, 16), (4, 32), (64, 128))


def sparkline(values, low, high):
    bars = "▁▂▃▄▅▆▇█"
    return "".join(bars[min(7, max(0, round(7 * (v-low)/(high-low))))] for v in values)


class BrailleCanvas:
    def __init__(self, width_chars, height_chars):
        self.width = width_chars * 2
        self.height = height_chars * 4
        self.cells = [bytearray(width_chars) for _ in range(height_chars)]

    def dot(self, x, y):
        x, y = round(x), round(y)
        if 0 <= x < self.width and 0 <= y < self.height:
            self.cells[y//4][x//2] |= DOTS[y%4][x%2]

    def rows(self):
        return ["".join(chr(0x2800 + bits) if bits else " " for bits in row) for row in self.cells]

    def line(self, x, y, end_x, end_y):
        x, y, end_x, end_y = map(round, (x, y, end_x, end_y))
        dx, dy = abs(end_x-x), -abs(end_y-y)
        sx, sy = (1 if x < end_x else -1), (1 if y < end_y else -1)
        error = dx + dy
        while True:
            self.dot(x, y)
            if (x, y) == (end_x, end_y):
                break
            twice = 2 * error
            if twice >= dy:
                error += dy
                x += sx
            if twice <= dx:
                error += dx
                y += sy

    def arc(self, x, y, radius, start, end):
        steps = max(1, math.ceil(abs(end-start)*radius))
        for i in range(steps+1):
            angle = start + (end-start)*i/steps
            self.dot(x+radius*math.cos(angle), y+radius*math.sin(angle))

    def circle(self, x, y, radius):
        self.arc(x, y, radius, 0, math.tau)

    def polygon(self, points):
        for y in range(self.height):
            crossings = []
            for (x1,y1),(x2,y2) in zip(points, points[1:]+points[:1]):
                if min(y1,y2) <= y < max(y1,y2):
                    crossings.append(x1+(y-y1)*(x2-x1)/(y2-y1))
            crossings.sort()
            for left,right in zip(crossings[::2], crossings[1::2]):
                for x in range(math.ceil(left), math.floor(right)+1):
                    self.dot(x,y)
