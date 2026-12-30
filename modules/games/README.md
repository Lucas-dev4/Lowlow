# JOGOS

Biblioteca, backlog e tempo de jogo num lugar só: Steam, jogos de Windows (Wine ou Proton-GE), downloads do Hydra e emuladores, com horas contadas por sessão e recomendações do que jogar.

Abre com `Super+G` ou `lw games`.

![JOGOS: biblioteca](../../docs/prints/jogos-biblioteca.png)

## O que faz

Ao entrar em JOGOS, o LW procura jogos em segundo plano: Steam (todas as bibliotecas, com capas e horas), Hydra, ROMs (uma subpasta por console) e o que você adicionou à mão. A procura só acrescenta e atualiza; status, horas e notas nunca mudam, e jogo que some fica marcado como sumido.

Lançar um jogo pelo LW abre uma sessão: um vigia separado conta o tempo enquanto o jogo roda, mesmo com o LW fechado, e fecha a sessão quando o jogo fecha. Uma sessão por vez. A Waybar mostra o jogo e o tempo (`● 0:12 título`).

Os dados ficam em `~/.local/share/lw/games.json`, e só o `extras/games.py` escreve nele (com trava e escrita atômica).

## Telas

### BIBLIOTECA

A grade de capas com filtros (todos, jogando, quero jogar, zerado, largado, `★` favoritos, `2P` a dois), busca, o último jogado em destaque com `▶ JOGAR` e os números do topo (horas, zerados). Abrir um jogo mostra a ficha: horas, sessões, notas, como ele roda (Proton-GE, gamescope, mangohud, gamemode) e os dados do IGDB.

**Exemplo:** baixei um jogo pelo Hydra. Aperto `i` (INSTALAR): ele aparece em "prontos para jogar", `Enter` escolhe o executável certo e o jogo entra com prefixo próprio e Proton-GE ligado. Se for um instalador (`setup.exe`), o mesmo `Enter` roda a instalação num prefixo novo e depois pergunta qual `.exe` é o jogo.

**Editar:** `e` na ficha (ou `EDITAR`) corrige o nome e a capa. Nome novo busca capa e dados no IGDB de novo; a capa também pode ser uma imagem do PC (JPG, PNG ou WebP), e a que você escolher a procura não troca. `CAPA: DO IGDB` desfaz.

**Escolhe pra mim:** `e` (ou `Select` no controle), aqui e no BACKLOG. Você diz quanto tempo tem (até 1 hora, uma noite, sem pressa) e o LW sorteia um jogo de "quero jogar" ou "jogando" e diz o motivo. Pesam o que falta para zerar, quanto costumam durar as suas sessões nele e os favoritos. Não gostou? `e` (ou `X`) pede outro. Mudar o tempo volta à pergunta: só `Enter` (ou `A`) sorteia.

**A dois:** `2P` na capa marca os jogos de jogar em dupla no mesmo PC. O LW pergunta ao IGDB; quando ele não sabe ou erra, `d` (ou `L1` na ficha) corrige, e a sua marca vale para sempre. No "Escolhe pra mim", `↑↓` troca para "a dois": sorteia só esses, até os já zerados.

**Saves:** `b` na ficha (ou `Select` no controle). Na primeira vez, o LW sugere a pasta do save e você confirma; daí em diante, copia sozinho quando o jogo fecha, se algo mudou, mesmo com o LW fechado. Tudo fica numa pasta só:

```
~/Jogos/Saves/
└── Cavernas de Sal/
    ├── onde-fica.txt         a pasta original e como recuperar à mão
    ├── 2026-12-22 21h40/     os arquivos do save, sem zip
    └── 2026-12-23 19h05/
```

`Enter` duas vezes volta o save para uma cópia (com o jogo fechado; o atual é copiado antes, então dá para desfazer). Ficam as 10 últimas de cada jogo; o que você puser ali à mão nunca é apagado. Jogos da Steam ficam de fora. As cópias ficam no mesmo disco: para proteger do disco, aponte `saves_dir` para outro.

### BACKLOG

Quatro colunas: quero jogar, jogando, zerado e largado. A ordem dentro de cada coluna é a prioridade.

![JOGOS: backlog](../../docs/prints/jogos-backlog.png)

**Exemplo:** terminei um jogo. Seleciono ele e aperto `Shift+→` até "zerado"; a data fica gravada. Quero jogar outro logo em seguida? `Shift+↑` sobe ele no topo de "quero jogar". Arrastar com o mouse também funciona.

### DESEMPENHO

