# ORBITSVILLE // Cyberdeck OS Master Plan

This document specifies the full architecture and implementation roadmap for upgrading **Orbitsville** into a cross-platform, multi-program *Cyberpunk 2020*-inspired orbital netrunning deck powered exclusively by **real-world space RF, orbital mechanics, and live space infrastructure**.

---

## 1. Core Philosophy & Rules

1. **Zero Fake Telemetry:** Every Program must ingest live, real-world data (WebSDR/KiwiSDR RF streams, NASA DSN XML, CelesTrak TLEs, SatNOGS API, NOAA SWPC solar-flux feeds, RFC 9171 DTN). If a target is occluded or a link is quiet, report `OCCLUDED` or `NO CARRIER` honestly.
2. **Cyberdeck "Programs" Model:** Modules live in `programs/` and are loaded like *CP2020* cyberdeck programs—each declaring a **Program ID**, **Class** (`Decryption`, `Detection`, `Radar`, `Intrusion`, `Controller`, `Sensor`, `Avoidance`, `Daemon`), **MU Footprint**, and live uplink dependencies.
3. **Pure-Terminal High-Resolution Visuals:** All graphics render natively inside `curses` / `tmux` using Unicode Braille (`U+2800`–`U+28FF`, 2x4 sub-pixels per cell) and block-character waterfalls—ensuring 100% compatibility with `cool-retro-term`, SSH, WSL2, Linux TTY, and macOS terminals.
4. **Cross-Platform Nix Purity:** Zero `$(pwd)` paths, zero hardcoded WSL2/PulseAudio assumptions. `nix run github:xD0ri4nx/orbitsville` must execute cleanly on NixOS-WSL2, NixOS bare metal (PipeWire/PulseAudio, X11/Wayland), nix-darwin (macOS), and headless Linux.

---

## 2. Repository Architecture

```text
orbitsville/
├── flake.nix                      # Cross-platform Nix flake (.#default + per-program apps)
├── Agents.md                      # Coding & platform guidelines
├── CyberdeckMasterPlan.md         # This master specification
├── .gitignore                     # Excludes __pycache__, *.pyc, *.log, result, .direnv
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

---

## 3. Program Manifest Specification

Every folder under `programs/` includes a `manifest.json` read by `shared/deck_shell.py`:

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

## 4. Cross-Platform `flake.nix` Overhaul

### Store Purity & Environment
* Bundle `shared/` and `programs/` via Nix store paths (`PYTHONPATH="${./.}"`), never `$(pwd)`.
* Add `numpy` to `pythonEnv` alongside `requests`, `websockets`, and `ephem` to power real-time FFT waterfalls and 3D matrix transforms.
* Support user configuration via environment variables:
  * `ORBITSVILLE_QTH="lat,lon,elev"` (defaulting to Dwingeloo or user station)
  * `ORBITSVILLE_THEME="phosphor-green|amber-crt|arasaka-red|ice-blue"`
  * `ORBITSVILLE_NO_CRT=1` (forces direct `tmux` attach)

### OS-Conditional Dependencies & Fallbacks
* **Linux (`pkgs.stdenv.isLinux`):** Include `pulseaudio`, `pavucontrol`, `cool-retro-term`, and `wsjtx`.
* **macOS (`pkgs.stdenv.isDarwin`):** Omit Linux-only audio/GUI packages; attach directly to `tmux` in the host terminal.
* **Smart GUI Launcher:** Only invoke `cool-retro-term` if the binary exists, `ORBITSVILLE_NO_CRT` is unset, and `[ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]`. Otherwise, `exec tmux attach-session -t <session>`.
* **Smart Audio Bus (Linux):** Check `pactl info >/dev/null 2>&1` before starting `pulseaudio --start` so bare-metal NixOS **PipeWire-Pulse** daemons are respected without conflict.

### Flake App Outputs
* `nix run` (`.#default`): Launches `deck_shell.py` (fast `<1.2s` real-endpoint POST check + interactive Program Loader).
* `nix run .#luna-bounce`, `.#dsn-tap`, `.#graves-ping`, `.#satnogs-dump`, `.#doppler-lock`, `.#ion-flare`, `.#conjunction`, `.#bpv7-relay`: Boots individual Programs directly.

