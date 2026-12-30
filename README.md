# LowLow

Meu ambiente no CachyOS com Hyprland, com um app só pra mandar em tudo: o **LowLow**, ou `lw` pros íntimos (é o nome do comando).
Ele tem sete seções: **SISTEMA** (wallpaper, cores, atalhos, bloqueio, backups), **MÚSICA** (player, rádio, biblioteca, downloads), **JOGOS** (biblioteca, backlog, horas jogadas, emuladores), **TERMINAL** (fonte, cores, prompt e saudação do kitty; animações, janelas e teclado do Hyprland), **DISPOSITIVOS** (impressora, áudio, monitores, controle, pendrive, Bluetooth e testes rápidos do hardware), **ENVIAR** (experimental: manda arquivos pra uma pasta, o celular ou um servidor) e **IA** (conversa, prompts e modelos do ollama, tudo local); as duas últimas vêm desligadas até você ligar.
As cores de tudo (app, terminal, barra, Neovim, tela de login) saem do wallpaper, e a fonte é JetBrains Mono em todo canto.
Por trás da janela tem o comando `lw`: cada botão do app é um `lw alguma-coisa --json`, então tudo também funciona pelo terminal.
Nada aqui mexe em boot, partição, senha ou driver: é só configuração e código do usuário.

## Vídeo

https://github.com/user-attachments/assets/c55c99f5-20d6-496a-bf9a-05ee50a5702b

## Prints

| | |
|---|---|
| ![SISTEMA: wallpapers](docs/prints/modulos/sistema-wallpapers.png) | ![MÚSICA: tocando agora](docs/prints/modulos/musica-tocando.png) |
| SISTEMA · WALLPAPERS | MÚSICA · TOCANDO |
| ![MÚSICA: equalizador](docs/prints/modulos/musica-equalizador.png) | ![JOGOS: biblioteca](docs/prints/modulos/jogos-biblioteca.png) |
| MÚSICA · EQUALIZADOR | JOGOS · BIBLIOTECA |
| ![JOGOS: backlog](docs/prints/modulos/jogos-backlog.png) | ![JOGOS: desempenho](docs/prints/modulos/jogos-desempenho.png) |
| JOGOS · BACKLOG | JOGOS · DESEMPENHO |
| ![TERMINAL: kitty](docs/prints/modulos/terminal-terminal.png) | ![SISTEMA: atalhos](docs/prints/modulos/sistema-atalhos.png) |
| TERMINAL · KITTY | SISTEMA · ATALHOS |
| ![DISPOSITIVOS](docs/prints/modulos/dispositivos-dispositivos.png) | ![DISPOSITIVOS: hardware](docs/prints/modulos/dispositivos-hardware.png) |
| DISPOSITIVOS | DISPOSITIVOS · HARDWARE |
| ![JOGOS: emuladores](docs/prints/modulos/jogos-emuladores.png) | ![IA: chat](docs/prints/modulos/ia-chat.png) |
| JOGOS · EMULADORES | IA · CHAT |

Os prints são do LW rodando de verdade, por cima do wallpaper; ENVIAR e SISTEMA · ATALHOS ainda são da versão com dados inventados. O `scripts/prints.py` gera tudo sem tela, com dados de mentira (músicas, jogos e wallpapers):

```sh
python3 ~/lowlow/scripts/prints.py
```

## Instalar

Precisa de um CachyOS (ou Arch) com Hyprland já rodando. Num terminal:

```sh
git clone https://github.com/Lucas-dev4/Lowlow ~/lowlow && ~/lowlow/instalar.sh
```

O `instalar.sh` faz, em ordem:

1. confere se é CachyOS/Arch e se o Hyprland está instalado (e se recusa a rodar como root);
2. lê as dependências obrigatórias de SISTEMA do manifesto (`modules/system/module.toml`), mostra o que falta e os comandos exatos (um `sudo pacman -S --needed …` com tudo do repositório e um `paru`/`yay` com o que for do AUR), e só roda depois do seu `s`;
3. roda o `scripts/install.py --apply`, que faz backup antes em `backups/install-*` e desfaz sozinho se algo falhar;
4. garante o `lw` no PATH (o fish já resolve; pro bash/zsh vai uma linha no `~/.profile`, com backup);
5. abre o `lw setup` pra você escolher os módulos e instalar o que cada um usa;
6. sobe a Waybar já nesta sessão (o LW desliga a barra do Noctalia) e, com o VSCode escolhido, diz onde ficou a pasta de exemplo de C/C++;
7. lista o que fica pra fazer à mão (a tela de login, o cliamp).

