# lw-notify.fish — avisa quando um comando demorado termina e o terminal não está em foco.
# Passou de lw_notify_min segundos (padrão 10): "✓ comando · 2 min 14 s" (normal) ou
# "✗ comando · 48 s (código 2)" (crítico). Só título, sem corpo e sem ícone: no servidor do LW
# (gui/notifications.qml) vira o aviso de uma linha; no do Noctalia, um toast comum.
# Foco no kitty: pergunta ao próprio kitty pelo controle remoto (KITTY_LISTEN_ON) se esta janela/aba
# está focada, o que funciona com várias janelas no mesmo processo. Fora do kitty: compara a janela
# ativa do Hyprland com os processos pais deste fish.
# Para desligar: set -U lw_notify_off 1. Para mudar o limite: set -U lw_notify_min 20.

status is-interactive; or return

set -q lw_notify_exclude; or set -g lw_notify_exclude nvim vim vi nano less more man btop htop nvtop top \
    ssh mosh tmux zellij yazi y lw rice watch tail journalctl mpv cliamp claude fish bash zsh python python3 git

function __lw_notify_duration --argument-names ms
    set -l s (math --scale=0 "$ms / 1000")
    if test $s -lt 60
        echo "$s s"
    else if test $s -lt 3600
        echo (math --scale=0 "$s / 60")" min "(math "$s % 60")" s"
    else
        echo (math --scale=0 "$s / 3600")" h "(math --scale=0 "$s % 3600 / 60")" min"
    end
end

function __lw_notify_focused
    if set -q KITTY_LISTEN_ON; and set -q KITTY_WINDOW_ID; and command -q kitty
        set -l out (kitty @ --to $KITTY_LISTEN_ON ls --match id:$KITTY_WINDOW_ID 2>/dev/null)
        if test $status -eq 0; and test -n "$out"
            # Janela do SO, aba e janela do kitty: em foco só se as três estiverem.
            string match -q -- '*"is_focused": false*' "$out"; and return 1
            return 0
        end
    end
    command -q hyprctl; or return 0
    set -l active (hyprctl activewindow -j 2>/dev/null | string match -r -g '"pid":\s*(\d+)')
    test -n "$active"; or return 0
    set -l pid $fish_pid
    while test -n "$pid"; and test "$pid" -gt 1
        test "$pid" = "$active"; and return 0
        set pid (string trim -- (ps -o ppid= -p $pid 2>/dev/null))
    end
    return 1
end

function __lw_notify --on-event fish_postexec
    set -l code $status
    set -q lw_notify_off; and return
    set -l limit 10
    set -q lw_notify_min; and set limit $lw_notify_min
    test -n "$CMD_DURATION"; and test $CMD_DURATION -ge (math "$limit * 1000"); or return
    set -l line (string trim -- $argv[1])
    test -n "$line"; or return
    set -l prog (string split -f1 ' ' -- $line)
    contains -- $prog sudo doas env time; and set prog (string split -f2 ' ' -- $line)
    contains -- (path basename -- $prog) $lw_notify_exclude; and return
    command -q notify-send; or return
    __lw_notify_focused; and return

    set -l text (string shorten -m 40 -- $line)" · "(__lw_notify_duration $CMD_DURATION)
    if test $code -eq 0
        notify-send -a terminal -u normal "✓ $text" &
    else
        notify-send -a terminal -u critical "✗ $text (código $code)" &
    end
    disown 2>/dev/null
end
