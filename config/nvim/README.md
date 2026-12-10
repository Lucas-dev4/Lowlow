# NEOVIM

O editor padrão do LW: Neovim com atalhos de VSCode, cores do wallpaper e um botão de compilar e rodar. Feito para C/C++ e Assembly, mas serve para qualquer linguagem.

Abre com `nvim arquivo`, pelo "Abrir no Neovim" do Nemo ou pelo `Ctrl+T` → `nvim` no terminal. No `lw setup`, a tecla `e` escolhe entre Neovim e VSCode.

## O que faz

Um `init.lua` só, sem distro, para o Neovim 0.12 ou mais novo. Os plugins vêm pelo `vim.pack`, o gerenciador que já vem no Neovim, e são só dois: `pywal.nvim` (as cores do wallpaper, que o LW escreve em `~/.cache/wal/colors-wal.vim`) e `which-key.nvim` (o mapa de atalhos). Na primeira abertura ele baixa os dois e já carrega, sem precisar fechar e reabrir. Abrir um arquivo já entra no modo de inserção, e o arquivo salva sozinho (ao sair do modo de inserção, ao trocar de janela e 300 ms depois de parar de digitar). A barra de baixo não usa plugin: mostra o modo, a branch, o arquivo, erros e avisos, se a indentação é TAB ou espaço, o tipo do arquivo e a posição. Trocar o wallpaper troca as cores na hora, também com o Neovim aberto.

## Telas

### CÓDIGO

O arquivo aberto, à esquerda. TAB real de 4 colunas, a convenção de C e Assembly. `.asm`/`.nasm` abrem como NASM (x86-64) e `.s`/`.S` como GAS (ARM).

**Exemplo:** quero arrumar a indentação de um arquivo colado da internet: `Esc`, `Espaço`, `o` (ou `:Org`). Em C ele reindenta pela regra da linguagem; em Assembly só troca os espaços por TAB, sem empurrar os rótulos.

### ENTRADA e SAÍDA

Arquivos que o `Ctrl+R` sabe rodar (C, C++, NASM, ARM, Python, Lua, shell) abrem com uma coluna à direita: a entrada do programa em cima e a saída embaixo. Não é um terminal: o que o programa lê vem da caixa de entrada, que fica guardada por arquivo. Com vários casos separados por uma linha `---` e a saída esperada preenchida (`Alt+O`), o `Ctrl+R` confere caso por caso e mostra a diferença. Arquivos `a1.in`/`a1.out` ao lado de `a.cpp` também viram casos.

**Exemplo:** quero testar um exercício com dois exemplos: abro `a.cpp`, escrevo `3 4`, uma linha `---` e `10 20` na entrada; `Alt+O`, escrevo `7`, `---`, `30`; `Ctrl+R`. A saída mostra `caso 1: OK` e `caso 2: OK`.

### PLACA

Arquivos C, C++ e `.ino` numa pasta com `platformio.ini` (ESP32, Arduino) entram neste modo sozinhos: a barra de baixo mostra `PLACA` e a porta USB. O `Ctrl+R` compila, grava na placa e deixa o serial aberto na saída; `Ctrl+R` de novo grava outra vez, e `q` na saída fecha o serial. Sem placa ligada, ele só compila e avisa. No menu do `Espaço`, `b` só compila e `m` só abre o serial. O serial aqui é só leitura.

**Exemplo:** quero começar um projeto de ESP32: no terminal, dentro de uma pasta vazia, rodo o comando abaixo, abro `nvim src/main.cpp`, escrevo o código e aperto `Ctrl+R`.

```sh
pio project init -b esp32dev -O framework=arduino -O monitor_speed=115200
```

### MAPA DE ATALHOS

`F1` mostra todos os atalhos do modo atual, cada um com a descrição. No modo normal, `Espaço` abre um menu curto com o que é mais usado (salvar, rodar, organizar, cores, atualizar plugins).