Horas jogadas, zerados, 100%, sessões, horas no mês e média por semana; as últimas 8 semanas em barras; os mais jogados; zerados e 100% com data. Embaixo, recomendações: do seu backlog (os dos gêneros em que você mais joga, os mais curtos primeiro) e de fora (jogos parecidos, pelo IGDB, com o motivo e um aviso se talvez não rodem no seu PC).

![JOGOS: desempenho](../../docs/prints/jogos-desempenho.png)

**Exemplo:** quero saber o que jogar agora. Olho "próximo do backlog". Uma sugestão de fora que já joguei? Passo o mouse e clico em `✓ joguei`; uma que não quero, `✕ não quero`. Clicar na sugestão abre a página dela no IGDB.

### EMULADORES

Ajustes rápidos de PCSX2, Dolphin, PPSSPP, RetroArch, Ryujinx, shadPS4 e Azahar, gravados na configuração de cada um (com backup): resolução, tela cheia, vsync e FPS na tela. O painel CONTROLE mostra o controle conectado, a bateria e se ele tem mapeamento.

**Exemplo:** meu controle genérico não funciona nos jogos. Aperto `t` para ver se os botões chegam; se chegam, `m` mapeia passo a passo (aperte o botão pedido, `s` pula, `Esc` cancela) e grava em `~/.local/share/lw/controllers.txt`. Vale a partir do próximo jogo.

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `Super+G` | qualquer lugar | abre o LW em JOGOS (de novo, fecha; a sessão de jogo nunca para) |
| `Alt+3` | no LW | vai para JOGOS |
| `1`…`4` | JOGOS | escolhe a tela |
| setas / `Enter` | BIBLIOTECA | anda, abre a ficha |
| `Tab` / `/` | BIBLIOTECA | troca o filtro, busca |
| `i` / `a` / `r` | BIBLIOTECA | instalar, adicionar à mão, procurar de novo |
| `e` | BIBLIOTECA, BACKLOG | escolhe pra mim; de novo, pede outro |
| `d` | BIBLIOTECA, ficha | marca ou desmarca a dois |
| `f` | BIBLIOTECA, ficha | põe ou tira dos favoritos |
| `e` (na ficha) | BIBLIOTECA | edita o nome e a capa (`Enter` grava, `Esc` cancela) |
| `b` (na ficha) | BIBLIOTECA | saves: `Enter` restaura, `c` copia agora, `p` troca a pasta |
| `Enter` (na ficha) | BIBLIOTECA | joga |
| setas / `Enter` | BACKLOG | anda, abre a ficha |
| `Shift+←→` / `Shift+↑↓` | BACKLOG | muda de coluna, muda a prioridade |
| clique / passar o mouse | DESEMPENHO | abre no IGDB; `✓ joguei` / `✕ não quero` |
| `↑↓` / `←→` | EMULADORES | emulador, resolução |
| `f` / `v` / `p` | EMULADORES | tela cheia, vsync, FPS na tela |
| `c` / `t` / `m` | EMULADORES | controle como player 1, testar, mapear |

## Controle

Com um controle ligado, dá para andar em JOGOS sem teclado. O rodapé troca as dicas para as do controle no primeiro botão, e volta às do teclado na primeira tecla.

| Botão | Onde | Faz |
|---|---|---|
| direcional / analógico esquerdo | todas, menos DESEMPENHO | anda (segurar repete); em EMULADORES, `←→` muda a resolução |
| `A` | BIBLIOTECA, BACKLOG | abre a ficha; na ficha, joga |
| `B` | ficha, INSTALAR | volta; na tela não faz nada (não fecha o LW) |
| `X` | BIBLIOTECA / ficha | troca o filtro / troca o status |
| `Y` | BIBLIOTECA, ficha | põe ou tira dos favoritos |
| `Y` + direção | BACKLOG | muda de coluna, muda a prioridade |
| `L1` / `R1` | JOGOS | troca de tela |
| `L1` | ficha | marca ou desmarca a dois |
| `Select` | ficha | saves: `A` restaura, `X` copia agora, `Y` troca a pasta, `B` volta |
| `Select` | BIBLIOTECA, BACKLOG | escolhe pra mim (`←→` tempo, `↑↓` só eu ou a dois, `A` joga, `X` outro, `B` fecha) |
| `Start` | BIBLIOTECA, BACKLOG | joga direto o selecionado |

Se o controle informa a carga ao Linux, ela aparece na barra lateral, e o rodapé avisa em 20% e de novo em 10% (com o LW aberto em JOGOS e sem jogo rodando). Muitos controles com receptor USB não informam: aí não aparece nada.

O menu só ouve o controle com o LW em foco, na seção JOGOS e sem jogo aberto. Buscar, adicionar à mão e trocar de seção continuam no teclado. Controle genérico precisa do mapeamento de EMULADORES (`m`).

