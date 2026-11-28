# TERMINAL

Ajusta o terminal (fonte, cores, prompt, fastfetch e a saudação de cada terminal novo) e três partes do Hyprland: animações, janelas e teclado/touchpad. Tudo com prévia, mudança ao vivo e gravação só quando você manda.

Abre com `lw terminal` (sem atalho de teclado por padrão).

![TERMINAL: aba KITTY](../../docs/prints/terminal-kitty.png)

## O que faz

Mexer num controle já aplica onde dá: o tamanho da fonte, a opacidade, a margem e as cores mudam na hora em todo kitty aberto (`kitty @`), e as opções do Hyprland mudam na sessão (`hyprctl eval`). Prompt, saudação e fastfetch aparecem só na prévia, porque um fish já aberto não troca o prompt sozinho. Nada vai para arquivo até você apertar `w`; `u` desfaz.

O LW nunca edita o `kitty.conf`, o `config.fish` nem os `.lua` do Hyprland. Ele grava arquivos próprios em `~/.config/lw/terminal/`, e cada um daqueles tem uma linha no fim que carrega o do LW, se existir. Apagar a pasta volta tudo ao rice.

A primeira vez exige o `install.py --apply` (que põe essas linhas e liga o controle remoto do kitty) e um kitty aberto depois disso: os kitty abertos antes não têm o socket, e o LW avisa no rodapé.

## Telas

### TERMINAL

Uma tela com abas, como no protótipo: KITTY, CORES, PROMPT, FASTFETCH, SAUDAÇÃO e, depois do separador `│ hyprland`, ANIMAÇÕES, JANELAS e INPUT. À esquerda os controles; à direita a prévia (um kitty de mentira sobre o wallpaper, a curva da animação ou o desenho das janelas) e, embaixo, os comandos que a mudança rodou.

- **KITTY:** fonte (só as instaladas), tamanho, altura da linha, opacidade, margem, formato do cursor e se pisca.
- **CORES:** o esquema do wallpaper (o adaptativo, que muda com o wallpaper) ou um fixo: catppuccin, gruvbox, rosé pine, tokyo night. Mostra as 16 cores.
- **PROMPT:** o do rice, minimal, caminho + git, duas linhas, ascii brackets, com tempo/status.
- **FASTFETCH:** logo (LW, CachyOS, pequeno, nenhum), quantos módulos e a cor do logo.
- **SAUDAÇÃO:** o que aparece em cima ao abrir um terminal: nada (o de hoje), fastfetch, pokémon, frase + vaca, bonsai, sorteio, e os teus MODELOS. O que precisa de um programa que não está instalado some da lista. `f` troca entre todo terminal novo e só o primeiro do dia.
- **ANIMAÇÕES:** a curva (rice, linear, snappy, easeOutBack, slow), a duração e o estilo das janelas e dos workspaces. No perfil minimal as animações ficam desligadas: a escolha vale quando você passar para o refined.
- **JANELAS:** `gaps_in`, `gaps_out`, `border_size`, `rounding`, `dim_inactive` e `follow_mouse`.
- **INPUT:** `repeat_rate`, `repeat_delay`, `sensitivity`, `natural_scroll` e `kb_layout`.

![TERMINAL: aba JANELAS](../../docs/prints/terminal-janelas.png)

**Exemplo:** quero a fonte maior e as cores do gruvbox. Em KITTY, `j` até tamanho, `l` duas vezes: os kitty abertos já crescem. `]` vai para CORES, `j` até gruvbox. Gostei: `w` grava. Não gostei: `u` volta ao que estava.

**Exemplo de MODELOS:** quero um gif meu ao abrir o terminal. Em SAUDAÇÃO, escolho o tipo `imagem / gif`, ESCOLHER ARQUIVO, dou um nome e SALVAR. O LW copia o arquivo para `~/.config/lw/greet/` e o modelo vira uma opção da lista (e entra no sorteio). `x` em cima dele tira o modelo e a cópia.

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `[` / `]` | TERMINAL | aba anterior / próxima |
| `j` / `k` | TERMINAL | próximo / anterior (em CORES, PROMPT e SAUDAÇÃO já escolhe) |
| `h` / `l` | TERMINAL | diminui / aumenta, ou a opção ao lado |
| `Enter` / `Espaço` | KITTY, FASTFETCH, Hyprland | liga/desliga ou próxima opção |
| `f` | SAUDAÇÃO | todo terminal novo ↔ só o primeiro do dia |
| `x` | SAUDAÇÃO | tira o modelo escolhido |
| `w` | TERMINAL | grava o que está ao vivo (com backup) |
| `u` | TERMINAL | desfaz o ao vivo; sem nada ao vivo, desfaz o último `w` |

