# SISTEMA

A base do LW: wallpaper, cores, atalhos, perfil, tela de bloqueio, tela de login, backups e diagnóstico. É o único módulo que não dá para desligar.

Abre com `Super+BackSpace` ou `lw gui`. A troca rápida de wallpaper por cor abre com `Super+W`, sem o LW.

![SISTEMA: wallpapers](../../docs/prints/sistema-wallpapers.png)

## O que faz

Junta num lugar só tudo que muda a cara do sistema. Trocar o wallpaper gera uma paleta nova (Matugen) e espalha as cores para o LW, Kitty, Fish, Neovim, Waybar, Yazi, cliamp, tela de bloqueio e tela de login, tudo de uma vez e com trava. A paleta anterior fica guardada e volta com um clique. Os atalhos do Hyprland são editados com checagem de conflito e backup. Nada aqui mexe em senha, PAM ou boot.

Na barra lateral fica o ATUAL (wallpaper, cores e perfil de agora), que some quando a janela é baixa demais para ele caber abaixo da lista de seções; no rodapé, `SINCRONIZAR` (reaplica tudo em ordem) e `LOG` (o que cada troca fez, ao vivo).

## Telas

### WALLPAPERS

A grade com os wallpapers da pasta do Waypaper, com miniatura, tamanho e formato. Aplicar troca a imagem e gera as cores novas. Na troca, a imagem nova é desenhada na tela em uns 5 s (rascunho, tinta, hachura e cor), sem prender nada: os cliques passam. Para desligar a animação: `touch ~/.local/state/rice-minimal/theme/reveal-off`.

Vídeo também vale (MP4, WebM, MKV, MOV e GIF animado; o GIF parado continua imagem). A grade mostra o vídeo com a miniatura do **quadro da paleta**: é dele que saem as cores, o destaque, a prévia e o desenho. No apply o vídeo fica parado nesse quadro enquanto o desenho roda em cima, e só volta a tocar quando a camada some. Ele pausa sozinho quando uma janela em tela cheia cobre a tela. Quando o vídeo é mais alto que o monitor (os 4K), o LW faz uma cópia 1080p H.264 em `~/.cache/rice-minimal/video/`, num processo solto com prioridade baixa: ela começa quando a prévia do vídeo aparece na grade (ou no apply) e o desenho nunca espera por ela. Se ela não ficou pronta quando a camada some, o original toca (decodificado pela placa) e a cópia vale da próxima vez. Voltar para uma imagem fecha o vídeo e devolve o wallpaper ao Noctalia. O que não é imagem nem vídeo é recusado com erro, antes de a tela mudar.

O painel à direita mostra, para a imagem selecionada, a PALETA QUE VAI SAIR (7 amostras e o destaque de agora → o novo, ou "é a paleta que já está na tela") e as CORES DO TERMINAL, com uma mini Waybar e um mini terminal pintados com elas. Ao andar na grade, a prévia é pedida 300 ms depois de parar (`lw wallpaper preview`), cancelando a que ainda estava rodando; enquanto calcula, aparece "calculando…" e a amostra anterior fica esmaecida. Nada é aplicado.

Em DESTAQUE, chips escolhem o tom de destaque da imagem: `auto` (o tom vivo quando a imagem tem pelo menos 1% de pixels vivos, senão o com mais área colorida) ou um dos candidatos da prévia (`grupo` são os maiores grupos de cor, `vivo` são as luzes e o que salta aos olhos, `suave` são cores apagadas de uma foto quase cinza), cada um com a amostra da cor que vai sair. A escolha fica guardada para aquele wallpaper e vale quando ele for aplicado.

Segurar `espaço` espia: a imagem selecionada ocupa a janela inteira do LW, com "espiando NOME · solte para voltar" embaixo. Soltar volta. Nada é aplicado, o wallpaper de verdade não muda e nenhum comando roda.

**Exemplo:** os lobos (vm63pp) quase não têm cor viva e o auto dá laranja. Prefiro o verde-amarelado do fundo: clico no chip `grupo` de 65° e aplico.

**Exemplo:** quero um wallpaper escuro e só os meus favoritos. Aperto `F` para filtrar os favoritos, ando com as setas, `Enter` aplica. Achei um bom fora dos favoritos? `f` marca.

