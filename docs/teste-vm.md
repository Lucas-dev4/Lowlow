# Teste do LW numa VM limpa

Roteiro para testar o LW numa VM com CachyOS + Hyprland recém-instalados, começando pelo `lw setup`. No fim estão as suposições da máquina do autor que podem quebrar lá, cada uma com arquivo:linha. Anote o que quebrar e traga numa sessão "corrija o que quebrou na VM: <erros>".

## 0. A VM

- CachyOS com a edição **Hyprland** no instalador. Usuário com outro nome que não `lucas` (ex.: `teste`), justamente para pegar o que está fixo.
- 4 GB de RAM ou mais, 3D ligado (virtio-gpu com OpenGL, ou virgl). Sem aceleração, o Quickshell abre devagar e o visualizador engasga.
- Tire um **snapshot** logo depois da primeira entrada no Hyprland. Cada rodada do teste começa dele.

## 1. Clonar

No terminal do Hyprland (kitty):

```sh
sudo pacman -S --needed git python
git clone https://github.com/Lucas-dev4/Lowlow ~/lowlow
cd ~/lowlow
git switch modulos
```

## 2. `lw setup` (antes de qualquer outra coisa)

O `lw` ainda não está em `~/.local/bin`, então chame pelo arquivo:

```sh
python3 extras/rice.py setup
```

Ele só usa a biblioteca padrão do Python, então tem que abrir mesmo sem nenhum pacote do LW.

### Roteiro de 3 minutos

| Tempo | Faça | Tem que acontecer |
|---|---|---|
| 0:00 | abrir | moldura `LW SETUP`; uma lista só: `[x] SISTEMA fixo` e, embaixo, as dependências dele (recuadas), depois `[x] MÚSICA` com as dele, e assim por diante; a primeira linha destacada na largura toda; no rodapé o mapa das teclas e `Marcados (N): …` com as obrigatórias que faltam |
| 0:15 | `e` em SISTEMA | aviso `SISTEMA é fixo`, nada muda |
| 0:25 | `s` até JOGOS, `e` | vira `[ ] JOGOS`, as dependências dele somem de `Marcados`, e aparece `vale na próxima abertura do LW`; `cat ~/.config/lw/config.toml` (noutro terminal) mostra `games = false` |
| 0:40 | `e` de novo (ou `Espaço`: também marca) | volta `[x] JOGOS`, com as obrigatórias que faltam marcadas de novo |
| 0:50 | `w` até uma opcional que falta em SISTEMA (ex.: `wl-copy`), `e` | ganha `[x]` e entra em `Marcados` |
| 1:05 | `↑`/`↓` | andam igual a `w`/`s`; a lista rola se não couber |
| 1:15 | `i` | tela `CONFIRMAR INSTALAÇÃO` com a lista dos pacotes de **todos** os módulos marcados, um `sudo pacman -S --needed …` (e um `paru`/`yay`, se houver AUR), e `Cancelar` selecionado |
| 1:30 | `Enter` (em Cancelar) | volta com `instalação cancelada · nada foi instalado`; nada rodou |
| 1:40 | `i`, `s`, `Enter` (Confirmar) | sai do curses; o pacman roda no terminal e pede a senha uma vez; ao fim, `Enter volta ao lw setup` |
| 2:20 | `Enter` | de volta à TUI, `[ OK ] instalado`; o que foi instalado aparece como `OK` |
| 2:30 | `s` até `cliamp` (em MÚSICA) | aparece como `falta` **sem caixa**, com o caminho manual; `e` nele mostra esse caminho em vez de marcar |
| 2:45 | `q` | sai sem erro, o terminal volta normal |

Anote também:

- se algum pacote do `sudo pacman -S` não existe no repositório do CachyOS (o pacman para e nada é instalado);
- se a tela cabe num terminal de 80×24.

Para ver o mesmo sem a TUI:

```sh
python3 extras/rice.py modules deps sistema
python3 extras/rice.py modules deps musica --optional
```

## 3. O que não é pacote

- **cliamp**: baixe o binário da página de releases (`modules/music/README.md`), confira o `checksums.txt` e ponha em `~/.local/bin/cliamp` com `chmod +x`.
- **Nemo** (atalho `Super+E`): `sudo pacman -S nemo nemo-fileroller cinnamon-translations`. O `install.py` só avisa.

## 4. Instalar as configs

