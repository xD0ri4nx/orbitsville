import os

COLORS = {"phosphor-green": "green", "amber-crt": "yellow",
          "arasaka-red": "red", "ice-blue": "cyan"}


def accent():
    return COLORS.get(os.getenv("ORBITSVILLE_THEME"), "green")


if __name__ == "__main__":
    print(accent())