**Exemplo:** a miniatura engana e não sei se a imagem fica boa na tela. Seguro `espaço`, vejo ela grande, solto e sigo andando.

### TROCA RÁPIDA (Super+W, fora do LW)

Uma camada sobre a tela inteira, sem abrir o LW, com os wallpapers separados pela cor do destaque: vermelho, laranja, amarelo, verde, ciano, azul, roxo, rosa e neutro (menos de 5% de pixels coloridos, a não ser que o auto seja o tom vivo, como luzes numa imagem escura). O tom é o mesmo da prévia, com o destaque escolhido em DESTAQUE quando houver. `↑`/`↓` troca de cor (só as que têm wallpaper, com a contagem), `←`/`→` anda nas miniaturas e a imagem aparece na tela inteira enquanto você anda, sem aplicar nada. `Enter` aplica com o desenho e as cores novas; `Esc` (ou `Super+W` de novo) fecha sem mudar nada. Segue a paleta de agora.

**Exemplo:** quero algo azul. `Super+W`, `↓` até azul, `→` até a que gostei, `Enter`.

### ATALHOS

Todos os atalhos do Hyprland (os do sistema e os do projeto), agrupados, com uma descrição legível de cada um. Dá para gravar uma combinação nova, mudar o comando (quando é texto) e apagar. CONFERIR, RESTAURAR, APAGAR e SALVAR ficam no rodapé, como os botões das outras telas.

**Exemplo:** quero o Kitty em `Super+T`. Acho o atalho do Kitty com `/kitty`, aperto `r` e depois `Super+T`. Se a combinação já existir, ele avisa o conflito antes de gravar; se gravar, guarda um backup.

### PERFIS

Os dois perfis de aparência, mostrando só o que muda entre eles: **Minimal** (sem animações) e **Refined** (animações do Hyprland e do Noctalia).

**Exemplo:** quero as animações de volta. `←`/`→` até Refined, `Enter`. Não gostei? `r` volta ao anterior.

### PALETA

As cores de agora (base, ANSI do terminal e as da Waybar), uma prévia da Waybar e do Kitty, e a paleta anterior. Os botões de SCHEME geram as cores de novo com outro estilo do Matugen (neutral, tonal-spot, vibrant, expressive). Embaixo, INTENSIDADE limita a saturação: discreta, média (o padrão) ou viva; o texto do terminal e da Waybar continua legível (4,5:1) em todas.

**Exemplo:** as cores ficaram apagadas demais. Clico em `vibrant`. Piorou? `r` (VOLTAR À ANTERIOR, pede um segundo clique) volta. Clicar numa cor copia o hex.

### DIAGNÓSTICO

O `lw doctor` com o progresso de verdade: uma linha por checagem, agrupadas, com `[ OK ]`, `[ WARN ]` ou `[ FAIL ]` e o motivo.

**Exemplo:** a barra sumiu. Abro DIAGNÓSTICO, `r` roda de novo, e vejo `[ FAIL ] Waybar rodando`. Aí é `Super+Ctrl+Alt+B` para reiniciar a Waybar.

### BACKUPS

Cada backup que existe, com o tipo e o comando certo para restaurar. Perfil e paleta anteriores voltam ali mesmo; restauração completa e tela de login ficam no terminal.

**Exemplo:** uma instalação deixou algo estranho. Acho o `install-…` mais recente, `y` copia o comando, colo no terminal e rodo primeiro sem `--apply` para ver o que voltaria.

### BLOQUEIO

A prévia da tela de bloqueio com as cores atuais, o escurecimento do fundo (55 a 85%) e o teste real. Senha e PAM nunca mudam.

O fundo do bloqueio acompanha todo apply, de imagem ou de vídeo, mesmo quando a paleta vem do cache ou o gerador falhou e as cores antigas ficaram. Com vídeo aplicado, o bloqueio e a tela de login mostram o **quadro da paleta** (o Noctalia não abre vídeo como imagem), numa cópia em `~/.local/state/rice-minimal/theme/stills/` que não some se o cache for limpo. A checagem do candidato (`lw lock-check`) recusa um fundo que não seja imagem.

