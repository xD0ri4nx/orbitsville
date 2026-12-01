# Orbitsville — short presentation

Orbitsville is a Nix-powered terminal dashboard for exploring live radio and space data. It brings eight tools into one deck: lunar radio reception, NASA’s Deep Space Network, meteor scatter, satellite telemetry, Doppler tracking, VLF and solar activity, orbital visualization, and delay-tolerant networking.

The dashboards draw on radio feeds, telemetry, and orbital predictions to show signals, plot orbital paths, and forecast satellite passes. The delay-tolerant networking tool holds messages in a persistent queue and uses predicted ISS passes to time handoffs over HTTP to a configured peer.

Choose a program from the deck menu or launch any dashboard on its own. Orbitsville runs on Linux and Apple Silicon Macs with Nix.
