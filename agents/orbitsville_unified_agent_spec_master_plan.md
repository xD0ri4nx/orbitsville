# AGENTS.md — Orbitsville Cyberdeck OS Specification & Implementation Plan

This document is the single source of truth for AI coding agents and contributors working on **Orbitsville**. It defines the project philosophy, cross-platform Nix architecture, external API guardrails, environment template, and phased implementation roadmap.

---

## 1. Core Philosophy & Hard Rules

1. **Real-World Space Tech Only:** Every Program in `programs/` must interface with real, live space infrastructure, public radio astronomy receivers, orbital ephemerides, or actual space-grade protocols (EME moonbounce, NASA DSN, GRAVES radar scatter, SatNOGS, CelesTrak TLEs, NOAA SWPC, RFC 9171 DTN).
2. **Zero Fake Telemetry:** Never generate mocked/random sci-fi numbers, fake callsigns, or simulated decodes. If a satellite is below the horizon or a signal is absent, honestly report `OCCLUDED` or `NO CARRIER`.
3. **Cyberpunk 2020 "Programs" Model:** Modules live in `programs/` and are loaded like *CP2020* cyberdeck programs—each declaring a **Program ID**, **Class** (`Decryption`, `Detection`, `Radar`, `Intrusion`, `Controller`, `Sensor`, `Avoidance`, `Daemon`), **MU Footprint**, and live uplink dependencies.
4. **Pure-Terminal High-Resolution Visuals:** All graphics render natively inside `curses` / `tmux` using Unicode Braille (`U+2800`–`U+28FF`, 2x4 sub-pixels per cell) and block-character waterfalls—ensuring 100% compatibility with `cool-retro-term`, SSH, WSL2, Linux TTY, and macOS terminals.

---

## 2. Repository Layout

```text
orbitsville/
├── flake.nix                      # Cross-platform Nix flake (.#default + per-program apps)
├── Agents.md                      # This unified specification & implementation plan
├── .env.example                   # Environment template (copy to gitignored .env)
├── .gitignore                     # Excludes __pycache__, *.pyc, *.log, .env, result, .direnv
├── shared/
│   ├── __init__.py
│   ├── paths.py                   # XDG state/cache paths (~/.local/state/orbitsville, ~/.cache/orbitsville)
│   ├── theme.py                   # Color palettes (phosphor-green, amber-crt, arasaka-red, ice-blue)
│   ├── canvas.py                  # 2x4 Unicode Braille sub-pixel framebuffer + line/circle/sparkline primitives
│   ├── render3d.py                # 3D wireframe projection (Moon w/ phase, Earth w/ terminator, Polar Sky-Dome)
│   ├── bus.py                     # Zero-dependency localhost UDP/Unix-socket cross-pane IPC event bus
│   ├── space_wx.py                # Cached NOAA SWPC X-ray/Kp space-weather poller + NTP clock offset checker
│   └── deck_shell.py              # Interactive Cyberdeck Program Loader TUI + real-endpoint POST boot check
└── programs/
    ├── 01_luna_bounce/            # [Decryption / RF] 70cm Dwingeloo EME Moonbounce + FFT waterfall
    ├── 02_dsn_tap/                # [Detection] NASA/JPL Deep Space Network live interplanetary sniffer
    ├── 03_graves_ping/            # [Radar / FFT] 143.050 MHz GRAVES space-surveillance radar scatter
    ├── 04_satnogs_dump/           # [Intrusion] Global CubeSat AX.25/CCSDS hex frame interceptor
    ├── 05_doppler_lock/           # [Controller] Live Doppler-compensating WebSDR satellite pass tracker
    ├── 06_ion_flare/              # [Sensor] VLF 23.4 kHz DHO38 Sudden Ionospheric Disturbance monitor
    ├── 07_conjunction/            # [Avoidance] 3D Braille Earth + live ISS/Tiangong/Debris orbital tracker
    └── 08_bpv7_relay/             # [Daemon] Real RFC 9171 DTN custody node gated by live ISS horizon passes
```

