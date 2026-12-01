# Orbitsville

Orbitsville is a Nix-powered terminal deck for live radio reception, orbital tracking, and delay-tolerant networking. The program loader reads eight manifests and opens each program in a private tmux session. The top bar shows the latest available GOES soft X-ray class, planetary Kp and estimated clock offset.

## Repository layout

```text
flake.nix       Nix apps, packages, and development shell
flake.lock      Pinned Nix inputs
programs/       Eight numbered program directories with Python panes and manifest.json
shared/         Program loader, tmux launcher, terminal rendering, and feed utilities
tests/          WebSDR audio decoder regression test
agents/         Contributor guidance and historical project plans
.env.example    Optional environment configuration
```

`shared/deck_shell.py` reads the manifests in directory order to build the loader menu. The flake exposes each manifest's slug as a direct app and passes its pane commands to `shared/launch_deck.sh`.

## Launch

Enable the Nix `nix-command` and `flakes` experimental features. Run `nix run` from the checkout or `nix run github:xD0ri4nx/orbitsville` for the published revision. Enter a number or program slug at the loader prompt.

| Direct app | Dashboard |
| --- | --- |
| `nix run .#luna-bounce` | Dwingeloo receiver, Q65 decodes, lunar link budget and FFT waterfall |
| `nix run .#dsn-tap` | DSN link matrix, round-trip light times and Earth with active dish vectors |
| `nix run .#graves-ping` | Radar waterfall, candidate echoes and receiver status |
| `nix run .#satnogs-dump` | CubeSat passes, ground-station telemetry and raw frames |
| `nix run .#doppler-lock` | FO-29 beacon pass, predicted Doppler, WebSDR tuning and audio level |
| `nix run .#ion-flare` | DHO38 carrier amplitude and GOES long-channel flux |
| `nix run .#conjunction` | ISS, Tiangong and debris orbits, sky view and next pass |
| `nix run .#bpv7-relay` | ISS horizon gate, persistent bundle queue and peer handoff |

The shorter app names `eme`, `dsn`, `graves`, `satnogs` and `dtn` still work. Set `ORBITSVILLE_NO_CRT=1` for direct terminal use. Set `ORBITSVILLE_THEME` to `phosphor-green` (default), `amber-crt`, `arasaka-red` or `ice-blue`.

Run `nix run . -- --skip-post` to skip the loader's startup checks. To use the environment template, copy `.env.example` to `.env`, edit it, and load it with `set -a; source .env; set +a` before starting the deck. Already-running decks keep the environment they started with.

On Linux with a graphical session and cool-retro-term enabled, the Terminal Selector offers **1** for your current terminal, **2** for cool-retro-term, and **q** to quit. Headless, SSH, and macOS sessions open in the current terminal. Append `-- --no-crt` to open in the current terminal or `-- --crt` to request cool-retro-term and fall back to the current terminal if needed.

From another directory, use `nix run /path/to/orbitsville#dsn` or `nix run github:xD0ri4nx/orbitsville#dsn`. tmux uses its own socket and ends the deck on detach. Use **Ctrl+b**, then an arrow key to switch panes, **Ctrl+b z** to zoom, or **Ctrl+b d** to detach. Use the arrow or Page Up and Page Down keys to scroll a telemetry panel. Press **q** to close the focused pane.

## Dwingeloo EME

The receiver tunes CAMRAS to **432.065 MHz USB**. The Linux runner connects to PipeWire-Pulse or PulseAudio and routes the demodulated audio to a temporary `lunar_sink`. With a graphical session it also starts WSJT-X. For WSJT-X, select `lunar_sink.monitor` as the mono input, configure UDP reporting to **127.0.0.1:2237**, and set **Q65-B, 60 s** for compatible signals. The monitor updates dial frequency and mode from WSJT-X status messages and tracks heartbeat freshness between decodes.