**Exemplo:** o bloqueio ficou claro demais. `←`/`→` sobem o escurecimento; `t` faz um teste de verdade (a tela trava, a senha é a de sempre). Só depois de um teste no layout atual de monitores o `ATIVAR` libera.

### LOGIN

Compara o tema que está na tela de login com o tema atual, envia na hora e liga ou desliga o envio automático a cada troca de wallpaper.

**Exemplo:** troquei o wallpaper e a tela de login ficou com as cores velhas. `s` envia agora; `a` liga o automático para não precisar mais.

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `Super+BackSpace` | qualquer lugar | abre o LW em SISTEMA (de novo, fecha) |
| `Alt+1` | no LW | vai para SISTEMA |
| `1`…`8` | SISTEMA | escolhe a tela |
| `Ctrl+J` | no LW | esconde sem fechar |
| `q` / `Esc` | no LW | fecha |
| setas, `Enter` | WALLPAPERS | anda (e mostra a prévia), aplica |
| `espaço` (segurar) | WALLPAPERS | espia a imagem na janela inteira; soltar volta |
| `f` / `F` / `/` | WALLPAPERS | favorita, filtra favoritos, busca |
| `r` / `Enter` / `Del` / `/` | ATALHOS | grava combinação, edita, apaga, busca |
| `←`/`→`, `Enter`, `r` | PERFIS | escolhe, aplica, volta o anterior |
| `c` / `g` / `r` | PALETA | compara, gera de novo, volta a anterior |
| `r`, `←`/`→` | DIAGNÓSTICO | roda de novo, troca de grupo |
| `y` / `/` | BACKUPS | copia o comando, busca |
| `←`/`→`, `t` | BLOQUEIO | escurecimento, teste real |
| `s` / `a` | LOGIN | envia, liga/desliga o automático |
| `Super+W` | qualquer lugar | troca rápida por cor (de novo, fecha) |
| `↑`/`↓`, `←`/`→`, `Enter`, `Esc` | TROCA RÁPIDA | cor, wallpaper, aplica, fecha sem mudar |
| `Super+Ctrl+Alt+W` | qualquer lugar | Waypaper (outro jeito de trocar o wallpaper) |
| `Super+Ctrl+Alt+S` | qualquer lugar | `supers`, os atalhos no terminal |
| `Super+Ctrl+N` | qualquer lugar | liga/desliga o não perturbe das notificações (aviso de 2 s com o novo estado) |

## Comandos `lw`

Todos aceitam `--json` (menos `wallpaper thumbs`) e devolvem `{"ok", "action", "data", "warnings"}`.

Resumo do estado:

```sh
lw status --json
```

```json
{"ok": true, "action": "status", "data": {"profile": "minimal", "generation": "current",
 "generator": "matugen", "wallpaper": {"selected": "…/noite.png", "in_sync": true},
 "lock": {"enabled": false, "tested": false}}, "warnings": []}
```

Wallpaper: listar e aplicar. A lista traz imagens e vídeos; cada um tem `type` (`image` ou `video`) e `size`, e o vídeo tem também `duration` e `frame` (o segundo do quadro da paleta, também a miniatura).

```sh
lw wallpaper list --json
```

```json
{"ok": true, "action": "wallpaper", "data": {"folder": "…/Wallpapers", "current": "…/silksong-grove.3840x2160.mp4",
 "images": [{"path": "…/silksong-grove.3840x2160.mp4", "name": "silksong-grove.3840x2160.mp4", "active": true,
             "thumb": "…/thumbs/….jpg", "bytes": 16710489, "type": "video", "size": [3840, 2160],
             "duration": 18.0, "frame": 9.0}, …]}, "warnings": []}
```

```sh
lw wallpaper apply ~/Imagens/Wallpapers/noite.png
```

Wallpaper do mês: no primeiro login de cada mês, um wallpaper sorteado da pasta (só imagens, sem repetir até passar por todas). O `scripts/session.py` espera o chaveiro do sistema abrir, por até 10 min, e roda este comando; sem o chaveiro aberto, ou se a troca falhar, o próximo login tenta de novo. Uma troca à mão vale até virar o mês. Na mão, o comando só troca se a troca do mês ainda não aconteceu (`reason` diz `already-done` ou `disabled`).