```sh
python3 scripts/install.py            # mostra o que vai mudar
python3 scripts/install.py --apply    # instala, com backup antes
```

Confira:

- `~/.local/bin/lw` existe;
- `~/.config/hypr/config/rice-integration.lua` tem `/home/teste`, não `/home/lucas`;
- `~/.config/hypr/hyprland.lua` ganhou os `require("config.rice-…")`.

Depois saia da sessão e entre de novo.

## 5. O que rodar e observar

1. `lw doctor`: as checagens da sessão e as dependências por módulo. Anote cada `FAIL` e `WARN`.
2. `Super+BackSpace`: o LW abre em SISTEMA. Troque de wallpaper e veja as cores mudarem no kitty e na barra.
3. `Super+M`: MÚSICA abre e o cliamp liga. Ponha uma música em `~/Músicas` antes; numa VM em inglês, a pasta pode ser `~/Music`. `Super+N` passa a faixa.
4. `Super+G`: JOGOS abre. Com a pasta `~/.local/share/lw` ainda inexistente, a lista começa vazia. Adicione um jogo (`+ JOGO`, ou `lw game add --exe /usr/bin/true` noutro terminal): ele tem que aparecer **sem fechar o LW**.
5. `lw modules disable musica` e `Super+M`: aparece a notificação `módulo MÚSICA desligado`. Depois, `lw modules enable musica`.
6. Feche e abra o LW. Nada de erro no `~/.local/state/rice-minimal/` nem na notificação.

## Suposições da máquina do autor

O que está fixo e pode quebrar numa máquina limpa. Corrigido nesta sessão: só o item 3.

### 1. Usuário `lucas` fixo no greeter (corrigido)

Corrigido em 2026-11-28: `python3 scripts/install.py --greeter` imprime o `greeter.toml` com o usuário atual (a última linha do `install.py --apply` traz o comando com `sudo install`), e o `restore_greeter.sh` usa quem chamou o `sudo` (`$SUDO_USER`) e a pasta pessoal dele. Antes:


- `config/greeter/greeter.toml:20`: `default = "lucas"` em `[user]`. O `install.py` não instala esse arquivo (`scripts/install.py:269` diz para fazer à mão com sudo). Copiado como está, o greeter sugere um usuário que não existe na VM.
- `scripts/restore_greeter.sh:9`: `FLAG=/home/lucas/.local/state/…`, caminho fixo.
- `scripts/restore_greeter.sh:27`: `passwordless-sync disable lucas`, usuário fixo.

### 2. `~/.local/bin` no PATH, de onde vêm o `lw` e o `cliamp`

- `config/hypr/rice-integration.lua:10-16` e `config/waybar/config.jsonc:38` chamam `/home/lucas/.local/bin/lw` e `/home/lucas/.local/bin/cliamp` pelo caminho absoluto. O `install.py` troca `/home/lucas` pelo HOME (`scripts/install.py:77-80`), mas o `cliamp` precisa ter sido posto lá à mão.
- `extras/cli.py:117`: o `lw gui` acrescenta `~/.local/bin` ao PATH só da janela, porque o PATH do Hyprland não tem essa pasta (comentário em `gui/Music.qml:86`).
- `extras/doctor.py:27`: o doctor também procura em `~/.local/bin`. Por isso ele dá `OK` para o cliamp mesmo quando o terminal não acha o programa.
- No terminal, quem põe `~/.local/bin` no PATH é o `/usr/share/cachyos-fish-config/cachyos-config.fish` (`fish_add_path ~/.local/bin`, linha 25 na minha máquina), carregado por `config/fish/config.fish:3`. No CachyOS isso funciona. Sem esse arquivo (Arch puro), `lw` e `cliamp` digitados no fish não são achados. **Corrigido em 2026-11-28:** o `config/fish/config.fish` faz `fish_add_path -P ~/.local/bin` logo depois, então o fish do repositório acha os dois mesmo sem a config do CachyOS.

### 3. Biblioteca de JOGOS vazia na primeira vez (corrigido)

- `gui/Games.qml`, no `FileView` do `games.json`: se `~/.local/share/lw` não existia quando a janela abriu, o `FileView` não acompanhava o arquivo, e a biblioteca ficava vazia até reabrir o LW. Agora, quando o primeiro scan termina sem que o arquivo tenha sido lido (`fileSeen`), ele relê (`gui/Games.qml:107`) e passa a acompanhar. O teste é `tests/test_gui.py`, `test_a_clean_machine_sees_the_library_without_reopening`.