Pode rodar de novo quantas vezes quiser: o que já está feito ele pula. A pasta não precisa se chamar `lowlow`; o LowLow se acha pela própria localização.

Quer só ver o que mudaria, sem mexer em nada?

```sh
python3 ~/lowlow/scripts/install.py
```

A tela de login (greeter) precisa de `sudo` e fica de fora; este comando instala o `greeter.toml` já com o seu usuário:

```sh
python3 ~/lowlow/scripts/install.py --greeter | sudo install -m 644 /dev/stdin /var/lib/noctalia-greeter/greeter.toml
```

O roteiro pra testar num PC limpo está em [docs/teste-pc-limpo.md](docs/teste-pc-limpo.md) (e o da VM, mais longo, em [docs/teste-vm.md](docs/teste-vm.md)).

## Testar

Os testes de unidade não encostam na sessão, no som nem no seu `~/.config`:

```sh
cd ~/lowlow && python3 -m unittest discover -s tests -q
```

Teste da seção MÚSICA contra um cliamp de verdade, isolado num `HOME` temporário:

```sh
~/lowlow/scripts/music-check.sh
```

Conferir se os arquivos do projeto batem com a lista de integridade (os testes falham se ela estiver velha):

```sh
python3 ~/lowlow/scripts/integrity.py --check
```

Depois de editar um arquivo gerenciado, atualize a lista:

```sh
python3 ~/lowlow/scripts/integrity.py
```

> Os `scripts/test_*.py` mexem na sessão de verdade (Waybar, Noctalia). Só rode se souber o que está fazendo.

## Restaurar

Listar os backups e o comando certo para cada um:

```sh
lw backups list
```

Ver o que um backup restauraria, sem mexer em nada (troque `NOME` pelo nome da pasta):

```sh
python3 ~/lowlow/scripts/restore.py ~/lowlow/backups/NOME
```

Restaurar de verdade (antes ele confere o backup inteiro e guarda o estado atual num backup de resgate):

```sh
python3 ~/lowlow/scripts/restore.py ~/lowlow/backups/NOME --apply
```

Voltar só a paleta anterior:

```sh
lw palette restore
```

Voltar só o perfil anterior:

```sh
lw profile restore
```

Se a tela de bloqueio der problema, pelo TTY (`Ctrl+Alt+F3`):

```sh
lw lock-restore
```

Tela de login (precisa de sudo):

```sh
sudo sh /var/backups/rice-greeter/restore.sh
```

O código do projeto nunca é restaurado por esses comandos: para isso use o git.

## Módulos

| Módulo | Atalho | O que faz |
|---|---|---|
| [SISTEMA](modules/system/README.md) | `Super+BackSpace` | wallpaper, paleta, atalhos, perfil, bloqueio, tela de login, backups e diagnóstico (não desliga) |
| [MÚSICA](modules/music/README.md) | `Super+M` | toca pelo cliamp: fila, equalizador, rádio, biblioteca, busca e download online |
| [JOGOS](modules/games/README.md) | `Super+G` | biblioteca da Steam, Wine/Proton, Hydra e emuladores, backlog, horas e recomendações |
| [TERMINAL](modules/terminal/README.md) | `lw terminal` | fonte, cores, prompt, fastfetch e saudação do kitty; animações, janelas e input do Hyprland, ao vivo e gravados com `w` |
| [DISPOSITIVOS](modules/devices/README.md) | `lw devices` | impressora, áudio, monitores, controle e pendrive; Bluetooth; testes rápidos de CPU, GPU, RAM, disco e rede com histórico |
| [ENVIAR](modules/send/README.md) | `lw enviar` | **experimental — vira SERVIDOR na 1.1** · arrasta um arquivo e manda para uma pasta (local ou samba montado), o celular (KDE Connect) ou um servidor (rsync); o que o celular manda cai numa pasta escolhida |
| [IA](modules/ai/README.md) | `lw ia` | conversa, prompts salvos e modelos do ollama, rodando na máquina; todo pedido passa por uma fila do lw, que a tela PROCESSOS mostra |

