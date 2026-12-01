# Sourced by the Nix runners after exporting their store paths.
set -euo pipefail

has_display() {
    [[ -n ${DISPLAY:-} || -n ${WAYLAND_DISPLAY:-} ]]
}

can_launch_crt() {
    [[ $ORB_PLATFORM == Linux && ${ORBITSVILLE_NO_CRT:-0} != 1 && -z ${SSH_CONNECTION:-} ]] && has_display && command -v cool-retro-term >/dev/null
}

cleanup() {
    trap - EXIT INT TERM
    local pid
    for pid in "${children[@]}"; do
        kill "$pid" 2>/dev/null || true
    done
    "${tmux_deck[@]}" kill-server 2>/dev/null || true
    for pid in "${children[@]}"; do
        wait "$pid" 2>/dev/null || true
    done
    if [[ -n $module_id ]]; then
        pactl unload-module "$module_id" 2>/dev/null || true
    fi
    if [[ -n $audio_fifo ]]; then
        rm -f -- "$audio_fifo"
    fi
    # The private directory only contains this deck's socket and snapshots.
    rm -rf -- "$deck_socket_dir"
    if [[ -n ${ORB_RUNTIME:-} ]]; then
        rm -rf -- "$ORB_RUNTIME"
    fi
}

setup_eme() {
    local state="${XDG_STATE_HOME:-$HOME/.local/state}/orbitsville"
    mkdir -p -- "$state"
    if [[ ${ORBITSVILLE_JT9:-} == 1 || $ORB_PLATFORM == Darwin ]]; then
        "$ORB_PYTHON" "$ORB_NODE_DIR/websdr_pull.py" >/dev/null 2>>"$state/eme_receiver.log" &
        children+=("$!")
        return
    fi
    if ! pactl info >/dev/null 2>&1; then
        pulseaudio --start 2>/dev/null || true
    fi
    if ! pactl info >/dev/null 2>&1 || ! module_id=$(pactl load-module module-null-sink sink_name=lunar_sink sink_properties=device.description=LunarEME); then
        echo "EME audio server unavailable. Continuing with the FFT receiver." >&2
        "$ORB_PYTHON" "$ORB_NODE_DIR/websdr_pull.py" >/dev/null 2>>"$state/eme_receiver.log" &
        children+=("$!")
        return
    fi
    pactl set-sink-volume lunar_sink 30% || true
    audio_fifo="$ORB_RUNTIME/lunar.pcm"
    mkfifo -- "$audio_fifo"
    "$ORB_PYTHON" "$ORB_NODE_DIR/websdr_pull.py" >"$audio_fifo" 2>>"$state/eme_receiver.log" &
    children+=("$!")
    pacat --playback --device=lunar_sink --format=s16le --rate=8000 --channels=1 <"$audio_fifo" &
    children+=("$!")
    if has_display; then
        wsjtx >>"$state/wsjtx.log" 2>&1 &
        children+=("$!")
    else
        echo "EME decoder: configure an external WSJT-X instance for UDP 127.0.0.1:2237." >&2
    fi
}

launch_deck() {
    local session=$1
    shift
    local terminal=menu choice
    case "${1:-}" in
        --no-crt) terminal=current; shift ;;
        --crt) terminal=crt; shift ;;
    esac

    if [[ $session == bpv7-relay && ${1:-} == enqueue ]]; then
        exec "$ORB_PYTHON" "$ORB_NODE_DIR/bundle_queue.py" "$@"
    fi
    if [[ ${1:-} == --help ]]; then
        echo "Usage: nix run .#$session [-- --crt | --no-crt]"
        if [[ $session == bpv7-relay ]]; then
            echo "       nix run .#dtn -- enqueue SOURCE DESTINATION FILE [--lifetime SECONDS]"
        fi
        return
    fi
    if [[ $# -ne 0 ]]; then
        echo "Unknown argument: $1" >&2
        return 2
    fi
    if [[ ! -t 0 || ! -t 1 ]]; then
        echo "The $session deck requires an interactive terminal." >&2
        return 2
    fi

    if [[ $terminal == menu ]] && can_launch_crt; then
        printf '%s\n' \
            'TERMINAL SELECTOR' \
            '  1  Current terminal' \
            '  2  cool-retro-term' \
            '  q  Quit'
        while read -r -p '> ' choice; do
            case "$choice" in
                1) terminal=current; break ;;
                2) terminal=crt; break ;;
                q|Q) return 0 ;;
            esac
        done
        if [[ $terminal == menu ]]; then
            return 0
        fi
    fi

    # Unix socket paths are short on both Linux and macOS.
    deck_socket_dir=$(mktemp -d /tmp/orbitsville.XXXXXXXX)
    tmux_deck=("$ORB_TMUX" -f /dev/null -S "$deck_socket_dir/tmux")
    children=()
    module_id=
    audio_fifo=
    unset ORB_RUNTIME
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    local cache="${XDG_CACHE_HOME:-$HOME/.cache}/orbitsville"
    mkdir -p -- "$cache"
    ORB_RUNTIME=$(mktemp -d "$cache/deck.XXXXXXXX")
    export ORB_RUNTIME
    export ORB_BUS="$deck_socket_dir"
    unset TMUX
    local left_pane pane accent
    left_pane=$("${tmux_deck[@]}" new-session -d -P -F '#{pane_id}' -s "$session" -x 120 -y 40 "${panes[0]}")
    "${tmux_deck[@]}" set-option -gw remain-on-exit failed
    for pane in "${panes[@]:1}"; do
        "${tmux_deck[@]}" split-window -t "$left_pane" "$pane"
        "${tmux_deck[@]}" select-layout -t "$session" tiled >/dev/null
    done
    "${tmux_deck[@]}" select-pane -t "$left_pane"
    accent=$("$ORB_PYTHON" -m shared.theme)
    "${tmux_deck[@]}" set-option status-style "fg=$accent,bg=black"
    "${tmux_deck[@]}" set-option status-position top
    "${tmux_deck[@]}" set-option status-right-length 80
    "${tmux_deck[@]}" set-option status-right 'GOES --  Kp --  NTP --'
    "$ORB_PYTHON" -m shared.space_wx "$deck_socket_dir/tmux" "$accent" &
    children+=("$!")

    if [[ $session == luna-bounce ]]; then
        setup_eme
    fi

    # Keep the supervisor available for signal traps while tmux owns the tty.
    exec 3<&0
    if [[ $terminal == crt ]]; then
        if can_launch_crt; then
            cool-retro-term -e "${tmux_deck[@]}" attach-session -t "$session" <&3 &
            children+=("$!")
            if wait "${children[-1]}"; then
                return
            fi
        fi
        echo "Opening in the current terminal because cool-retro-term could not start." >&2
    fi
    (exec "${tmux_deck[@]}" attach-session -t "$session") <&3 &
    children+=("$!")
    wait "${children[-1]}"
}