On macOS, play the [CAMRAS 432.065 MHz USB WebSDR](http://websdr.camras.nl:8901/?tune=432065.00usb) into a CoreAudio loopback such as BlackHole and select that loopback as the WSJT-X input. Configure the same UDP address and port. The lunar panes continue to report the Dwingeloo ephemeris whether a decoder is connected or not. CAMRAS sometimes plays recordings when live reception is unavailable. Check the station page for the current feed status. [CAMRAS receiver notes](https://www.camras.nl/en/visitor-info/listen-in/)

Run `ORBITSVILLE_JT9=1 nix run .#luna-bounce` to decode complete UTC-aligned minutes of receiver audio with the WSJT-X `jt9` executable. Linux includes it. On macOS, supply `jt9` on your PATH. The receiver discards partial minutes after a disconnect. Minute alignment uses the local clock and audio arrival time. Receiver buffering can affect decoder timing. Received grid locators are reported as bearings and distances from Dwingeloo to the grid center.

The link budget uses the monostatic radar equation, current topocentric range and a lunar radar cross-section of 7% of the projected disk. At 384,000 km and 432.065 MHz this gives about 261 dB of loss before antenna gains. The libration estimate uses geocentric libration rates.

## NASA Deep Space Network

The [NASA/JPL DSN Now feed](https://eyes.nasa.gov/apps/dsn-now/) works in the host terminal on Linux and macOS without an audio server. The link matrix refreshes from the XML feed every five seconds and displays the frequency, band, power, and SNR when supplied. DSN Now often omits exact frequencies and SNR, which the matrix leaves blank or shows as `--`. The light-time pane uses reported spacecraft RTLT. The Earth vector uses sidereal rotation and the dish azimuth and elevation from DSN Now.

## GRAVES scatter

The receiver uses the CAMRAS GRAVES band at **143.0485 MHz USB**, placing the radar's **143.050 MHz** carrier at **1,500 Hz** in the audio passband. The NumPy FFT processes the WebSDR audio directly. Echo candidates use duration and frequency drift to estimate whether a signal looks like a meteor transient or a satellite reflection. The estimate can also be affected by other RF sources. [CAMRAS tuning instructions](https://www.camras.nl/en/use/astronomy/meteors/visualize-radio-meteors/)

## SatNOGS

Set `SATNOGS_DB_API_TOKEN` to a SatNOGS DB API token. The live pass pane uses CelesTrak independently of the telemetry token. Set `ORB_NORAD` to select the spacecraft. With no selection, the scanner monitors CAS-6, FUNcube-1 and JY1Sat. It selects the highest visible object or the next predicted pass. The raw and decoded panes show recent frames where available. Ground station, observation, and transmitter IDs are shown when included by the API. [SatNOGS DB API schema](https://db.satnogs.org/api/schema/docs/)

Set `ORBITSVILLE_QTH_LAT`, `ORBITSVILLE_QTH_LON` and `ORBITSVILLE_QTH_ELEV` for SatNOGS, CONJUNCTION and the BPv7 gate. `ORBITSVILLE_QTH="lat,lon,elev"` takes precedence when set. The receiver-based programs use Dwingeloo. The legacy observer variables are `ORB_LAT` and `ORB_LON` in decimal degrees, and `ORB_ELEV_M` in metres. They default to Dwingeloo (52.812° N, 6.396° E, 25 m). EME is fixed to the receiver site.

```bash
ORB_NORAD=44881 ORB_LAT=52.812 ORB_LON=6.396 ORB_ELEV_M=25 nix run .#satnogs
```

## Doppler, VLF and orbital displays

DOPPLER-LOCK uses FO-29's 435.795 MHz CW beacon. During a Dwingeloo pass it updates the CAMRAS USB dial once per second to keep the predicted carrier at 1 kHz. The meter measures received audio in dBFS. Beacon operation depends on the satellite schedule. [AMSAT FO-29](https://www.amsat.org/two-way-satellites/fo-29-jas-2/)

Set `ORBITSVILLE_VLF_SDRS` to a comma-separated list of KiwiSDR endpoints that can receive DHO38. With the list empty, ION-FLARE uses the CAMRAS VLF receiver. It tunes to 22.4 kHz USB and measures power around the resulting 1 kHz audio tone. The plot overlays the receiver level and GOES class over the last 90 minutes. A coincident excursion during an M/X-class flare is labeled as a candidate. The global weather poll runs every five minutes and displays `--` for unavailable measurements. `ORB_NTP_SERVER` overrides the default NTP server.

CONJUNCTION draws predicted orbital paths from fresh CelesTrak elements. It samples up to three objects each from the COSMOS 2251 and Fengyun-1C debris catalogs. The globe shows the ISS and Tiangong visibility cones and their ground footprints. The display reports visibility and pass times. [CelesTrak GP catalog](https://celestrak.org/NORAD/elements/)

## Bundle Protocol v7

Queue a file with a source and destination endpoint ID, then start the deck with your own reachable [dtn7-rs](https://github.com/dtn7/dtn7-rs/blob/master/doc/http-client-api.md) peer. The queue supports single-payload [RFC 9171](https://www.rfc-editor.org/rfc/rfc9171.html) bundles up to 1 MiB, with `dtn://` or `ipn:` endpoint IDs and a default lifetime of 24 hours.

```bash
nix run .#dtn -- enqueue dtn://station/source dtn://peer/inbox message.txt
ORB_DTN_PEER=http://127.0.0.1:3000 nix run .#dtn
```

The node attempts one HTTP handoff at a time to the peer's `/push` endpoint when CelesTrak elements put the ISS above the configured horizon. It holds bundles across restarts and retries while the pass is open. An accepted handoff removes that bundle from the local queue. A lost HTTP response can cause a retry of the same bundle ID. The ISS supplies the timing gate. Actual orbital delivery requires a separately provisioned communications link and peer.

## Platforms and runtime files

- **NixOS bare metal / generic Linux with Nix.** Every program includes cool-retro-term for use in graphical sessions. EME also includes WSJT-X and uses an existing PulseAudio-compatible server, including PipeWire-Pulse, or attempts to start PulseAudio.
- **NixOS-WSL2.** WSLg can provide graphics and a PulseAudio-compatible server for EME. For a terminal-only deck, run with `--no-crt`.
- **Apple Silicon macOS with Nix or nix-darwin.** Programs attach directly to tmux in the host terminal. EME uses an external WSJT-X instance and CoreAudio routing. GRAVES, DSN, SatNOGS, and DTN require no audio server.
- **Cache.** CelesTrak GP catalogs are reused for two hours between fetches. Catalogs, DSN and space weather snapshots, lunar ephemerides, and private deck run directories live under `${XDG_CACHE_HOME:-$HOME/.cache}/orbitsville/`.
- **State.** Decode and receiver logs and `bundles.sqlite3` are under `${XDG_STATE_HOME:-$HOME/.local/state}/orbitsville/`.

## Development

From the checkout, run the WebSDR regression test and evaluate the flake outputs.

```bash
nix develop --command python -B -m unittest discover
nix flake check --all-systems
```