## Comandos `lw`

Todos aceitam `--json`, menos o `emu pad-watch` e o `emu pad-nav`, que imprimem uma linha JSON por evento.

Abrir o LW em JOGOS:

```sh
lw games
```

Procurar jogos em todas as fontes:

```sh
lw game scan --json
```

A biblioteca:

```sh
lw game list --json
```

```json
{"ok": true, "action": "game list", "data": {"games": [{"id": "wine:exemplo0", "title": "Cavernas de Sal",
  "source": "wine", "status": "playing", "hours": 31.5, "est_hours": 50, "fav": true,
  "sessions": [{"start": 1795637473, "end": 1795642873}, …], …}, …]}, "warnings": []}
```

Sortear um jogo para o tempo que você tem (`short`, `evening` ou `any`; `--not` pula os que já saíram, `--duo` só os de jogar a dois):

```sh
lw game pick --time evening --json
```

```json
{"ok": true, "action": "game pick", "data": {"id": "wine:exemplo0", "title": "Cavernas de Sal",
  "why": ["pela média, faltam 3 h para zerar: talvez dê hoje"], "time": "evening", "duo": false, "pool": 7, "again": false}, "warnings": []}
```

Os saves de um jogo: ver as cópias, achar a pasta, confirmar a pasta, copiar agora e restaurar:

```sh
lw game saves ID --json
```

```sh
lw game saves-find ID --json
```

```sh
lw game saves-set ID ~/.local/share/meujogo/save
```

```sh
lw game saves-copy ID
```

```sh
lw game saves-restore ID "2026-12-22 21h40"
```

Favoritar pela linha de comando:

```sh
lw game set ID fav=true
```

O que está rodando agora:

```sh
lw game running --json
```

```json
{"ok": true, "action": "game running", "data": {"running": []}, "warnings": []}
```

Adicionar um jogo de Windows à mão:

```sh
lw game add --exe ~/Games/jogo/jogo.exe --title "Nome do Jogo"
```

Mudar um campo (status, notas, prefixo, id da Steam para as correções do Proton, id do IGDB):

```sh
lw game set ID status=done
```

```sh
lw game set ID steam_appid=123456
```

Corrigir o nome (busca capa e dados de novo) ou a capa:

```sh
lw game edit ID --title "Nome certo"
```

```sh
lw game edit ID --cover ~/Imagens/capa.png
```

```sh
lw game edit ID --find-cover
```

Lançar e parar:

```sh
lw game launch ID
```

```sh
lw game stop ID
```

Instaladores de Windows nas pastas de download, e instalar um:

```sh
lw game installers --json
```

```sh
lw game install ~/Downloads/setup.exe --name "Nome do Jogo"
```

O que dá para usar no lançamento:

```sh
lw game tools --json
```

```json
{"ok": true, "action": "game tools", "data": {"gamemode": true, "mangohud": true, "proton": true, "gamescope": true}, "warnings": []}
```

Capas, tempo para zerar e jogos parecidos pelo IGDB (precisa da chave, veja Problemas comuns):

```sh
lw game meta --json
```

O seu hardware e os jogos da lista contra ele:

```sh
lw compat scan --json
```

```json
{"ok": true, "action": "compat scan", "data": {"cpu": "Intel(R) Core(TM) i5-10400F CPU @ 2.90GHz", "threads": 12,
  "ram_gb": 23.3, "gpu": "NVIDIA Corporation TU106 [GeForce GTX 1650]", "vram_gb": 4.0,
  "disk": {"free_gb": 11.7, "source": "home", …}}, "warnings": []}
```

```sh
lw compat check --json
```

Emuladores e controle:

```sh
lw emu list --json
```

```json
{"ok": true, "action": "emu list", "data": {"emulators": [{"id": "pcsx2", "name": "PCSX2", "system": "PS2",
  "installed": false, "has_config": false, "settings": [{"key": "res", "label": "resolução", "value": 1, …}, …]}, …]}, "warnings": []}
```

```sh
lw emu set pcsx2 res 3
```

```sh
lw emu pads --json
```

Os botões do controle pelo nome, como o menu os recebe (`Ctrl+C` sai):

```sh
lw emu pad-nav
```

```json
{"pad": "GameSir Nova Lite"}
{"k": "down", "v": 1}
{"k": "down", "v": 0}
```

## Dependências

Nenhuma é obrigatória: sem elas a biblioteca abre, e só some o que está ao lado.

```sh
sudo pacman -S --needed wine umu-launcher steam gamemode mangohud gamescope retroarch dolphin-emu ppsspp ryujinx pciutils zenity
```