---

## 5. Shared Graphics, Telemetry & IPC Engine (`shared/`)

1. **`shared/canvas.py` (Braille Sub-Pixel Engine):**
   * Implements a `BrailleCanvas(width_chars, height_chars)` yielding `width*2` by `height*4` virtual pixels.
   * Includes Bresenham lines, circles, arcs, filled polygons, Unicode sparklines (`▁▂▃▄▅▆▇█`), and spectral density bars (` ░▒▓█`).
2. **`shared/render3d.py` (3D & Sky-Dome Renderer):**
   * **3D Illuminated Moon:** Renders latitude/longitude wireframe + real-time lunar phase terminator from `ephem` sun-moon elongation.
   * **3D Rotating Earth:** Simplified vector coastline map + real-time day/night solar terminator + live orbital tracks.
   * **Polar Sky-Dome:** Azimuth/Elevation radar (North at top, horizon ring, zenith center) plotting overhead targets.
3. **`shared/bus.py` (Cross-Pane IPC):**
   * Lightweight localhost UDP pub/sub broker so panes react to each other in real time (e.g., ephemeris updates sync radar transit bars; incoming RF decodes trigger visual echo pulses).
4. **`shared/space_wx.py` (Global Cyberdeck Status Bar):**
   * Polls NOAA SWPC GOES X-ray flux and planetary Kp-index (cached every 5 minutes) plus local NTP clock offset.
   * Displays a persistent top telemetry bar across Programs; shifts border accents during active M/X-class solar flares or >1.0s clock drift warnings.

---

## 6. Maxing Out Program 01: `LUNA-BOUNCE`

Upgrade the existing Dwingeloo EME stack (`01_luna_bounce/`):
* **Live PCM FFT Waterfall Pane:** Tee raw `s16le` 8 kHz PCM from `websdr_pull.py` into a rolling 512-point `numpy.fft.rfft` waterfall rendered in real time.
* **True EME Link-Budget Physics:** Upgrade `track_moon.py` to compute:
  * Real-time 2-way EME Doppler shift ($\Delta f = -2 v_r f_0 / c$)
  * Free-Space + Lunar reflection path loss (~250–252 dB)
  * Lunar libration spread (Hz) & Galactic plane sky-noise warning
* **Live IPC & Echo Flashes:** Broadcast `ephem` updates over `shared/bus.py` so `lunar_radar.py` animates the exact millisecond RTT (replacing hardcoded `2.56s`) and flashes a return-echo pulse whenever a real Q65 decode arrives.
* **Maidenhead Grid Bearing:** Extract 4/6-character Maidenhead grid squares from decoded messages to compute and display the transmitting station's great-circle distance and azimuth.
* **WSJT-X Status + Optional Headless `jt9` Mode:** Parse WSJT-X UDP `msg_type == 0` (Heartbeat) and `msg_type == 1` (Status) for live dial-frequency/mode confirmation. Add an optional headless mode piping rolling 60s UTC-aligned `.wav` buffers directly to the `jt9` CLI decoder so EME works without a GUI or PulseAudio on macOS/headless Linux.

---

## 7. New Real-World Space Programs

### Program 02: `DSN-TAP` (NASA/JPL Deep Space Network)
* **Data Source:** `https://eyes.nasa.gov/dsn/data/dsn.xml` (polled every 5s).
* **Panes:**
  1. Active X/Ka-band uplink & downlink matrix (dish ID, spacecraft, frequency GHz, transmit power kW, SNR).
  2. Live Round-Trip Light Time (RTLT) counters for locked interplanetary probes (Voyager 1/2, JWST, MRO, Psyche).
  3. 3D Braille Earth showing Goldstone, Madrid, and Canberra line-of-sight handoffs.

