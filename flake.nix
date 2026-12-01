{
  description = "Orbitsville multi-node space telemetry cyberdeck";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, flake-utils }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        pkgs = import nixpkgs { inherit system; };
        isLinux = pkgs.stdenv.hostPlatform.isLinux;
        isDarwin = pkgs.stdenv.hostPlatform.isDarwin;
        linuxAudioPkgs = pkgs.lib.optionals isLinux [ pkgs.pulseaudio pkgs.pavucontrol pkgs.wsjtx ];
        guiTermPkgs = pkgs.lib.optionals (isLinux || isDarwin) [ pkgs.cool-retro-term ];
        pythonEnv = pkgs.python3.withPackages (ps: with ps; [
          requests websockets ephem numpy cbor2
        ]);
        source = ./.;
        python = "${pythonEnv}/bin/python3";
        tmux = "${pkgs.tmux}/bin/tmux";
        mkDeck = name: directory: paneCommands: runtime:
          let
            nodeDir = "${source}/nodes/${directory}";
            command = scripts: pkgs.lib.escapeShellArg "exec ${python} ${nodeDir}/${scripts}";
          in pkgs.writeShellScriptBin "orbitsville-${name}" ''
            export PYTHONPATH="${source}"
            export PYTHONDONTWRITEBYTECODE=1
            export ORB_TMUX="${tmux}"
            export ORB_PYTHON="${python}"
            export ORB_NODE_DIR="${nodeDir}"
            export ORB_PLATFORM="${if isDarwin then "Darwin" else "Linux"}"
            export PATH="${pkgs.lib.makeBinPath ([ pkgs.coreutils ] ++ guiTermPkgs ++ runtime)}:$PATH"
            source "${source}/shared/launch_deck.sh"

            launch_deck ${name} ${pkgs.lib.concatMapStringsSep " " command paneCommands} "$@"
          '';
        decks = {
          eme = mkDeck "eme" "01_dwingeloo_eme"
            [ "orbitsville_terminal.py" "track_moon.py" "lunar_radar.py" ]
            linuxAudioPkgs;
          dsn = mkDeck "dsn" "02_dsn_uplink"
            [ "dsn_terminal.py" "dsn_lighttime.py" "dsn_earth_vector.py" ] [];
          graves = mkDeck "graves" "03_graves_scatter"
            [ "graves_fft.py" "graves_status.py echoes" "graves_status.py receiver" ] [];
          satnogs = mkDeck "satnogs" "04_satnogs_burst"
            [ "satnogs_poller.py" "pass_tracker.py" "hex_dump.py" ] [];
          dtn = mkDeck "dtn" "05_bpv7_custody"
            [ "bundle_queue.py orbit" "bundle_queue.py queue" "bundle_queue.py peer" ] [];
        };
        selector = pkgs.writeShellScriptBin "orbitsville" ''
          set -e
          if [[ ''${1:-} == --help ]]; then
            echo 'Usage: nix run [-- --crt | --no-crt]'
            echo 'Apps: eme dsn graves satnogs dtn'
            exit
          fi
          if [[ ! -t 0 || ! -t 1 ]]; then
            echo "The Cyberdeck Uplink Selector requires an interactive terminal." >&2
            exit 2
          fi

          printf '%s\n' \
            'CYBERDECK UPLINK SELECTOR' \
            '  1  Dwingeloo Earth–Moon–Earth' \
            '  2  NASA Deep Space Network' \
            '  3  GRAVES radar scatter' \
            '  4  SatNOGS telemetry' \
            '  5  BPv7 ISS pass gate' \
            '  q  Quit'
          while read -r -p '> ' choice; do
            case "$choice" in
              1) exec ${decks.eme}/bin/orbitsville-eme "$@" ;;
              2) exec ${decks.dsn}/bin/orbitsville-dsn "$@" ;;
              3) exec ${decks.graves}/bin/orbitsville-graves "$@" ;;
              4) exec ${decks.satnogs}/bin/orbitsville-satnogs "$@" ;;
              5) exec ${decks.dtn}/bin/orbitsville-dtn "$@" ;;
              q|Q) exit ;;
            esac
          done
        '';
      in {
        packages = decks // { default = selector; };
        apps = (builtins.mapAttrs (name: package: {
          type = "app";
          program = "${package}/bin/orbitsville-${name}";
          meta.description = "Orbitsville ${name} telemetry node";
        }) decks) // {
          default = {
            type = "app";
            program = "${selector}/bin/orbitsville";
            meta.description = "Orbitsville Cyberdeck Uplink Selector";
          };
        };
        devShells.default = pkgs.mkShell {
          packages = [ pythonEnv pkgs.tmux pkgs.curl pkgs.jq ] ++ linuxAudioPkgs ++ guiTermPkgs;
          PYTHONPATH = "${source}";
        };
      });
}
