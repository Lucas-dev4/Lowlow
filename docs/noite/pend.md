# Noite 2026-11-28 — pendências pequenas (pend)

Plano (um commit por item):
1. greeter: `[user] default` do greeter.toml sai com o usuário atual (`install.py --greeter` imprime o arquivo pronto; a dica final traz o `sudo install`); `restore_greeter.sh` usa `$SUDO_USER` e o HOME dele.
2. Waybar: `session.py` abre a Waybar com cópias renderidas (caminhos do HOME e da pasta do repo) em `$XDG_RUNTIME_DIR`, usando o `render()` do `install.py`.
3. fish: `config.fish` garante `~/.local/bin` no PATH (`fish_add_path`), sem depender do cachyos-config.
4. jogos: `extras/games-list.json` vira exemplo vazio; padrão de `games.compat_list` = `~/.config/lw/games-list.json`, caindo no exemplo se não existir. Testes com lista própria.
5. nvim: `:RiceUpdate` → `:LwUpdate`; `:RiceUpdate` continua e avisa.
6. mensagens visíveis "rice:" → "lw:".
7. `lw modules list`: coluna alinhada pela maior entrada.

Suíte inicial: 460 testes OK (1 pulado).