```sh
lw wallpaper monthly --json
```

```json
{"ok": true, "action": "wallpaper", "data": {"changed": false, "reason": "already-done", "month": "2026-12"}, "warnings": []}
```

Prévia: o que aplicar a imagem faria com as cores, sem aplicar nada. Devolve as 7 amostras da paleta (as mesmas que o LW e o Noctalia recebem), as 7 cores do terminal, as cores de cada módulo da Waybar, o destaque de agora e o novo e se é a paleta que já está na tela (`same`). O Matugen roda uma vez por imagem e esquema; depois vem de `~/.cache/rice-minimal/preview/`. Também deixa o desenho da transição pronto. Num vídeo, começa a cópia 1080p em segundo plano, sem duplicar uma que já roda; `copy` diz `started`, `running`, `ready` ou `not-needed` (é `null` numa imagem). Se ele falhar, a prévia sai igual, com um aviso.

```sh
lw wallpaper preview ~/Imagens/Wallpapers/noite.png --json
```

```json
{"ok": true, "action": "wallpaper", "data": {"same": false, "cached": false, "seconds": 0.39,
 "swatches": [{"name": "fundo", "color": "#141314"}, …, {"name": "terciário", "color": "#86eae0"}],
 "terminal": {"red": "#fc7e7e", "green": "#b1ea86", …, "accent": "#cf9bd4"},
 "bar": {"clock": "#cf9bd4", "cpu": "#b1ea86", …}, "accent": {"current": "#eaaf86", "new": "#cf9bd4"},
 "accents": [{"hue": 72, "kind": "vivo", "share": 0.27, "color": "#d6ea86"},
             {"hue": 25, "kind": "grupo", "share": 0.59, "color": "#eaaf86"}], "accent_choice": null,
 "drawing": {"count": 338, "cached": true, …}}, "warnings": []}
```

Grupos por cor (a TROCA RÁPIDA usa; por enquanto só imagens, mas num vídeo a análise já sai do quadro da paleta): cada wallpaper com o tom da prévia (`hue`), a origem (`vivo`, `grupo`, `suave`, ou `escolhido` para um tom guardado que não é candidato) e o grupo. Cria as miniaturas que faltam. A análise de cor é feita na imagem original uma vez e fica em `~/.cache/rice-minimal/groups/`, pelo nome da miniatura; a escolha de destaque é lida na hora. `groups` só traz as cores que têm wallpaper.

```sh
lw wallpaper groups --json
```

```json
{"ok": true, "action": "wallpaper", "data": {"accent": "#eaaf86", "current": "…/noite.png",
 "groups": [{"id": "laranja", "name": "laranja", "color": "#e8924a", "count": 13}, …],
 "images": [{"path": "…/noite.png", "name": "noite.png", "thumb": "…/thumbs/….jpg", "hue": 25,
             "source": "grupo", "colorful": 0.41, "chosen": false, "group": "laranja", "active": true}, …]},
 "warnings": []}
```

Abre a troca rápida (o que o `Super+W` chama); com ela aberta, fecha:

```sh
lw wallpaper quick
```

Quadro da paleta de um vídeo: um segundo, ou `auto` (o meio do vídeo, o padrão). Fica guardado por vídeo em `~/.local/state/rice-minimal/theme/frames.json`, como o destaque, e vale no próximo apply e na próxima prévia. O PNG fica em `~/.cache/rice-minimal/video/frames/`.

```sh
lw wallpaper frame ~/Imagens/Wallpapers/silksong-grove.3840x2160.mp4 --at 12.5 --json
```

```json
{"ok": true, "action": "wallpaper", "data": {"wallpaper": "…/silksong-grove.3840x2160.mp4", "at": 12.5,
 "choice": 12.5, "duration": 18.0, "frame": "…/video/frames/….png"}, "warnings": []}
```

```sh
lw wallpaper frame ~/Imagens/Wallpapers/silksong-grove.3840x2160.mp4 --at auto
```

Destaque de um wallpaper: um tom em graus (de `accents`) ou `auto`. Só guarda; vale no próximo apply e na próxima prévia.