### Program Manifest (`manifest.json`)
Every folder under `programs/` must include a `manifest.json` read by `shared/deck_shell.py`:
```json
{
  "id": "LUNA-BOUNCE",
  "slug": "luna-bounce",
  "class": "DECRYPTION / RF",
  "mu": 4,
  "protocol": "432.065 MHz USB // Q65-B EME",
  "requires_audio": true,
  "platforms": ["linux", "darwin"],
  "description": "70cm Earth-Moon-Earth moonbounce receiver, FFT waterfall & lunar ephemeris radar."
}
```

---

## 3. Cross-Platform Nix & Runtime Mandates

Orbitsville must run cleanly on **NixOS-WSL2**, **NixOS bare metal (X11/Wayland, PipeWire/PulseAudio)**, **nix-darwin (macOS)**, and **headless Linux**.

* **No `$(pwd)` Paths:** Never reference `$(pwd)/scripts` inside `flake.nix` runners. Always reference repository assets via Nix store paths (`PYTHONPATH="${./.}"`, `${./programs/01_luna_bounce}`) so `nix run github:xD0ri4nx/orbitsville` works from any directory.
* **Python Dependencies:** Include `requests`, `websockets`, `ephem`, and `numpy` in `pythonEnv`.
* **OS-Conditional Dependencies:**
  * `pkgs.lib.optionals pkgs.stdenv.isLinux [ pkgs.pulseaudio pkgs.pavucontrol pkgs.cool-retro-term pkgs.wsjtx ]`
  * `pkgs.lib.optionals pkgs.stdenv.isDarwin [ ]` (omit Linux-only audio/GUI packages; attach directly to `tmux`).
* **Smart GUI Fallback:** Only invoke `cool-retro-term` if the binary exists, `ORBITSVILLE_NO_CRT` is not `1`, and `[ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]`. Otherwise, `exec tmux attach-session -t <session>`.
* **Smart Audio Bus (Linux):** Check `pactl info >/dev/null 2>&1` before running `pulseaudio --start` so bare-metal NixOS **PipeWire-Pulse** daemons are respected without conflict. Unload `lunar_sink` cleanly in `trap cleanup EXIT INT TERM`.
* **State & Logs:** Never write to the read-only Nix store. Persist logs to `${XDG_STATE_HOME:-$HOME/.local/state}/orbitsville/` and caches/IPC files to `${XDG_CACHE_HOME:-$HOME/.cache}/orbitsville/`.
* **Flake Apps:** Expose `apps.default` (launches `deck_shell.py`) plus direct runners: `apps.luna-bounce`, `apps.dsn-tap`, `apps.graves-ping`, `apps.satnogs-dump`, `apps.doppler-lock`, `apps.ion-flare`, `apps.conjunction`, and `apps.bpv7-relay`.

---

## 4. Python & TUI Coding Standards

* **Defensive `curses` Rendering:** Always guard `addch`/`addstr` calls against terminal boundaries and handle small pane dimensions gracefully without crashing.
* **Clean Stdout/Stderr Separation:** Any script designed to be piped (e.g., `websdr_pull.py` emitting raw PCM) must write **only** binary payload to `sys.stdout.buffer` and route all status/error logs to `sys.stderr`.
* **Resilient Networking:** WebSocket and HTTP pollers must implement explicit timeouts (`timeout=10`) and reconnection backoff so a dropped ground station never freezes the deck.
* **Graceful Shutdown:** All `tmux` panes and background audio bridges must terminate cleanly on `SIGINT`/`SIGTERM`.

---

## 5. External API Rate-Limits, Auth & Caching Guardrails

All network pollers must strictly respect upstream rate limits and persist caches under `${XDG_CACHE_HOME:-$HOME/.cache}/orbitsville/`. Never hammer public space infrastructure during development or restart loops.

