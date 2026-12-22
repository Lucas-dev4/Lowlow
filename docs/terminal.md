# Terminal, Waybar e aparência

O que acompanha o LW fora da janela: a barra, as cores que seguem o wallpaper e as ferramentas do terminal.

## Waybar

O módulo `custom/lw` (`extras/lwbar.py`) mostra, à esquerda do CPU, o jogo em sessão (`● 0:12 título`) ou o que o cliamp toca (`▶`/`❚❚ faixa — artista`), e some quando nada roda. Clique abre o LW em JOGOS ou MÚSICA; clique direito pausa ou continua o cliamp.

A barra é transparente, com módulos ASCII (`[ 1 ]`, `CPU 12% |`) e texto que se adapta à região do wallpaper atrás dela; a Waybar roda supervisionada por `scripts/session.py`, que esconde só a barra do Noctalia e a devolve se a Waybar cair.

## Aparência que segue o wallpaper

Trocar o wallpaper (no LW, no Waypaper ou na TUI) gera uma paleta escura e pouco saturada com o Matugen (os destaques usam uma versão viva da cor do wallpaper, a mesma no LW, no Kitty, na Waybar e nos painéis do Noctalia) e publica tudo de uma vez, com trava e cache: Noctalia (`~/.config/noctalia/palettes/RiceMinimal.json`), Kitty, Fish, Neovim (pywal), Waybar, yazi, cliamp, fzf, bat, a tela de bloqueio e a de login. A geração anterior fica guardada e volta com `lw palette restore`. Dois perfis: **Minimal** (sem animações nem efeitos do Hyprland) e **Refined** (animações Lua, Waybar com brilho); `lw profile set minimal|refined`. Detalhes: [extras/theme/README.md](../extras/theme/README.md), [extras/wallpapers/README.md](../extras/wallpapers/README.md).

## Terminal

### Neovim

`config/nvim/init.lua` é um arquivo único para o Neovim 0.12, com os plugins pelo `vim.pack` (só pywal.nvim e which-key; versões em `config/nvim/nvim-pack-lock.json`). Segue as cores do wallpaper na hora, salva sozinho e tem atalhos de VSCode. Para C, C++ e Assembly: `Ctrl+R` compila e roda com caixas de entrada e saída esperada (casos com tempo, memória e `:Limite`), erros em português (`Alt+E`), clangd (completar, erros enquanto digita, `F12`, `F2`), depurador com gdb (`F9`, `F5`, `F10`, `F11`), `Ctrl+P` e `Ctrl+Shift+F` para procurar, atalhos de código (`fori` + `Tab`), `:Org`, `:Alterna`, `:Prototipos`, `:Asm`, `:Memoria`, blocos que dobram e o modo PLACA (ESP32). Tudo explicado, com os atalhos, em [config/nvim/README.md](../config/nvim/README.md).
### Fish, bat, fzf e fastfetch

No Fish, `vim` abre o Neovim do projeto. `bat` (e o `man`, que usa o bat) segue as cores ANSI do Kitty com `BAT_THEME=ansi`. O `fzf` recebe a paleta do wallpaper, fundo transparente e marcas em ASCII (`>`, `*`, `-`). O `fastfetch` usa `config/fastfetch/config.jsonc` (logo ASCII, chaves no formato `[ OS     ]`) e a função `fastfetch` do Fish passa o tom do wallpaper. Tudo é atualizado a cada troca de paleta pelo `colors.fish`.