### Program 03: `GRAVES-PING` (Space Surveillance Radar Scatter)
* **Data Source:** Public European WebSDR stream tuned to `143.050 MHz` USB (French military GRAVES bistatic radar).
* **Panes:** Pure-Python `numpy` FFT waterfall + automated Doppler event logger classifying horizontal spikes (ionized meteor trails) vs. diagonal Doppler sweeps (LEO satellites & orbital debris).

### Program 04: `SATNOGS-DUMP` (CubeSat Packet Interceptor)
* **Data Source:** SatNOGS DB API (`https://db.satnogs.org/api/`) + live CelesTrak TLEs.
* **Panes:** Live overhead CubeSat pass scanner with Time-to-LOS countdown, scrolling raw AX.25/CCSDS hex dumps, and ground-station capture metadata.

### Program 05: `DOPPLER-LOCK` (Auto-Tuning Pass Interceptor)
* **Data Source:** CelesTrak TLEs + public WebSDR/KiwiSDR WebSocket control.
* **Behavior:** Tracks an overhead amateur satellite pass, calculates real-time radial velocity, and fires 1 Hz WebSocket retune commands to cancel out $\pm 10\text{ kHz}$ UHF Doppler shift automatically while plotting live signal strength.

### Program 06: `ION-FLARE` (VLF Sudden Ionospheric Disturbance Monitor)
* **Data Source:** Public European KiwiSDR/WebSDR tuned to `23.4 kHz` (DHO38) + NOAA GOES X-ray flux JSON.
* **Behavior:** Plots a live Braille dB strip-chart of VLF signal strength overlaid against solar X-ray class to detect real-time D-layer ionospheric disturbances during solar flares.

### Program 07: `CONJUNCTION` (3D Orbital Debris & Station Tracker)
* **Data Source:** CelesTrak GP/TLE catalogs (ISS, CSS Tiangong, Cosmos-1408 / Fengyun-1C debris clouds).
* **Behavior:** Renders a live 3D Braille rotating Earth with ground-station visibility cones, live orbital shells, and real-time next-pass countdowns for `ORBITSVILLE_QTH`.

### Program 08: `BPv7-RELAY` (Delay-Tolerant Networking Custody Node)
* **Data Source:** Local RFC 9171 Bundle Protocol v7 queue gated by live `ephem` ISS horizon elevation (`EL > 0°`).
* **Behavior:** Holds real queued messages/files in custody storage and physically refuses transmission until the ISS rises above the local horizon, firing the burst during the real pass window.

---

## 8. Phased Execution Order (Highest ROI First)

1. **Phase 1 — Core Engine (`shared/`):** Implement `paths.py`, `theme.py`, `canvas.py`, `render3d.py`, `bus.py`, and `space_wx.py`. Clean up `.gitignore` and remove tracked `.pyc` files.
2. **Phase 2 — Cross-Platform Flake & Deck Shell:** Rewrite `flake.nix` for Nix store purity, Linux/PipeWire/Darwin support, and GUI/headless fallback. Build `shared/deck_shell.py` (POST check + Program Loader).
3. **Phase 3 — Max Out `01_luna_bounce`:** Wire `shared/bus.py`, add the live PCM FFT waterfall, upgrade `track_moon.py` with EME Doppler/path-loss physics, and upgrade `lunar_radar.py` to 3D Braille with real lunar phase and echo pulses.
4. **Phase 4 — Ship Flagship New Programs:** Implement `02_dsn_tap` (zero-audio cross-platform validation), `03_graves_ping` (pure-Python RF FFT), and `07_conjunction` (3D Braille Earth + live TLEs).
5. **Phase 5 — Expand Arsenal:** Implement `04_satnogs_dump`, `05_doppler_lock`, `06_ion_flare`, and `08_bpv7_relay`.