```sh
lw wallpaper accent ~/Imagens/Wallpapers/noite.png --hue 73
```

```sh
lw wallpaper accent ~/Imagens/Wallpapers/noite.png --hue auto
```

Traços da transição desenho: calcula uma vez por imagem e tamanho de monitor (em menos de 1 s) e guarda em `~/.cache/rice-minimal/drawing/<hash>/` (`strokes.json`, `flat.png`, `mask.png`); a segunda chamada vem do cache.

```sh
lw wallpaper drawing ~/Imagens/Wallpapers/noite.png --json
```

```json
{"ok": true, "action": "wallpaper", "data": {"dir": "…/drawing/5732…", "strokes": "…/strokes.json",
 "flat": "…/flat.png", "mask": "…/mask.png", "count": 378, "hatch": 408, "cached": false,
 "size": [1920, 1080], "seconds": 0.191}, "warnings": []}
```

Paleta: ver, gerar de novo com outro estilo ou intensidade, voltar a anterior (com o esquema e a intensidade dela).

```sh
lw palette show --json
```

```json
{"ok": true, "action": "palette show", "data": {"generation": "current", "scheme": "neutral", "intensity": "media",
 "colors": {"background": "#111612", "foreground": "#d9dfd5", "accent": "#a6b898", …},
 "previous": null, "can_restore": false}, "warnings": []}
```

```sh
lw palette regenerate --scheme vibrant
```

```sh
lw palette regenerate --intensity viva
```

```sh
lw palette restore
```

Perfil:

```sh
lw profile get --json
```

```json
{"ok": true, "action": "profile get", "data": {"profile": "minimal", "choices": ["minimal", "refined"],
 "differences": [{"setting": "hyprland animations", "minimal": "off", "refined": "on"}, …]}, "warnings": []}
```

```sh
lw profile set refined
```

Reaplicar tudo em ordem (o `SINCRONIZAR`):

```sh
lw sync
```

Atalhos: listar, checar conflitos, ver e restaurar backups.

```sh
lw shortcuts list --json
```

```sh
lw shortcuts check --json
```

```sh
lw shortcuts backups --json
```

Tela de login:

```sh
lw greeter status --json
```

```sh
lw greeter sync
```

```sh
lw greeter auto on
```

Bloqueio (o `trial` trava a tela de verdade, por isso pede `--confirm`):

```sh
lw lock status --json
```

```sh
lw lock dim 70
```

```sh
lw lock trial --confirm
```

Backups:

```sh
lw backups list --json
```

```json
{"ok": true, "action": "backups list", "data": {"backups": [{"name": "install-20261124-215626-347426",
 "kind": "files", "command": "python3 scripts/restore.py backups/install-20261124-215626-347426", …}]}, "warnings": []}
```

Diagnóstico:

```sh
lw doctor
```

```
[ OK ] Waybar rodando — 1297
[ OK ] Kitty opacity — 0.85
[ WARN ] Neovim colors (pywal.nvim) — missing; run lw sync
```

Editor que o `lw setup` instala: Neovim (o padrão) ou VSCode. Só grava a escolha em `[system] editor`; quem instala é o `lw setup`:

```sh
lw editor get --json
```

```sh
lw editor set vscode --json
```

```json
{"ok": true, "action": "editor set", "data": {"editor": "vscode", "name": "VSCode",
 "choices": [{"id": "neovim", "name": "Neovim"}, {"id": "vscode", "name": "VSCode"}], "changed": true, "backup": null}, "warnings": []}
```

Com o VSCode escolhido, o `lw editor prepare` o deixa pronto para C e C++ (o `lw setup` e o `instalar.sh` já chamam no fim da instalação; com o Neovim, não faz nada):

- instala a extensão clangd (`llvm-vs-code-extensions.vscode-clangd`, do Open VSX: o `code` do Arch não tem a cpptools da Microsoft), se ainda não estiver;
- cria a pasta `vscode/` dentro dos seus Documentos (`xdg-user-dir DOCUMENTS`, ex.: `~/Documentos/vscode`) com `hello.c`, `hello.cpp`, `compile_flags.txt` (opções do clangd) e um `.vscode/` com `settings.json` e `tasks.json`. `Ctrl+Shift+B` compila o arquivo aberto (`gcc` para `.c`, `g++` para o resto) e roda.

