# ImplementationPlan.md — Orbitsville Multi-Module Refactor

This plan migrates **Orbitsville** from a single-purpose WSL2 EME script bundle into a modular, cross-platform Nix cyberdeck hosting multiple real-world space-technology nodes.

---

## Phase 1: Repository Hygiene & Directory Restructuring

- [ ] **Add `.gitignore`:** Ignore `__pycache__/`, `*.pyc`, `*.log`, `.direnv/`, and `result`. Remove tracked `scripts/__pycache__/*.pyc` from git history/index.
- [ ] **Create Shared Library (`shared/`):**
  - `shared/hud.py`: Extract `safe_addch`, `safe_addstr`, header bars, and progress bar helpers currently duplicated across `lunar_radar.py` and `track_moon.py`.
  - `shared/paths.py`: Centralize XDG state/cache directory resolution (`~/.local/state/orbitsville/` for logs, `~/.cache/orbitsville/` for TLEs and IPC JSON files).
- [ ] **Relocate Node 01 (`nodes/01_dwingeloo_eme/`):**
  - Move `websdr_pull.py`, `orbitsville_terminal.py`, `track_moon.py`, and `lunar_radar.py` into `nodes/01_dwingeloo_eme/`.
  - Update `orbitsville_terminal.py` to write `lunar_decodes.log` to the XDG state directory instead of the current working directory.

---

## Phase 2: Cross-Platform `flake.nix` Architecture

Refactor `flake.nix` to eliminate WSL2/PulseAudio assumptions and support **NixOS-WSL2**, **NixOS bare metal**, **nix-darwin**, and **generic Linux**.

### Key Flake Changes
- [ ] **Store-Pure Script Packaging:** Replace `SCRIPT_DIR="$(pwd)/scripts"` with Nix store paths (`${./nodes/01_dwingeloo_eme}` and `PYTHONPATH="${./.}"`).
- [ ] **Platform-Aware Package Sets:**
  ```nix
  isLinux = pkgs.stdenv.isLinux;
  isDarwin = pkgs.stdenv.isDarwin;

  linuxAudioPkgs = pkgs.lib.optionals isLinux [ pkgs.pulseaudio pkgs.pavucontrol ];
  guiTermPkgs = pkgs.lib.optionals isLinux [ pkgs.cool-retro-term ];
  ```
- [ ] **Smart Terminal Launcher (`launch_deck` helper):**
  - Launch the `tmux` session detached with the node's pane layout.
  - Check if `cool-retro-term` is available **and** a graphical display is active (`[ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]`).
  - If yes: attach via `cool-retro-term -e tmux attach-session -t <session>`.
  - If no (SSH, TTY, macOS, or `--no-crt` flag): attach directly via `exec tmux attach-session -t <session>`.
- [ ] **Smart Audio Bus Setup (PipeWire + PulseAudio + Darwin):**
  - On Linux: check if an audio server is already responding (`pactl info >/dev/null 2>&1`). Only run `pulseaudio --start` if no server (e.g., PipeWire-Pulse) is active. Create `lunar_sink` via `pactl load-module module-null-sink` and unload it in `cleanup()`.
  - On macOS: bypass `pactl` cleanly and log a notice if an external CoreAudio loopback (e.g., BlackHole) is required for WSJT-X.
- [ ] **Multi-App Flake Outputs:**
  - `apps.default`: Interactive TUI **Cyberdeck Uplink Selector** menu allowing the user to pick which orbital node to boot.
  - `apps.eme`: Boots `01_dwingeloo_eme` directly.
  - `apps.dsn`: Boots `02_dsn_uplink` directly.
  - `apps.graves`: Boots `03_graves_scatter` directly.
  - `apps.satnogs`: Boots `04_satnogs_burst` directly.
  - `apps.dtn`: Boots `05_bpv7_custody` directly.

---

## Phase 3: Hardening Node 01 (`01_dwingeloo_eme`)

- [ ] **Live RTT Sharing:** Have `track_moon.py` atomically write current ephemeris (`az`, `el`, `dist_km`, `rtt_sec`, `in_beam`) to `~/.cache/orbitsville/luna_ephem.json` every second. Update `lunar_radar.py` to read `rtt_sec` dynamically instead of hardcoding `2.56s`.
- [ ] **WSJT-X Heartbeat & Status Parsing:** Extend `orbitsville_terminal.py` to parse UDP `msg_type == 0` (Heartbeat) and `msg_type == 1` (Status) so the header displays live dial frequency, mode, and decoder link status during quiet 60-second Q65 intervals.

---

## Phase 4: Implementing New Real-World Space Nodes

Build each node as a self-contained folder under `nodes/` with a 3-pane `tmux` layout.

### Node 02: NASA Deep Space Network Sniffer (`nodes/02_dsn_uplink/`)
*Zero audio/GUI dependencies — ideal first cross-platform validation target.*
- [ ] `dsn_poller.py`: Polls `https://eyes.nasa.gov/dsn/data/dsn.xml` every 5 seconds, parses active dishes (Goldstone, Madrid, Canberra), frequencies (X/Ka-band), power (kW), and spacecraft targets.
- [ ] `dsn_terminal.py` (Pane 1): Live scrolling link matrix of active interplanetary uplinks/downlinks and signal-to-noise ratios.
- [ ] `dsn_lighttime.py` (Pane 2): Live Round-Trip Light Time (RTLT) readout for locked probes (e.g., Voyager 1, JWST, MRO).
- [ ] `dsn_earth_vector.py` (Pane 3): ASCII visualization of the 3 DSN complexes and current Earth rotation line-of-sight.

### Node 03: GRAVES Space Surveillance Radar Scatter (`nodes/03_graves_scatter/`)
*Pure-Python DSP — works identically on Linux, WSL2, and macOS without PulseAudio/WSJT-X.*
- [ ] Add `numpy` to `pythonEnv` in `flake.nix`.
- [ ] `graves_pull.py`: Streams public European WebSDR audio tuned to `143.050 MHz` USB.
- [ ] `graves_fft.py`: Runs real-time FFT on the PCM stream, renders an ASCII waterfall, and flags Doppler pings (meteor trails vs. LEO satellite passes).

### Node 04: SatNOGS CubeSat Packet Interceptor (`nodes/04_satnogs_burst/`)
- [ ] `satnogs_poller.py`: Fetches live decoded telemetry frames from `https://db.satnogs.org/api/` and current TLEs from CelesTrak.
- [ ] `pass_tracker.py`: Uses `ephem` to compute live overhead passes and Time-to-LOS countdowns for the user's configured lat/lon.
- [ ] `hex_dump.py`: Displays incoming raw AX.25/CCSDS hex bursts and ground station metadata.

### Node 05: Delay-Tolerant Networking Node (`nodes/05_bpv7_custody/`)
- [ ] Implement a lightweight RFC 9171 Bundle Protocol v7 queue manager (or wrap `dtn7-rs` / `ion-dtn` via Nix).
- [ ] Gate bundle transmission on live `ephem` ISS horizon elevation (`EL > 0°`), holding queued payloads in custody storage until a real orbital pass window opens.

---

## Phase 5: Documentation & Release

- [ ] Update `README.md` with per-node documentation, `nix run .#<node>` commands, and platform notes (WSL2, NixOS PipeWire, macOS).
- [ ] Verify `nix flake check` and test `nix run` on Linux (GUI + headless) and Darwin.