{
  description = "Orbitsville orbital telemetry cyberdeck";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, flake-utils }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        pkgs = import nixpkgs { inherit system; };
        inherit (pkgs) lib;
        linux = pkgs.stdenv.hostPlatform.isLinux;
        gui = lib.optionals linux [ pkgs.cool-retro-term ];
        audio = lib.optionals linux [ pkgs.pulseaudio pkgs.pavucontrol pkgs.wsjtx ];
        pythonEnv = pkgs.python3.withPackages (ps: with ps; [ requests websockets ephem numpy cbor2 ]);
        source = ./.;
        python = "${pythonEnv}/bin/python3";
        programDirs = lib.filterAttrs (_: type: type == "directory") (builtins.readDir ./programs);
        mkDeck = dir: _:
          let
            m = builtins.fromJSON (builtins.readFile (./programs + "/${dir}/manifest.json"));
            programDir = "${source}/programs/${dir}";
            command = pane: lib.escapeShellArg ("exec " + lib.escapeShellArgs
              ([ python ("${programDir}/" + builtins.head pane) ] ++ builtins.tail pane));
            runtime = [ pkgs.coreutils ] ++ gui ++ lib.optionals (m.slug == "luna-bounce") audio;
          in lib.nameValuePair m.slug (pkgs.writeShellScriptBin "orbitsville-${m.slug}" ''
            export PYTHONPATH="${source}" PYTHONDONTWRITEBYTECODE=1
            export ORB_TMUX="${pkgs.tmux}/bin/tmux" ORB_PYTHON="${python}"
            export ORB_NODE_DIR="${programDir}" ORB_PLATFORM="${if linux then "Linux" else "Darwin"}"
            export PATH="${lib.makeBinPath runtime}:$PATH"
            source "${source}/shared/launch_deck.sh"
            panes=(${lib.concatMapStringsSep " " command m.panes})
            launch_deck ${m.slug} "$@"
          '');
        decks = lib.mapAttrs' mkDeck programDirs;
        aliases = { eme = "luna-bounce"; dsn = "dsn-tap"; graves = "graves-ping";
          satnogs = "satnogs-dump"; dtn = "bpv7-relay"; };
        selector = pkgs.writeShellScriptBin "orbitsville" ''
          export PYTHONPATH="${source}" PYTHONDONTWRITEBYTECODE=1
          export PATH="${lib.makeBinPath (builtins.attrValues decks ++ lib.optionals linux [ pkgs.pulseaudio ])}:$PATH"
          exec ${python} -m shared.deck_shell "$@"
        '';
        apps = lib.mapAttrs (name: package: {
          type = "app";
          program = "${package}/bin/orbitsville-${name}";
          meta.description = "Orbitsville ${name} program";
        }) decks;
      in {
        packages = decks // lib.mapAttrs (alias: name:
          pkgs.writeShellScriptBin "orbitsville-${alias}" ''
            exec ${apps.${name}.program} "$@"
          '') aliases // { default = selector; };
        apps = apps // lib.mapAttrs (_: name: apps.${name}) aliases // {
          default = { type = "app"; program = "${selector}/bin/orbitsville";
            meta.description = "Orbitsville program loader"; };
        };
        devShells.default = pkgs.mkShell {
          packages = [ pythonEnv pkgs.tmux pkgs.curl pkgs.jq ] ++ audio ++ gui;
          PYTHONPATH = "${source}";
        };
      });
}