`wine` (instalar e rodar sem Proton), `umu-launcher` (Proton-GE), `steam`, `gamemode`/`mangohud`/`gamescope` (opções da ficha), `retroarch` (NES a PS1), `dolphin-emu` (GameCube e Wii), `ppsspp` (PSP), `ryujinx` (Switch), `pciutils` (placa de vídeo no `lw compat`), `zenity` (escolher arquivos).

Para jogos de 32 bits com mangohud e gamemode:

```sh
sudo pacman -S --needed lib32-mangohud lib32-gamemode
```

O `ryujinx` está no repositório do CachyOS; no Arch puro ele vem do AUR. PCSX2, Azahar e shadPS4 entram como AppImage em `~/Jogos/Emuladores` (o mais novo de cada).

Para ver o que falta:

```sh
lw modules deps jogos
```

## Problemas comuns

**Meu controle não funciona no jogo.** O jogo só enxerga como controle de Xbox o que o SDL reconhece. Controle genérico no modo HID precisa de um mapeamento: EMULADORES → `m`. Se o controle tiver modo XInput/PC, ligar esse modo também resolve.

**O jogo da Steam continua contando tempo depois de fechar.** A sessão de um jogo da Steam vive enquanto o processo que a Steam põe na frente dele existir. Se o Proton demorar para sair, esse tempo conta. O LW lança a Steam sem a marca da sessão para a Steam não ficar presa nela.

**Um jogo com Proton perdeu o save que estava em `~/Documentos`.** O Proton usa o usuário `steamuser` dentro do prefixo. Aponte a pasta de documentos dele para a sua (troque `PREFIXO` pelo prefixo do jogo):

```sh
ln -s ~/Documentos PREFIXO/drive_c/users/steamuser/Documents
```

(Se a pasta `Documents` já existir lá, mova o conteúdo antes.)

**O jogo de Windows precisa de correções específicas.** Diga ao LW o id da Steam do jogo; o umu aplica as correções conhecidas dele:

```sh
lw game set ID steam_appid=123456
```

**A capa ou as informações do IGDB vieram de outro jogo.** Corrija o id e consulte de novo:

```sh
lw game set ID igdb_id=1234
```

```sh
lw game meta ID
```

**DESEMPENHO não mostra jogos parecidos.** Falta a chave do IGDB (gratuita, da Twitch). Crie `~/.config/lw/igdb.json` com `client_id` e `client_secret` e proteja o arquivo:

```sh
chmod 600 ~/.config/lw/igdb.json
```

**Uma instalação ficou como "falhou".** O processo do instalador sumiu (reboot ou encerrado). O log está em `~/Games/<nome>/lw-install.log`. `d` em INSTALAR apaga só o registro; o prefixo continua lá.

**Uma ROM `.iso` abre no emulador errado.** A extensão não diz o console. Ponha a ROM na subpasta do console certo em `~/Jogos/ROMs/` (`ps2`, `psp`, `gamecube`, `wii`…).

## Onde fica

- Telas: `gui/arcade/` (o gancho é `GamesModule.qml`); `gui/Games.qml` guarda a biblioteca na janela
- Comandos: `extras/cmd_games.py`; a lógica em `extras/games.py`, `compat.py`, `emulators.py`, `picker.py` e `saves.py`
- Config, em `~/.config/lw/config.toml` (estes são os padrões):

```toml
[games]
rom_dirs = ["~/ROMs", "~/Jogos/ROMs"]          # uma subpasta por console (ps2, snes…)
ready_dirs = ["~/Downloads/hydra_Jogos"]       # jogos que vêm prontos
emulator_dirs = ["~/Jogos/Emuladores"]         # AppImages
download_dirs = ["~/Downloads"]                # onde procurar instaladores
prefix_dir = "~/Games"                         # prefixos do Wine que o LW cria
saves_dir = "~/Jogos/Saves"                    # backups dos saves, uma pasta por jogo
saves_keep = 10                                # cópias por jogo
retroarch = "retroarch"
cores_dir = "/usr/lib/libretro"
emulators = {}                                 # comando por extensão: ".xyz" = "emu {rom}"
compat_list = "~/.config/lw/games-list.json"  # jogos já jogados e a lista de desafios (sem ele: o exemplo vazio extras/games-list.json)
```

- Dados: `~/.local/share/lw/` (`games.json`, `covers/`, `controllers.txt`, `last-launch.log`); chave do IGDB em `~/.config/lw/igdb.json`; backups dos emuladores em `~/.local/state/rice-minimal/emulators/`
- BIOS e saves são de cada emulador: o LW não mexe neles.