## Comandos `lw`

O estado da tela inteira: abas, controles com o valor de agora, o que está ao vivo, a prévia e os comandos.

```sh
lw term state --json
```

```json
{"ok": true, "action": "term state", "data": {"tabs": [{"id": "kitty", "name": "KITTY", "hyprland": false, "controls": […]}, …], "live": [], "saved": [], …}, "warnings": []}
```

Muda uma chave ao vivo (as chaves estão no `state`: `kitty.size`, `colors.scheme`, `prompt.style`, `greet.mode`, `hypr.gaps_in`, `anim.curve`…):

```sh
lw term set kitty.size 13 --json
```

```json
{"ok": true, "action": "term set", "data": {…, "live": ["kitty.size"], "commands": ["kitty @ set-font-size --all 13"]}, "warnings": []}
```

Grava (o `w`) e desfaz (o `u`):

```sh
lw term save --json
```

```sh
lw term undo --json
```

Os modelos da saudação. `--kind` é `cmd`, `img`, `txt`, `sh` ou `dir`; imagem, texto e script são copiados para `~/.config/lw/greet/`.

```sh
lw greet add --kind img --name "meu gif" ~/Imagens/gato.gif --json
```

```sh
lw greet list --json
```

```sh
lw greet remove 1 --json
```

## Dependências

Obrigatórias (já vêm com SISTEMA):

```sh
sudo pacman -S --needed kitty hyprland
```

Opcionais, cada uma só para a sua saudação (sem ela, a opção some da lista):

```sh
sudo pacman -S --needed fastfetch fortune-mod cowsay zenity
```

```sh
paru -S pokemon-colorscripts-git cbonsai
```

`fortune` e `cowsay` juntos dão a frase + vaca. O `zenity` é o seletor de arquivo dos MODELOS; sem ele, use `lw greet add` no terminal.

## Problemas comuns

**O rodapé diz "nenhum kitty com controle remoto aberto".** O kitty só cria o socket se o `kitty.conf` instalado tiver o `listen_on`, e só ao abrir. Rode o install e abra um kitty novo; até lá, a mudança vale ao gravar (`w`), quando o kitty relê a config.

```sh
python3 scripts/install.py --apply
```

**Gravei e o prompt não mudou.** Prompt, saudação e fastfetch valem no próximo terminal. Se nem no próximo, confira se o `config.fish` instalado tem a linha do `terminal.fish` (o install põe).

**Gravei o cursor e ele não mudou.** A shell integration do kitty põe o cursor em barra no prompt do fish, e no reload o kitty só troca o `cursor_shape` se o programa não tiver mexido nele. Por isso, quando você escolhe forma ou piscar, o `~/.config/lw/terminal/kitty.conf` ganha `shell_integration enabled no-cursor` (se o `kitty.conf` instalado já define `shell_integration`, o LW mantém o valor dele e só acrescenta o `no-cursor`). A variável da integração é definida quando o shell abre, então vale só no kitty aberto depois do `w`: feche e abra o terminal.

**Quero voltar tudo ao rice.** Apague os arquivos do LW e reabra o kitty; o Hyprland volta no próximo `hyprctl reload`.

```sh
rm -r ~/.config/lw/terminal
```

## Onde fica

- Telas: `gui/terminal/`
- Comandos: `extras/cmd_terminal.py` (lógica em `extras/terminal.py`; esquemas de cor em `extras/terminal-cores/`)
- Config: o que foi gravado em `~/.config/lw/terminal/` (`escolhas.json` e os arquivos gerados: `kitty.conf`, `terminal.fish`, `fastfetch.jsonc`, `hyprland.lua`)
- Modelos: `~/.config/lw/greet/` (as cópias e `modelos.json`)
- Estado: `~/.local/state/rice-minimal/lw/terminal-ao-vivo.json` (o que está ao vivo) e `terminal-ultimo-w.json`; backups em `~/.local/state/rice-minimal/lw/backups/terminal/`