As configurações de C/C++ ficam só no `.vscode/` dessa pasta: as gerais do VSCode não são tocadas. Arquivo que já existe na pasta fica como está.

```sh
lw editor prepare
```

```
VSCode para C/C++: extensão clangd instalada
Pasta de exemplo do VSCode: ~/Documentos/vscode (abra com: code ~/Documentos/vscode)
```

A config do Neovim está em [config/nvim/README.md](../../config/nvim/README.md).

Quem mostra as notificações (`lw setup`, tecla `n`): o **Noctalia** (o padrão, com os toasts dele, ajustados em `config/noctalia/rice-notifications.toml`) ou o **LW**. No modo LW, o Noctalia larga o `org.freedesktop.Notifications` (`enable_daemon = false`, no `~/.config/noctalia/rice-avisos.toml`, que o comando grava) e o `gui/notifications.qml` recebe tudo: uma pilha só, logo abaixo da Waybar, com a fonte dela. Sem corpo, vira uma linha (`✓ sleep 11 · 11 s`); com corpo, um cartão `[app]  hora` / título / corpo / barra de tempo em blocos. Respeita o `expire_timeout` do app (-1 = 5 s, 0 = nunca; crítico sem tempo próprio fica até o clique) e o `replaces_id` (troca o toast em vez de empilhar). No corpo, só `<b>` e `<i>` passam; o resto do markup some. Clique: ação padrão do app; clique direito: fecha.

```sh
lw notifications set lw --json      # grava [system] notifications e aplica na sessão
lw notifications dnd toggle --json  # não perturbe (status | on | off | toggle); --notify avisa o novo estado
lw notifications get --json
```

```json
{"ok": true, "action": "notifications get", "data": {"daemon": "lw", "name": "LW",
 "choices": [{"id": "lw", "name": "LW"}, {"id": "noctalia", "name": "Noctalia"}],
 "running": true, "dnd": false, "quiet": ["discord", "steam"]}, "warnings": []}
```

O `scripts/session.py` roda `lw notifications apply` no login e a cada 15 s: no modo LW, se o daemon cair, ele volta sozinho. A tela não decide nada: cada notificação passa por `lw notifications receive`, que diz se mostra (apps de `notifications_quiet` vão só pro histórico; com não perturbe, só o crítico aparece), limpa o corpo e grava o histórico, as últimas 50, em `~/.local/share/lw/notifications.jsonl`. Para ver como ficam, `python3 scripts/avisos.py` manda um exemplo de cada tipo, tira print do canto e abre a imagem.

## Dependências

Obrigatórias (valem também para o núcleo do LW):

```sh
sudo pacman -S --needed quickshell hyprland noctalia matugen waypaper kitty fish lua python-pillow ttf-jetbrains-mono-nerd waybar
```

E as do [gato](../../extras/goocat/README.md) da borda da tela (com `cat = "off"`, nenhuma):

```sh
sudo pacman -S --needed gjs gtk4-layer-shell
```

E as do editor escolhido no `lw setup` (tecla `t`). Com Neovim, o padrão (o `git` baixa os plugins):

```sh
sudo pacman -S --needed neovim git
```

Com VSCode (o `code` do extra; o `visual-studio-code-bin` do AUR também serve):

```sh
sudo pacman -S --needed code clang gcc
```

O `clang` traz o `clangd` que a extensão usa; o `gcc` traz o `gcc` e o `g++` que compilam os exemplos.

O `waypaper` está no repositório do CachyOS; no Arch puro ele vem do AUR. O `lw setup` e o `instalar.sh` mandam para o `paru`/`yay` o que não estiver nos repositórios.

A `waybar` é obrigatória: o LW desliga a barra do Noctalia (`rice-bar.toml`), então sem ela a sessão fica sem barra.

Opcionais:

```sh
sudo pacman -S --needed wireplumber wl-clipboard mpvpaper ffmpeg
```