Ligar ou desligar um módulo (vale na próxima abertura do LW):

```sh
lw modules disable jogos
```

```sh
lw modules enable jogos
```

Outras partes, fora do app:

- [Tema que segue o wallpaper](extras/theme/README.md): como as cores são geradas e espalhadas.
- [Seletor de wallpapers no terminal](extras/wallpapers/README.md): o comando `wallpapers`.
- [Editor de atalhos no terminal](extras/supers/README.md): o comando `supers`.
- [O gato](extras/goocat/README.md): o gatinho do [Goo Shell](https://github.com/exoxeph/goo-shell) que mora na borda da tela, dorme de noite e persegue o mouse. Abre no login; `goocat stop` fecha, e `cat = "off"` em `[system]` no `~/.config/lw/config.toml` desliga de vez.
- [Terminal, Waybar e aparência](docs/terminal.md): Neovim, Fish, bat, fzf, fastfetch e a barra.

O contrato que todo módulo segue está em [docs/modulos.md](docs/modulos.md), e o modelo dos READMEs em [docs/modelo-modulo.md](docs/modelo-modulo.md).

## Atalhos gerais

| Atalho | Faz |
|---|---|
| `Super+BackSpace` / `Super+M` / `Super+G` | abre o LW em SISTEMA / MÚSICA / JOGOS (de novo na mesma seção, fecha) |
| `Ctrl+J` (no LW) | esconde o LW sem fechar; o atalho Super traz de volta |
| `Alt+1` / `Alt+2` / `Alt+3` (no LW) | troca de seção |
| `1`…`9` (no LW) | escolhe a tela da seção |
| `q` ou `Esc` (no LW) | fecha |
| `Super+Return` | Kitty |
| `Super+E` | Nemo |
| `Super+Shift+E` | Yazi num Kitty |
| `Super+=` / `Super+-` | volume |
| `Super+N` / `Super+Shift+N` | próxima / música anterior |
| `Super+Shift+Space` | tocar / pausar |
| `Super+Shift+M` | mudo |
| `Super+Space` | lançador do Noctalia |
| `Super+Ctrl+Alt+W` | Waypaper |
| `Super+Ctrl+Alt+S` | editor de atalhos no terminal (`supers`) |
| `Super+Ctrl+Alt+N` | Neovim num Kitty |
| `Super+Ctrl+Alt+B` | reinicia a Waybar |

Os atalhos ficam em `~/.config/hypr/config/binds.lua` (os do sistema) e em `config/hypr/rice-integration.lua` (os deste projeto). Dá para mudar pela tela ATALHOS do LW ou pelo `supers`, que checam conflito e fazem backup.

## Arquivos: Nemo e Yazi

Tem dois gerenciadores de arquivos, cada um para uma coisa:

- **Nemo** (`Super+E`) é o gráfico, com janela e mouse. Bom para ver miniaturas de fotos e vídeos, arrastar arquivos para o navegador, compactar e extrair (botão direito → **Compactar** / **Extrair aqui**) e abrir arquivos no Neovim (botão direito → **Abrir no Neovim**).
- **Yazi** (`Super+Shift+E`, ou `y` no Fish) é o do terminal, só teclado. Bom para andar rápido entre pastas, renomear e mover em lote e voltar ao terminal já na pasta onde você parou (com o `y`). Com o `zoxide`, `z nome` pula para uma pasta que você usa muito.

Regra de bolso: mexendo em mídia ou com o mouse, Nemo; já no terminal, Yazi.

Instalar os dois (o `cinnamon-translations` põe o Nemo em português):

```sh
sudo pacman -S --needed nemo nemo-fileroller cinnamon-translations
```

```sh
sudo pacman -S --needed yazi 7zip zoxide
```

### Onde ficam as configs

| O quê | No projeto | Instalado em |
|---|---|---|
| Opções do Nemo (lista, pastas primeiro, miniaturas, terminal) | `config/nemo/nemo.dconf` | no dconf, em `/org/nemo/` |
| "Abrir no Neovim" do Nemo | `config/nemo/actions/rice-neovim.nemo_action` | `~/.local/share/nemo/actions/` |
| Opções do Yazi | `config/yazi/yazi.toml` | `~/.config/yazi/yazi.toml` |
| Cores do Yazi | gerado a cada troca de wallpaper | `~/.config/yazi/theme.toml` |
| Atalhos e transparência do Nemo | `config/hypr/rice-integration.lua` | lido pelo Hyprland |

O jeito certo é editar o arquivo **do projeto** e reinstalar; editar direto o instalado também funciona, mas o `lw doctor` vai avisar que ele não bate mais com o repositório. O `theme.toml` do Yazi não adianta editar: ele é refeito a cada troca de wallpaper.

### Editar com o Neovim ou com o nano

Com o Neovim (no Fish, `vim` também abre ele; ele abre no modo inserção e salva sozinho; `Esc` e depois `:q` sai):

```sh
nvim ~/lowlow/config/yazi/yazi.toml
```

Com o nano, se preferir algo mais simples (`Ctrl+O` salva, `Ctrl+X` sai):

```sh
nano ~/lowlow/config/yazi/yazi.toml
```

Depois de editar no projeto, aplique:

```sh
python3 ~/lowlow/scripts/install.py --apply
```

As opções do Nemo estão no dconf, não num arquivo de texto. Para ver como estão:

```sh
dconf dump /org/nemo/
```

Para mudar, edite `config/nemo/nemo.dconf` (com `nvim` ou `nano`, como acima) e rode o `install.py --apply`; ele carrega só as chaves que estão lá.

## O comando `lw`

`lw` sem nada abre o painel no terminal (aparência, paleta, bloqueio, backups, doctor). Com um subcomando ele faz uma coisa só, e com `--json` devolve sempre o mesmo envelope, que é o que o app usa:

```json
{"ok": true, "action": "status", "data": {…}, "warnings": []}
```

O nome antigo, `rice`, continua funcionando.

### `lw setup`

O primeiro comando numa máquina nova. Abre uma tela só no terminal: a lista dos módulos e, embaixo de cada um, as dependências dele.

```sh
lw setup
```

- `w`/`s` (ou `↑`/`↓`) andam pela lista; a linha selecionada fica destacada na largura toda.
- `e` (ou `Espaço`) marca ou desmarca a linha: num módulo, liga ou desliga (SISTEMA é fixo) e marca as obrigatórias que faltam; numa dependência, marca o pacote. As obrigatórias dos módulos ligados já vêm marcadas.
- `t` troca o editor entre Neovim (o padrão) e VSCode; as dependências de SISTEMA passam a ser as dele. A config do Neovim está em [config/nvim/README.md](config/nvim/README.md).
- `i` instala tudo o que está marcado, de todos os módulos, de uma vez: mostra a lista dos pacotes e os comandos exatos (um `sudo pacman -S --needed …` com tudo do repositório e um `paru`/`yay -S --needed …` com tudo do AUR; sem `paru` nem `yay`, só lista o que falta) e roda depois de uma confirmação. A senha é pedida no próprio terminal.
- Com o VSCode, a instalação termina deixando ele pronto para C e C++: a extensão clangd (do Open VSX) e a pasta de exemplo `vscode/` nos seus Documentos.
- `q` sai.

Antes do `install.py`, o `lw` ainda não existe: use `python3 extras/rice.py setup`.

### Diagnóstico

Resumo rápido: perfil, paleta, wallpaper e bloqueio.

```sh
lw status
```

Quais módulos estão ligados:

```sh
lw modules list
```

O que falta para um módulo, com o `sudo pacman -S` pronto:

```sh
lw modules deps musica
```

Exemplo (cortado):

```json
{"ok": true, "action": "modules deps", "data": {"module": "music", "name": "MÚSICA",
 "dependencies": [{"name": "cliamp", "optional": false, "why": "é o player", "found": "",
   "manual": "fora dos repositórios; ver modules/music/README.md"},
  {"name": "wpctl", "optional": false, "why": "lê e muda o volume do sistema", "found": "/usr/bin/wpctl"}, …]}}
```

Bluetooth no terminal (`Enter` conecta, `s` procura, `p` pareia, `d` esquece):

```sh
lw bt
```

### `lw doctor`

Confere tudo sem consertar nada: sessão do Hyprland, Noctalia, Waybar, áudio, se os arquivos instalados batem com o repositório e as dependências de cada módulo ligado. No fim, o `sudo pacman -S` do que falta.

```sh
lw doctor
```

Cada linha é `[ OK ]`, `[ WARN ]` ou `[ FAIL ]` com o motivo:

```
[ OK ] Waybar rodando — 1297
[ OK ] Kitty opacity — 0.85
[ WARN ] Neovim colors (pywal.nvim) — missing; run rice sync
[ FAIL ] Wallpaper reference — /missing
```

Uma linha JSON por checagem, à medida que cada uma termina (é o que a tela DIAGNÓSTICO do LW usa):

```sh
lw doctor --stream
```

Um `[ WARN ]` costuma se resolver com `lw sync` (reaplica wallpaper, paleta, bloqueio e login em ordem). Um `[ FAIL ]` num arquivo gerenciado quase sempre é edição feita fora do projeto: rode o `install.py` para ver a diferença.

## Estrutura

```
instalar.sh o instalador (confere, instala o obrigatório, aplica, abre o lw setup)
gui/        o app LowLow: shell.qml, Theme.qml e as telas
  screens/  SISTEMA     player/  MÚSICA     arcade/  JOGOS     terminal/  TERMINAL     devices/  DISPOSITIVOS     send/  ENVIAR     ai/  IA     components/
extras/     o comando lw (rice.py, cli.py, cmd_*.py) e a lógica de cada parte
modules/    um manifesto (module.toml) e um README por módulo
config/     hypr, waybar, kitty, fish, nvim, yazi, nemo, cliamp, fastfetch, greeter
scripts/    install.py, restore.py, integrity.py, session.py, prints.py, music-check.sh
tests/      testes de unidade
docs/       protótipos visuais, contrato de módulo, modelo de README, prints, testes em VM e PC limpo, próximas versões
```

## O que vem depois

O que ficou pra 1.1 (SERVIDOR no lugar do ENVIAR, progresso dos agentes na IA…) está em [docs/proximas.md](docs/proximas.md).

---

**Autor:** Lucas Cândido Pereira.

Licença MIT — veja [LICENSE](LICENSE). A exceção é o gato, em [extras/goocat](extras/goocat/README.md), que é GPL-3.0-or-later como o projeto de onde veio.

**Créditos:** [Hyprland](https://hypr.land), [Quickshell](https://quickshell.org), [Noctalia](https://github.com/noctalia-dev), [Matugen](https://github.com/InioX/matugen), [cliamp](https://github.com/bjarneo/cliamp) (MIT), [cava](https://github.com/karlstav/cava), [Goo Shell](https://github.com/exoxeph/goo-shell) de [exoxeph](https://github.com/exoxeph) (o gato, GPL-3.0), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [radio-browser.info](https://www.radio-browser.info), [IGDB](https://www.igdb.com), [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher), [SDL_GameControllerDB](https://github.com/mdqinc/SDL_GameControllerDB), [Kitty](https://sw.kovidgoyal.net/kitty/), [Fish](https://fishshell.com), [Neovim](https://neovim.io) com vim.pack, pywal.nvim e which-key.nvim, [Yazi](https://yazi-rs.github.io), [Nemo](https://github.com/linuxmint/nemo), [Waybar](https://github.com/Alexays/Waybar), [Waypaper](https://github.com/anufrievroman/waypaper), [JetBrains Mono](https://www.jetbrains.com/lp/mono/) e o [CachyOS](https://cachyos.org).