* **CelesTrak GP Orbital Data (`celestrak.org`):**
  * **2-Hour Disk Cache (Mandatory):** Cache responses on disk with a TTL of **at least 7200 seconds (2 hours)**. Never re-fetch on script restart if the cache is younger than 2 hours.
  * **Format & Compression:** Always request `FORMAT=csv` (never legacy `FORMAT=tle`, which can return `404`) and send `Accept-Encoding: gzip`.
  * **Ban Prevention:** On `HTTP 403` or `HTTP 429`, fall back to the stale local cache, log `[WARN]` to `stderr`, and back off for at least 60 minutes.
* **SatNOGS DB API (`db.satnogs.org/api/`):**
  * **Auth:** Send `Authorization: Token <SATNOGS_DB_API_TOKEN>` (must be a SatNOGS DB token).
  * **Missing Token:** If unset/empty, do not crash; display `[AUTH REQUIRED: SET SATNOGS_DB_API_TOKEN IN .env]` and remain idle.
  * **Rate Limit:** Strictly throttle to $\le 6$ requests per minute (minimum 12-second interval) and honor `Retry-After` on `HTTP 429`.
* **NASA Deep Space Network (`eyes.nasa.gov/dsn/data/dsn.xml`):**
  * Append `?r=<unix_timestamp>` to bypass CDN caching; poll no faster than once every **5 seconds**.
* **NOAA SWPC Space Weather (`services.swpc.noaa.gov`):**
  * Cache GOES X-ray flux and planetary Kp-index JSON feeds for **5 minutes (300 seconds)** on disk so all `tmux` panes share one upstream fetch.
* **Public WebSDR & KiwiSDR Streams:**
  * **Single Connection Discipline:** Never open duplicate WebSocket connections to the same SDR host from multiple panes. Stream once and fan out PCM/FFT data locally via `shared/bus.py` or a local pipe.
  * **Reconnect Backoff:** Exponential backoff (5s to 60s) or failover to the next URL in `ORBITSVILLE_*_SDRS`.

---

## 6. Environment Configuration (`.env.example`)

Create `.env.example` in the repo root (and ensure `.env` is in `.gitignore`):

```bash
# Observer Ground Station (QTH) — decimal degrees & elevation in meters
ORBITSVILLE_QTH_LAT="52.812"
ORBITSVILLE_QTH_LON="6.396"
ORBITSVILLE_QTH_ELEV="25"

# Visuals & Runtime (phosphor-green | amber-crt | arasaka-red | ice-blue)
ORBITSVILLE_THEME="phosphor-green"
ORBITSVILLE_NO_CRT="0"

# External API Tokens
SATNOGS_DB_API_TOKEN=""
NASA_API_KEY="DEMO_KEY"

# Public SDR Endpoints (comma-separated failover lists)
ORBITSVILLE_EME_SDR="websdr.camras.nl:8901"
ORBITSVILLE_GRAVES_SDRS=""
ORBITSVILLE_VLF_SDRS=""
```

---

## 7. Phased Implementation Roadmap

### Phase 1: Hygiene & Core Engine (`shared/`)
- [ ] Add `.gitignore` (ignore `__pycache__/`, `*.pyc`, `*.log`, `.env`, `result`, `.direnv/`) and remove tracked `scripts/__pycache__/*.pyc`.
- [ ] Create `.env.example` as specified in Section 6.
- [ ] Build `shared/paths.py` (XDG state/cache resolution) and `shared/theme.py` (4 CRT palettes).
- [ ] Build `shared/canvas.py` (`BrailleCanvas` 2x4 sub-pixel framebuffer, lines, circles, arcs, Unicode sparklines `▁▂▃▄▅▆▇█`, spectral blocks ` ░▒▓█`).
- [ ] Build `shared/render3d.py` (3D illuminated Moon w/ `ephem` phase terminator, 3D rotating Earth w/ day/night terminator, Polar Sky-Dome radar).
- [ ] Build `shared/bus.py` (localhost UDP pub/sub IPC broker for cross-pane events).
- [ ] Build `shared/space_wx.py` (5-min cached NOAA SWPC X-ray/Kp poller + local NTP clock offset checker).