`wireplumber` (checagem de áudio do doctor), `wl-clipboard` (copiar em PALETA e BACKUPS), `mpvpaper` (toca o wallpaper em vídeo; a 1.9 ou mais nova tem a pausa `max`) e `ffmpeg` (quadro da paleta, miniatura e cópia 1080p dos vídeos, pela placa com `h264_nvenc` quando ele abre, senão `libx264`). O plugin de vídeo do Noctalia (`noctalia/mpvpaper`) fica desligado: o LW abre o mpvpaper ele mesmo, e os dois brigariam pelo wallpaper. O `lw bt` é do módulo [DISPOSITIVOS](../devices/README.md).

Para ver o que falta, com o comando pronto:

```sh
lw modules deps sistema
```

## Problemas comuns

**O `lw setup` não pede `quickshell` nem `noctalia`, e o doctor fala em conflito.** Você tem o `noctalia-shell` (ou o `noctalia-qs`) instalado. Ele é outro programa e usa um fork do Quickshell que conflita com o `quickshell` que o LW precisa. A troca é à mão: tire o `noctalia-shell` e instale `noctalia` e `quickshell` do repositório extra.

**Nenhuma notificação aparece.** Veja quem está com o servidor (`busctl --user status org.freedesktop.Notifications | grep Comm`: `noctalia` ou `qs`) e se bate com a escolha (`lw notifications get`). Para acertar na hora, sem esperar o `session.py`: `lw notifications apply`. Com o não perturbe ligado, só os críticos aparecem: `lw notifications dnd off`.

**Troquei o wallpaper e alguma coisa ficou com a cor velha.** Uma troca feita por fora (direto pelo Noctalia, por exemplo) pula o gancho do tema. Reaplique tudo:

```sh
lw sync
```

**Apliquei um vídeo e a tela ficou só com o quadro parado.** O mpvpaper não abriu ou caiu; o Noctalia ficou com o quadro da paleta como reserva. Veja se ele está instalado (`mpvpaper --help`) e aplique de novo. Se a tela ficou preta depois de uma sessão com vídeo, o wallpaper do Noctalia ficou desligado: `noctalia msg config-set wallpaper.enabled true` (o login e o próximo apply de imagem já fazem isso).

**Fish ou Neovim abertos antes da instalação não mudam de cor.** Abra um novo. No Neovim já aberto, `:source ~/.config/nvim/init.lua` uma vez.

**O `ATIVAR` do BLOQUEIO não libera.** Ele só libera depois de um `TESTAR BLOQUEIO` no layout atual de monitores; ligar ou tirar um monitor invalida o teste. Faça o teste de novo.

**A tela de bloqueio deu problema e não consigo entrar.** Vá para um TTY (`Ctrl+Alt+F3`), entre e rode:

```sh
lw lock-restore
```

**Gravar atalho em ATALHOS não pega a combinação com Super.** Enquanto grava, o LW entra num submapa vazio do Hyprland (`lw-record`) para a combinação chegar na janela. Se ele não estiver carregado, recarregue o Hyprland (`hyprctl reload`). Toda combinação precisa de Super. `Esc` cancela, e depois de 10 s ele cancela sozinho.

**O doctor diz "NVIDIA session environment: ainda vem do cachyos-hypr-noctalia".** Numa máquina só com NVIDIA, o `GBM_BACKEND` e o `EGL_PLATFORM` vêm hoje do `/etc/profile.d/Hyprland.sh`, que é do pacote `cachyos-hypr-noctalia` e não do LW. O instalador põe o mesmo bloco (com o mesmo teste de placa) no fim do `~/.config/uwsm/env` e guarda um backup antes. Para ver o que muda e depois aplicar:

```sh
python3 scripts/install.py
```

```sh
python3 scripts/install.py --apply
```

A linha passa a `[ OK ]` ("GBM_BACKEND vem de ~/.config/uwsm/env"). Se você já tem um `GBM_BACKEND` seu no arquivo, o instalador não mexe nele.

