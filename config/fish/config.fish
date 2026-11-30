# config.fish — Fish do rice. Mantém a configuração do CachyOS e troca só a saudação e o prompt.
# Instalado em ~/.config/fish/config.fish. As cores vêm de rice_theme_refresh (rice-adaptive.fish).
test -f /usr/share/cachyos-fish-config/cachyos-config.fish; and source /usr/share/cachyos-fish-config/cachyos-config.fish
# O plugin "done" do CachyOS também avisa comando terminado ("Done in …", pelo kitten notify);
# quem avisa aqui é o conf.d/lw-notify.fish, então o done sai para não vir toast duplicado.
functions -q __done_ended; and functions -e __done_started __done_ended
# lw e cliamp ficam em ~/.local/bin; o CachyOS já põe a pasta no PATH, mas fora dele ninguém põe.
fish_add_path -P ~/.local/bin

# overwrite greeting
# potentially disabling fastfetch
#function fish_greeting
#    # smth smth
#end

# Rice minimal: preserve CachyOS setup; replace only greeting and prompt.
# Sem mensagem de boas-vindas.
function fish_greeting
end
# Prompt: pasta atual na cor do wallpaper, código de erro entre colchetes se o último comando falhou, e " > ".
function fish_prompt
    set -l last_status $status
    rice_theme_refresh
    set_color $rice_prompt_color
    printf '%s' (prompt_pwd)
    if test $last_status -ne 0
        set_color $rice_error_color
        printf ' [%s]' $last_status
        set_color $rice_prompt_color
    end
    printf ' > '
    set_color normal
end
# Nada no lado direito.
function fish_right_prompt
end
# Prompt, saudação e fastfetch escolhidos no LW (TERMINAL); sem o arquivo, vale o de cima.
test -f ~/.config/lw/terminal/terminal.fish; and source ~/.config/lw/terminal/terminal.fish