### Phase 2: Cross-Platform `flake.nix` & Deck Shell
- [ ] Rewrite `flake.nix` for Nix store purity, OS-conditional packages (Linux/WSL2/PipeWire/Darwin), and automatic `cool-retro-term` to headless `tmux` fallback.
- [ ] Build `shared/deck_shell.py`: fast `<1.2s` skippable POST check (verifying NTP sync, CelesTrak cache, WebSDR reachability, audio backend) + interactive *CP2020* Program Loader TUI reading `programs/*/manifest.json`.

### Phase 3: Max Out Program 01 (`programs/01_luna_bounce/`)
- [ ] Migrate `websdr_pull.py`, `orbitsville_terminal.py`, `track_moon.py`, and `lunar_radar.py` into `programs/01_luna_bounce/` with `manifest.json`.
- [ ] Tee raw `s16le` 8 kHz PCM into a rolling 512-point `numpy.fft.rfft` live waterfall pane.
- [ ] Upgrade `track_moon.py` with true EME physics: 2-way Doppler shift ($\Delta f = -2 v_r f_0 / c$), Free-Space + Lunar path loss (~250–252 dB), libration spread, and galactic-plane sky-noise warning.
- [ ] Wire `shared/bus.py` so `lunar_radar.py` renders a 3D Braille lunar-phase Moon, syncs its transit bar to live millisecond RTT, and flashes a return-echo pulse on real Q65 decodes.
- [ ] Parse WSJT-X UDP `msg_type == 0` (Heartbeat) & `1` (Status), extract Maidenhead grid bearings from decodes, and add an optional headless `jt9` CLI decoder mode (rolling 60s UTC-aligned `.wav` buffers) for macOS/headless Linux.

### Phase 4: Ship Flagship New Programs
- [ ] **`02_dsn_tap`:** Poll NASA DSN XML every 5s; render active X/Ka-band uplink/downlink matrix, live Round-Trip Light Time (RTLT) counters, and 3D Braille Earth showing Goldstone/Madrid/Canberra line-of-sight.
- [ ] **`03_graves_ping`:** Stream `143.050 MHz` USB from European WebSDR; run pure-Python `numpy` FFT waterfall flagging horizontal meteor-trail pings vs. diagonal LEO satellite Doppler sweeps.
- [ ] **`07_conjunction`:** Fetch 2-hour cached CelesTrak CSV GP catalogs (ISS, Tiangong, major debris clouds); render 3D Braille Earth with live orbital tracks, visibility cones, and next-pass countdowns for `ORBITSVILLE_QTH`.

### Phase 5: Expand Arsenal
- [ ] **`04_satnogs_dump`:** Authenticated SatNOGS DB telemetry poller ($\le 6$ req/min) + overhead pass scanner + raw AX.25/CCSDS hex dump.
- [ ] **`05_doppler_lock`:** Live CelesTrak TLE pass tracker sending 1 Hz WebSocket retune commands to cancel $\pm 10\text{ kHz}$ UHF Doppler shift.
- [ ] **`06_ion_flare`:** Stream `23.4 kHz` DHO38 VLF KiwiSDR + NOAA GOES X-ray flux overlay strip-chart for Sudden Ionospheric Disturbance detection.
- [ ] **`08_bpv7_relay`:** Real RFC 9171 Delay-Tolerant Networking custody queue gated by live `ephem` ISS horizon elevation (`EL > 0°`).

---

## 8. Verification Checklist Before Committing

1. `nix flake check` passes without evaluation errors.
2. `nix run .#<program>` succeeds when invoked from `/tmp` (proving zero reliance on `$(pwd)`).
3. Headless fallback test: `DISPLAY= WAYLAND_DISPLAY= nix run .#dsn-tap` attaches cleanly to `tmux`.
4. CelesTrak cache test: restarting `07_conjunction` within 2 hours hits `~/.cache/orbitsville/` with zero upstream HTTP requests.
5. No `__pycache__`, `.pyc`, `.log`, or `.env` files are tracked in git.