### 4. Outros caminhos e arquivos da minha máquina

- **Corrigido em 2026-11-28:** o `scripts/session.py` agora grava cópias da config e do estilo com os caminhos do HOME e da pasta do repositório (o mesmo `render()` do `install.py`) em `$XDG_RUNTIME_DIR/lw-waybar/` e abre a Waybar com elas. Antes: `config/waybar/config.jsonc:34,37,38` e `config/waybar/style.css:1,52`: `/home/lucas/...` fixo, e ninguém trocava. O `install.py` não instala a Waybar (não está em `FILES`, `scripts/install.py:32`); o `scripts/session.py:34-35` abre a `waybar -c`/`-s` direto com os arquivos do repositório. Na VM, o módulo LW da barra (`lwbar.py`), o clique direito (cliamp) e as cores do tema (`@import` do `colors.css`) quebram. Este é certo, não só provável.
- `config/waypaper/config.ini:2,4`: pasta `~/Imagens/Wallpapers` e `default-wallpaper.png`. O caminho é trocado pelo do usuário, mas o nome da pasta é o da instalação em português, e a imagem precisa existir. Sem ela, o doctor dá `FAIL` em "Wallpaper reference".
- `config/autostart/rice-minimal.desktop:5`: o caminho do autor (`/home/lucas/lowlow`) só vale depois do `install.py`, que troca pelo da pasta do clone, seja qual for o nome.
- `scripts/install.py:135`: os `require("config.rice-…")` só entram se `~/.config/hypr/hyprland.lua` existir. Se o Hyprland da VM vier com `hyprland.conf` (sem Lua), nada do rice é carregado e o `install.py` não avisa. O doctor mostra `FAIL` em "Lua appearance include".
- `config/greeter/greeter.toml:17`: a sessão `Hyprland (uwsm-managed)`, que precisa existir com esse nome.
- `scripts/test_adaptive_session.py:96`: `/home/lucas/.config/kitty/kitty.conf` fixo (é teste de sessão real; não roda na suíte).

### 5. Programas que o LW usa e os manifestos não declaram

- `noctalia-greeter` e `greetd`: a tela GREETER e o `scripts/restore_greeter.sh:10,20`.
- `nemo`: `config/hypr/rice-integration.lua:20`. `dconf`: `scripts/install.py:235` (`dconf load /org/nemo/`).
- `yazi`: `config/fish/functions/y.fish:4` e `Super+Shift+E`.
- `fastfetch`: `config/fish/functions/fastfetch.fish:4`. Só embrulha o programa; sem ele, dá erro ao chamar.
- `zoxide`: `config/fish/conf.d/zoxide.fish:2`, já protegido por `command -q`.
- `git`: o `lazy.nvim` se baixa sozinho no primeiro `nvim` (`config/nvim/init.lua:65`), e sem rede o nvim abre sem tema.
- `pcsx2-qt`: `extras/emulators.py:139` e `extras/games.py:330`. Fica fora de JOGOS como os AppImages, mas é procurado também no PATH.
- `fc-list` (fontconfig), `pgrep`/`pkill` (procps-ng), `setsid` (util-linux): vêm com a base. Ficam listados para o caso de um Arch mínimo.

### 6. Pacotes e repositórios

Conferido com `pacman -Si` (só consulta). Se um nome faltar no repositório da VM, o `lw setup` mostra na hora: o `pacman` falha e não instala nada.

- `noctalia` e `quickshell`: conferidos no pacman (2026-11-26), os dois estão no `extra` e no `cachyos-extra-v3`, e são o que a minha máquina usa. O `noctalia` do extra é um shell próprio, sem Quickshell. **Se a VM vier com o `noctalia-shell`** (repositório cachyos), ele traz o `noctalia-qs`, que conflita com o `quickshell`. O `lw setup` mostra `conflito` em `qs` e `noctalia` e não pede nenhum dos dois. Anote se for o caso: decidir a troca é à mão.
- `matugen`: está no `extra` (conferido). `waypaper`: só no repositório `cachyos`, então no CachyOS funciona.
- `waypaper` e `ryujinx` estão no CachyOS mas não no Arch (`docs/proximas.md`, sessão 6).
