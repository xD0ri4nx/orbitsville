# AGENTS.md — Orbitsville Coding & Architecture Guidelines

This document defines the rules, architecture, and cross-platform constraints for AI agents and contributors working on **Orbitsville**.

---

## 1. Project Philosophy (Hard Rules)

1. **Real-World Space Tech Only:** Every module in `nodes/` must interface with real, live space infrastructure, public radio astronomy receivers, orbital ephemerides, or actual space-grade protocols (e.g., EME moonbounce, NASA DSN, GRAVES radar scatter, SatNOGS, RFC 9171 DTN).
2. **Zero Fake Telemetry:** Never generate mocked/random sci-fi numbers, fake callsigns, or simulated decodes. If a satellite is below the horizon or a signal is absent, the terminal must honestly report `OCCLUDED` or `NO CARRIER`.
3. **Cyberpunk 2020 Aesthetic:** Present real data through a dense, monochrome/amber/phosphor-green `tmux` + `curses` cyberdeck interface inspired by *Cyberpunk 2020: Deep Space*.

---

## 2. Repository Layout

```text
orbitsville/
├── flake.nix                  # Cross-platform Nix flake (exposes .#default, .#eme, .#dsn, etc.)
├── Agents.md                  # This file
├── ImplementationPlan.md      # Migration & feature roadmap
├── shared/
│   ├── __init__.py
│   ├── hud.py                 # Reusable curses widgets (borders, progress bars, safe_addstr)
│   └── ephem_utils.py         # Shared observer config, TLE caching, RTT light-time math
└── nodes/
    ├── 01_dwingeloo_eme/      # 70cm Earth-Moon-Earth Q65 moonbounce stack
    ├── 02_dsn_uplink/         # NASA/JPL Deep Space Network live XML sniffer
    ├── 03_graves_scatter/     # 143.050 MHz GRAVES space-radar FFT scatter detector
    ├── 04_satnogs_burst/      # SatNOGS CubeSat telemetry & TLE pass tracker
    └── 05_bpv7_custody/       # RFC 9171 Delay-Tolerant Networking node gated by ISS passes
```

---

## 3. Nix & Cross-Platform Mandates

Orbitsville must run cleanly on **NixOS-WSL2**, **NixOS bare metal (X11/Wayland, PipeWire/PulseAudio)**, **nix-darwin (macOS)**, and **generic Linux with Nix**.

* **No `$(pwd)` Paths:** Never reference `$(pwd)/scripts` inside `flake.nix` runners. Always reference repository assets via Nix store paths (e.g., `${./nodes/01_dwingeloo_eme}`) so `nix run github:xD0ri4nx/orbitsville` works from any working directory.
* **OS-Conditional Dependencies:** Use `pkgs.lib.optionals pkgs.stdenv.isLinux [...]` and `pkgs.lib.optionals pkgs.stdenv.isDarwin [...]` in `flake.nix`.
  * **Linux-only packages:** `pulseaudio`, `pavucontrol`, `cool-retro-term` (if broken/unbuilt on Darwin).
  * **Cross-platform packages:** `python3`, `tmux`, `curl`, `jq`.
* **Runtime GUI Fallback:** Before launching `cool-retro-term`, wrapper scripts **must** check for an active graphical session (`[ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]`) and verify the binary exists. If running headless, over SSH, or on macOS without CRT, attach directly to `tmux` in the host terminal.
* **Audio Bus Abstraction (RF Nodes):**
  * **Linux (PipeWire or PulseAudio):** Both expose `pactl` and `pacat`. Check `pactl info` before attempting to start a standalone `pulseaudio` daemon—do **not** kill or conflict with an active PipeWire-Pulse daemon on bare-metal NixOS.
  * **macOS (nix-darwin):** PulseAudio virtual sinks do not route into CoreAudio apps. Audio-dependent nodes must detect `Darwin`, skip `pactl`, and either stream directly to a Python DSP pipeline (preferred for pure-Python nodes like GRAVES) or print clear CoreAudio/BlackHole routing instructions for external decoders like WSJT-X.
* **State & Logs:** Never write logs into the read-only Nix store. Write persistent logs and TLE caches to `${XDG_STATE_HOME:-$HOME/.local/state}/orbitsville/` (creating the directory on startup).

---

## 4. Python & TUI Coding Standards

* **Defensive `curses` Rendering:** Always guard `addch`/`addstr` calls against terminal boundaries and handle small pane dimensions gracefully without crashing.
* **Clean Stdout/Stderr Separation:** Any script designed to be piped (e.g., `websdr_pull.py` emitting raw PCM) must write **only** binary payload to `sys.stdout.buffer` and route all status/error logs to `sys.stderr`.
* **Resilient Networking:** WebSocket and HTTP pollers must implement exponential or fixed backoff reconnection loops and explicit timeouts (`timeout=10`) so a dropped ground station never freezes the deck.
* **Graceful Shutdown:** All `tmux` panes and background audio bridges must terminate cleanly on `SIGINT`/`SIGTERM` via shell `trap cleanup EXIT INT TERM`.

---

## 5. Verification Checklist Before Committing

1. `nix flake check` passes without evaluation errors.
2. `nix run .#<node>` works when invoked from `/tmp` (proving zero reliance on `$(pwd)`).
3. Headless test: `DISPLAY= WAYLAND_DISPLAY= nix run .#<node>` falls back cleanly to `tmux` in the current terminal.
4. No `__pycache__` or `.pyc` files are tracked in git (ensure `.gitignore` excludes them).