**A barra do Noctalia apareceu (ou a Waybar sumiu).** A barra do Noctalia fica desligada de vez pelo `~/.config/noctalia/rice-bar.toml` (`[bar.default] enabled = false`), que o instalador grava depois de validar a config inteira do Noctalia e guardar backup em `backups/install-*`. Não há barra de reserva: se a Waybar cair, o `scripts/session.py` a sobe de novo (espera 1 s, dobrando até 30 s se ela cair seguido). Ele sobe no login pelo autostart (`~/.config/autostart/rice-minimal.desktop`, que o systemd vira na unidade `app-rice\x2dminimal@autostart.service`); se ele mesmo cair, o drop-in `lw-restart.conf` o sobe de novo em 2 s. Com uma Waybar aberta na mão, ele espera ela sair e assume. Na instalação, o `install.py --apply` (e o `instalar.sh` no fim, de novo) já sobe o supervisor na sessão aberta, sem esperar o próximo login: `python3 scripts/install.py --waybar` faz só esse passo. Se a Waybar sumiu e não voltou, suba o supervisor:

```sh
systemctl --user restart 'app-rice\x2dminimal@autostart.service'
```

Para conferir a barra do Noctalia:

```sh
noctalia msg config-get bar.default.enabled
```

Se der `true`, reinstale o arquivo e recarregue:

```sh
python3 scripts/install.py --apply
```

Para ter a barra do Noctalia de volta, apague o arquivo e recarregue (`rm ~/.config/noctalia/rice-bar.toml && noctalia msg config-reload`); o instalador o põe de novo no próximo `--apply`.

**O doctor diz que um arquivo não bate com o repositório.** Alguém editou o arquivo instalado em vez do do projeto. Veja a diferença e reinstale:

```sh
python3 scripts/install.py
```

## Onde fica

- Telas: `gui/screens/` (o gancho é `SystemModule.qml`)
- Comandos: `extras/cmd_system.py`; a lógica em `extras/theme/`, `shortcuts.py`, `lockscreen.py`, `backups.py` e `doctor.py`
- Config, em `~/.config/lw/config.toml` (vale na próxima abertura do LW):

```toml
[system]
fullscreen = true     # o padrão; false abre a janela flutuante
editor = "neovim"     # o padrão; "vscode" troca as dependências do editor (lw editor set)
notifications = "noctalia"  # o padrão; "lw" põe o gui/notifications.qml no lugar (lw notifications set)
notifications_quiet = ["discord", "steam"]  # o padrão: apps que vão só pro histórico (modo LW)
wallpapers = "xdg:PICTURES/Wallpapers"  # o padrão: Wallpapers dentro da pasta de imagens (xdg-user-dir PICTURES)
video_auto_pause = "full"  # o padrão: o vídeo pausa com janela em tela cheia; "max" também com maximizada; "off" nunca
monthly_wallpaper = true  # o padrão: um wallpaper sorteado no primeiro login do mês; false desliga
cat = "on"            # o padrão: o gato abre no login; "off" não abre nem pede os pacotes dele
cat_pause = 80        # o padrão: segundos entre uma ação do gato e outra, em média
```

O `video_auto_pause` vale no próximo apply de vídeo. Uma janela lado a lado do Hyprland não conta como maximizada.

O `wallpapers` só vale quando o Waypaper ainda não tem pasta (`~/.config/waypaper/config.ini` sem `folder`): o `install.py` grava essa pasta nele e a cria se faltar. Depois, quem manda é o Waypaper.

- Notificações (modo LW): histórico em `~/.local/share/lw/notifications.jsonl`, não perturbe em `~/.local/share/lw/notifications-dnd`
- Estado: `~/.local/state/rice-minimal/theme/` (paletas, `actions.jsonl` do LOG, esquema escolhido, `monthly.json` do wallpaper do mês) e `~/.local/state/rice-minimal/gui/` (favoritos e descrições de atalhos)
- Miniaturas: `~/.cache/rice-minimal/thumbs` (pode apagar à vontade)
- Quadro estável dos vídeos para o bloqueio, o greeter e o Noctalia: `~/.local/state/rice-minimal/theme/stills/` (um PNG por vídeo e quadro escolhido; um apagado é refeito no próximo apply)
- Vídeo: `~/.cache/rice-minimal/video/` (quadros, cópias 1080p com a trava `.lock` de cada uma e o `probe`; pode apagar, é refeito) e, enquanto toca, `$XDG_RUNTIME_DIR/rice-video.json` e `rice-video.sock` (`rice-video-next.json` enquanto o desenho roda)
