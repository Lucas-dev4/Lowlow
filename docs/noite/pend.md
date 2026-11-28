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

## Resumo (fim da noite)
1. Feito, um commit por item: greeter com o usuário atual (`install.py --greeter`, `$SUDO_USER` no restore), Waybar renderizada em `$XDG_RUNTIME_DIR/lw-waybar/`, `fish_add_path -P ~/.local/bin`, lista de jogos fora do repo, `:LwUpdate` (+ `:RiceUpdate` avisando), `rice:` → `lw:`, `lw modules list` alinhado.
2. **Pendente seu:** `git show fb56a49:extras/games-list.json > ~/.config/lw/games-list.json` (sem isso JOGOS fica com a lista vazia).
3. Greeter: `python3 scripts/install.py --greeter | sudo install -m 644 /dev/stdin /var/lib/noctalia-greeter/greeter.toml` (só se quiser reinstalar; o atual já é `lucas`).
4. Roteiro manual: `lw modules list` (colunas alinhadas); `nvim` → `:LwUpdate` e `:RiceUpdate` (aviso); `Super+Ctrl+Alt+B` e conferir módulo LW e cores da Waybar; `lw status` sem `--json` com erro mostra `lw:`.
5. Decisões e achados em `docs/pendencias.md` (noite de 2026-11-28, pendências pequenas).