**Exemplo:** esqueci como abrir a saída esperada: `F1`, e na lista está `Alt+O  Caixa de saída esperada do Ctrl+R`.

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `F1` | qualquer modo | mapa de atalhos |
| `Espaço` | modo normal | menu: `s` salvar, `q` sair, `o` organizar, `r` rodar, `b` compilar para a placa, `m` serial da placa, `i` entrada, `e` saída esperada, `1` `2` `3` código/entrada/saída, `t` terminal, `c` cores, `u` atualizar plugins, `?` todos os atalhos |
| `Ctrl+S` / `Ctrl+Q` | qualquer modo | salva / sai (pergunta se algo não foi salvo) |
| `Ctrl+Z` / `Ctrl+Y` | qualquer modo | desfaz / refaz |
| `Ctrl+C` / `Ctrl+X` / `Ctrl+V` | qualquer modo | copia / recorta (sem seleção, a linha inteira) / cola, pelo clipboard do sistema |
| `Ctrl+A` | qualquer modo | seleciona tudo |
| `Ctrl+/` | qualquer modo | comenta ou descomenta a linha ou a seleção |
| `Shift+setas` | qualquer modo | seleciona; seta sem Shift cancela |
| `Alt+↑` / `Alt+↓` | código | move a linha ou a seleção |
| `o` | modo normal | volta para a inserção (não abre linha nova) |
| `Ctrl+R` | qualquer modo | compila e roda o arquivo (no modo PLACA, grava e abre o serial) |
| `Alt+I` / `Alt+O` | qualquer modo | abre, troca ou fecha a caixa de entrada / de saída esperada |
| `Alt+←` / `Alt+→` | qualquer modo | vai para o código / para a entrada |
| `Alt+↑` / `Alt+↓` | coluna da direita | vai para a entrada / para a saída |
| `q` | saída | fecha a saída e para o programa |
| `Ctrl+T` | qualquer modo | abre um Kitty separado em `~/Vscode` |

## Comandos `lw`

O `lw` só guarda qual editor o `lw setup` instala, em `[system] editor`:

```sh
lw editor get --json
```

```json
{"ok": true, "action": "editor get", "data": {"editor": "neovim", "name": "Neovim",
 "choices": [{"id": "neovim", "name": "Neovim"}, {"id": "vscode", "name": "VSCode"}]}, "warnings": []}
```

```sh
lw editor set vscode --json
```

Dentro do Neovim:

- `:Org` reindenta o arquivo inteiro com TAB.
- `:RiceTheme` recarrega as cores do wallpaper.
- `:LwUpdate` procura atualizações dos plugins e mostra o que muda; `:w` confirma, `:q` desiste. O nome antigo, `:RiceUpdate`, ainda funciona e avisa do novo.

## Dependências

Obrigatórias (o `git` é o que o `vim.pack` usa para baixar os plugins):

```sh
sudo pacman -S --needed neovim git
```

Opcionais: o que some sem cada uma.

```sh
sudo pacman -S --needed base-devel wl-clipboard nasm aarch64-linux-gnu-gcc qemu-user python lua
```

`base-devel` (o `gcc`/`g++` do `Ctrl+R` em C e C++), `wl-clipboard` (`Ctrl+C`/`Ctrl+V` com os outros programas), `nasm` (Assembly x86-64), `aarch64-linux-gnu-gcc` e `qemu-user` (Assembly ARM), `python` e `lua` (rodar esses arquivos). O modo PLACA pede `platformio-core` e o usuário no grupo `uucp`. O `Ctrl+T` usa o `kitty`, que já é do SISTEMA.

## Problemas comuns

**Na primeira abertura apareceu "Não consegui instalar os plugins".** Faltou internet ou o `git`. O Neovim abre assim mesmo, com o tema embutido e sem o mapa de atalhos (o `F1` mostra a lista simples). Na próxima abertura com internet ele baixa e carrega.

**Apareceu "Este init.lua pede o Neovim 0.12 ou mais novo".** O `vim.pack` só existe a partir do 0.12. Veja a versão e atualize:

```sh
nvim --version
```

```sh
sudo pacman -S neovim
```

**As cores não seguem o wallpaper.** Falta o arquivo que o LW escreve, ou o plugin. Rode o `lw sync` e, no Neovim aberto, `:RiceTheme`:

```sh
lw sync
```

**Quero voltar um plugin para a versão do repositório.** As versões ficam em `~/.config/nvim/nvim-pack-lock.json`. Reinstale o arquivo do projeto e peça ao `vim.pack` para seguir o lockfile:

```sh
python3 scripts/install.py --apply
```

```sh
nvim --headless -c 'lua vim.pack.update(nil, { target = "lockfile", force = true })' -c 'qa'
```

**`Ctrl+/` não comenta.** Alguns terminais não mandam essa tecla. No Kitty funciona; em outro, use `gcc` no modo normal.

**Sobrou `~/.local/share/nvim/lazy/`.** É do gerenciador antigo e não é mais lido. Pode apagar quando quiser; o LW não apaga.

## Onde fica

- Config: `config/nvim/init.lua`, instalada em `~/.config/nvim/init.lua` pelo `scripts/install.py`
- Versões dos plugins: `config/nvim/nvim-pack-lock.json` → `~/.config/nvim/nvim-pack-lock.json`
- Plugins baixados: `~/.local/share/nvim/site/pack/core/opt/`
- Cores: `~/.cache/wal/colors-wal.vim`, escrito pelo tema do LW (`extras/theme/`)
- Entradas do `Ctrl+R`: `~/.local/state/nvim/rice-run/`; binários: `~/.cache/nvim/rice-run/`
- Escolha do editor: `[system] editor` em `~/.config/lw/config.toml` (padrão `"neovim"`)
