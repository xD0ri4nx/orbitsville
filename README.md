# Orbitsville

Orbitsville is a Nix-powered terminal deck for live radio reception, orbital tracking, and delay-tolerant networking. Each node opens a three-pane tmux dashboard.

## Launch

Enable the Nix `nix-command` and `flakes` experimental features, then run `nix run` from the checkout to open the Cyberdeck Uplink Selector.

| Command | Node | Panes |
| --- | --- | --- |
| `nix run .#eme` | Dwingeloo Earth–Moon–Earth | WSJT-X decodes, lunar ephemeris, RTT display |
| `nix run .#dsn` | NASA Deep Space Network | Link matrix, round-trip light time, Earth rotation and dish pointing |
| `nix run .#graves` | GRAVES radar scatter | Audio waterfall, candidate echoes, receiver status |
| `nix run .#satnogs` | SatNOGS downlinks | Decoded telemetry, orbital pass, raw packet hex |
| `nix run .#dtn` | Bundle Protocol v7 | ISS pass gate, persistent queue, peer handoff |

After choosing a node or launching one directly, the Terminal Selector offers **1** for your current terminal, **2** for cool-retro-term, and **q** to quit. The deck opens directly in the current terminal when cool-retro-term is unavailable or you're connected over SSH. Append `-- --no-crt` to open in the current terminal or `-- --crt` to request cool-retro-term without the second menu.

From another directory, use `nix run /path/to/orbitsville#dsn` or `nix run github:xD0ri4nx/orbitsville#dsn`. tmux uses its own socket and ends the deck on detach. Use **Ctrl+b**, then an arrow key to switch panes, **Ctrl+b z** to zoom, or **Ctrl+b d** to detach. Press **q** to close the focused pane.

## Dwingeloo EME

The receiver tunes CAMRAS to **432.065 MHz USB**. The Linux runner connects to PipeWire-Pulse or PulseAudio and routes the demodulated audio to a temporary `lunar_sink`. With a graphical session it also starts WSJT-X. For WSJT-X, select `lunar_sink.monitor` as the mono input, configure UDP reporting to **127.0.0.1:2237**, and set **Q65-B, 60 s** for compatible signals. The monitor updates dial frequency and mode from WSJT-X status messages and tracks heartbeat freshness between decodes.

On macOS, play the [CAMRAS 432.065 MHz USB WebSDR](http://websdr.camras.nl:8901/?tune=432065.00usb) into a CoreAudio loopback such as BlackHole and select that loopback as the WSJT-X input. Configure the same UDP address and port. The lunar panes continue to report the Dwingeloo ephemeris whether a decoder is connected or not. CAMRAS sometimes plays recordings when live reception is unavailable. Check the station page for the current feed status. [CAMRAS receiver notes](https://www.camras.nl/en/visitor-info/listen-in/)

## NASA Deep Space Network

The [NASA/JPL DSN Now feed](https://eyes.nasa.gov/apps/dsn-now/) works in the host terminal on Linux and macOS without an audio server. The link matrix refreshes from the XML feed every five seconds and displays the frequency, band, power, and SNR when supplied. DSN Now often omits exact frequencies and SNR, which the matrix leaves blank or shows as `--`. The light-time pane uses reported spacecraft RTLT. The Earth vector uses sidereal rotation and the dish azimuth and elevation from DSN Now.

## GRAVES scatter

The receiver uses the CAMRAS GRAVES band at **143.0485 MHz USB**, placing the radar's **143.050 MHz** carrier at **1,500 Hz** in the audio passband. The NumPy FFT processes the WebSDR audio directly. Echo candidates use duration and frequency drift to estimate whether a signal looks like a meteor transient or a satellite reflection. The estimate can also be affected by other RF sources. [CAMRAS tuning instructions](https://www.camras.nl/en/use/astronomy/meteors/visualize-radio-meteors/)

## SatNOGS

Set `SATNOGS_DB_TOKEN` to a SatNOGS DB API token. The live pass pane uses CelesTrak independently of the telemetry token. Set `ORB_NORAD` to select the spacecraft. The default is **44881** (CAS-6). The raw and decoded panes show recent frames where available. Ground station, observation, and transmitter IDs are shown when included by the API. [SatNOGS DB API schema](https://db.satnogs.org/api/schema/docs/)

SatNOGS and DTN use `ORB_LAT` and `ORB_LON` in decimal degrees, and `ORB_ELEV_M` in metres. They default to Dwingeloo (52.812° N, 6.396° E, 25 m). EME is fixed to the receiver site.

```bash
ORB_NORAD=44881 ORB_LAT=52.812 ORB_LON=6.396 ORB_ELEV_M=25 nix run .#satnogs
```

## Bundle Protocol v7

Queue a file with a source and destination endpoint ID, then start the deck with your own reachable [dtn7-rs](https://github.com/dtn7/dtn7-rs/blob/master/doc/http-client-api.md) peer. The queue supports single-payload [RFC 9171](https://www.rfc-editor.org/rfc/rfc9171.html) bundles up to 1 MiB, with `dtn://` or `ipn:` endpoint IDs and a default lifetime of 24 hours.

```bash
nix run .#dtn -- enqueue dtn://station/source dtn://peer/inbox message.txt
ORB_DTN_PEER=http://127.0.0.1:3000 nix run .#dtn
```

The node attempts one HTTP handoff at a time to the peer's `/push` endpoint when CelesTrak elements put the ISS above the configured horizon. It holds bundles across restarts and retries while the pass is open. An accepted handoff removes that bundle from the local queue. A lost HTTP response can cause a retry of the same bundle ID. The ISS supplies the timing gate. Actual orbital delivery requires a separately provisioned communications link and peer.

## Platforms and files

- **NixOS bare metal / generic Linux with Nix.** Every node includes cool-retro-term for use in graphical sessions. EME also includes WSJT-X and uses an existing PulseAudio-compatible server, including PipeWire-Pulse, or attempts to start PulseAudio.
- **NixOS-WSL2.** WSLg can provide graphics and a PulseAudio-compatible server for EME. For a terminal-only deck, run with `--no-crt`.
- **Apple Silicon macOS with Nix or nix-darwin.** The Terminal Selector is available from a graphical login session. EME uses an external WSJT-X instance and CoreAudio routing. GRAVES, DSN, SatNOGS, and DTN require no audio server.
- **State.** Decode and receiver logs, cached CelesTrak TLEs, and `bundles.sqlite3` are under `${XDG_STATE_HOME:-$HOME/.local/state}/orbitsville/`.
- **Cache.** The lunar tracker writes `luna_ephem.json` under `${XDG_CACHE_HOME:-$HOME/.cache}/orbitsville/`. The other dashboards use private run directories under the same cache.
- **Development.** Run `nix develop` for the Python dependencies and tmux. Run `nix flake check --all-systems` to evaluate the supported flake outputs.
