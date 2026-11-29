# MÚSICA

Toca, organiza e baixa música. Quem toca é sempre o [cliamp](https://github.com/bjarneo/cliamp), um player de terminal; o LW é o controle remoto dele, com visualizador, equalizador, rádio, biblioteca e busca online.

Abre com `Super+M` ou `lw music`.

![MÚSICA: tocando agora](../../docs/prints/musica-tocando.png)

## O que faz

Entrar em MÚSICA liga o cliamp em segundo plano (sem janela) se ele estiver desligado. Fechar o LW estando em MÚSICA desliga o cliamp e guarda a sessão (fila, faixa, segundo e volume); da próxima vez, ela volta pausada no mesmo ponto. Fechar o LW de outra seção deixa a música tocando. Sem sessão salva, ele abre a pasta das músicas (`~/Músicas` por padrão).

O VOL da barra lateral é o volume do sistema, o mesmo do `Super+=`/`Super+-`. A Waybar mostra a faixa tocando; clique abre o LW em MÚSICA, clique direito pausa.

## Telas

### TOCANDO

A faixa de agora: capa (a embutida no arquivo ou uma gerada pelo título), artista e álbum, formato, barra de progresso clicável, controles e as próximas faixas. Em cima, o visualizador em 4 modos (barras, ascii, espelho, onda), que só capta o som do cliamp.

**Exemplo:** quero ver o visualizador em ASCII. Aperto `v` até chegar no modo; ele lembra da escolha. Clicar na barra pula para aquele ponto, `←`/`→` andam 5 s.

### FILA

A fila ao vivo do cliamp: tocar, reordenar, tirar e adicionar.

**Exemplo:** quero ouvir um álbum agora. Aperto `o`, escolho os arquivos (ou arrasto para a janela), e eles entram na fila. `Shift+↑` sobe a faixa uma posição por vez; `d` tira da fila (o arquivo continua no disco).

### EQUALIZADOR

As 10 bandas reais do cliamp (70 Hz a 16 kHz, ±12 dB) com a curva de resposta calculada, os presets do LW e os 16 do cliamp. O `DESLIGAR` guarda a curva e volta a ela depois.

![MÚSICA: equalizador](../../docs/prints/musica-equalizador.png)

**Exemplo:** fone com pouco grave. Clico no preset `bass` e ajusto a primeira banda: `←`/`→` escolhem a banda, `↑`/`↓` sobem e descem 1 dB, `0` zera. Para comparar com o som limpo, `b` liga e desliga o bypass.

### RÁDIO

Busca estações no radio-browser.info (só as que estão funcionando, as mais votadas primeiro) e salva as favoritas.

**Exemplo:** quero uma rádio de jazz. `/`, digito `jazz`, `Enter` toca a primeira; gostei, `a` salva em `~/.config/cliamp/radios.toml`.

### BIBLIOTECA

Todas as músicas da pasta, buscadas pelas tags e até pelas letras, agrupadas por artista ou, com `f`, pela pasta. A pasta é a primeira subpasta da pasta das músicas (em `~/Músicas/Funk/MC X/faixa.mp3`, é `Funk`), ou seja, a classificação que você já fez. Texto solto procura em tudo; `artista:`, `álbum:`, `gênero:`, `pasta:`, `ano:`, `título:` e `letra:` restringem.

**Exemplo:** quero tudo de rock dos anos 90. Busco `gênero:rock ano:199`, `A` põe todos os resultados na fila. Para uma só, `Enter` toca e `a` põe na fila.

**Exemplo:** quero ouvir a pasta `K-Pop` inteira. `f` agrupa por pasta, desço até uma música dela e `A` põe só aquela pasta na fila (agrupado por pasta, o `A` é da pasta da música selecionada, não de todos os resultados). `pasta:kpop` mostra só ela.

**Exemplo:** minhas músicas estão em outro disco. `P` (ou o botão `PASTA…`) abre o seletor de pasta; a escolhida vira a pasta das músicas (`[music] dir`, gravado com backup), a lista é relida e o cliamp passa a abrir nela da próxima vez que ligar. Downloads e organização também passam a usar a pasta nova.

### ONLINE

Busca no YouTube (pelo `yt-dlp`, sem conta) e no SoundCloud (pelo próprio cliamp), toca na hora e baixa em MP3 com capa e tags. Os downloads vão para `~/Músicas/Downloads` e depois são organizados na pasta de gênero do artista.

**Exemplo:** quero baixar uma playlist do YouTube. `/`, colo o link, `B` baixa a playlist inteira (`b` baixa só a música selecionada). O rodapé mostra `n/total` e a porcentagem; `x` cancela. Artista novo fica em Downloads: `g` abre a escolha da pasta, e dali em diante as músicas dele vão sozinhas.

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `Super+M` | qualquer lugar | abre o LW em MÚSICA (de novo, fecha e para a música) |
| `Super+Shift+Space` | qualquer lugar | tocar / pausar |
| `Super+N` / `Super+Shift+N` | qualquer lugar | próxima / anterior |
| `Alt+2` | no LW | vai para MÚSICA |
| `1`…`6` | MÚSICA | escolhe a tela |
| `espaço` | qualquer seção do LW | tocar / pausar |
| `n` / `p` | MÚSICA | próxima / anterior (`p` volta ao começo depois de 3 s) |
| `←` / `→` | MÚSICA (fora do EQUALIZADOR) | volta / avança 5 s |
| `+` (ou `=`) / `-` / `m` | MÚSICA | volume do sistema, mudo |
| `s` / `r` / `R` | MÚSICA | aleatório, repetir, rádio |
| `o` | MÚSICA | abrir arquivos |
| `v` | TOCANDO | troca o modo do visualizador |
| `Enter` / `Shift+↑↓` / `d` / `/` | FILA | toca, move, tira da fila, filtra |
| `←→` / `↑↓` / `0` / `b` / `f` | EQUALIZADOR | banda, ±1 dB, zera, bypass, flat |
| `/` / `Enter` / `a` | RÁDIO | busca, toca, salva |
| `/` / `Enter` / `a` / `A` | BIBLIOTECA | busca, toca, põe na fila, põe todos (por pasta: a pasta) |
| `f` / `P` | BIBLIOTECA | agrupa por artista ou pasta, troca a pasta das músicas |
| `/` / `Tab` / `Enter` / `a` | ONLINE | busca, troca a fonte, toca, põe como próxima |
| `b` / `B` / `x` / `g` | ONLINE | baixa a música, baixa a playlist, cancela, escolhe a pasta do artista |

## Comandos `lw`

Todos aceitam `--json`, menos o `download`, que imprime uma linha JSON por evento. `library`, `organize` e `download` aceitam `--root PASTA` para usar outra pasta.

Abrir o LW em MÚSICA:

```sh
lw music
```

As músicas da pasta, com as tags:

```sh
lw library scan --json
```

```json
{"ok": true, "action": "library scan", "data": {"root": "~/Músicas", "read": 2, "tracks": [
  {"title": "Faixa de Exemplo", "artist": "Artista Inventado", "album": "", "genre": "Rock",
   "year": "2024", "duration": 1.0, "cover": false, "lyrics": "",
   "path": "~/Músicas/Rock/Artista Inventado - Faixa de Exemplo.mp3", "folder": "Rock"}, …]}, "warnings": []}
```

Ver ou trocar a pasta das músicas (`[music] dir`). Trocar grava com backup em `~/.local/state/rice-minimal/lw/backups` e passa a pasta para o cliamp (`lw cliamp sync`); a pasta tem que existir:

```sh
lw library dir --json
lw library dir ~/Música --json
```

```json
{"ok": true, "action": "library dir", "data": {"dir": "~/Música", "exists": true, "changed": true,
 "backup": "~/.local/state/rice-minimal/lw/backups/config.toml.20261128-154908.123456789",
 "cliamp": {"dir": "~/Música", "exists": true, "changed": true, "backup": "…"}}, "warnings": []}
```

Procurar gênero, ano e capa na internet (Deezer e, no que faltar, iTunes; só artista e título são enviados) e gravar depois de conferir o plano:

```sh
lw library lookup --out plano.json
```

```sh
lw library apply --plan plano.json
```

Organizar os downloads na pasta do artista (`plan` só mostra):

```sh
lw organize plan --json
```

```json
{"ok": true, "action": "organize plan", "data": {"moves": [{"file": "~/Músicas/Downloads/x.mp3",
  "artist": "Artista Inventado", "title": "Outra", "folder": "Rock",
  "dest": "~/Músicas/Rock/Artista Inventado - Outra.mp3"}], "unknown": [], "folders": ["Rock"]}, "warnings": []}
```

```sh
lw organize apply
```

```sh
lw organize move ~/Músicas/Downloads/musica.mp3 Rock
```

Rádio:

```sh
lw radio search --tag jazz --json
```

```sh
lw radio saved --json
```

```json
{"ok": true, "action": "radio saved", "data": {"path": "~/.config/cliamp/radios.toml", "stations": []}, "warnings": []}
```

```sh
lw radio add --name "Minha Rádio" --url https://exemplo.com/stream
```

Online:

```sh
lw online status --json
```

```json
{"ok": true, "action": "online status", "data": {"ytdlp": true}, "warnings": []}
```

```sh
lw online search "nome da música" --json
```

Baixar (uma linha por evento: `start`, `item`, `progress`, `done`, `skip`, `error`, `end`):

```sh
lw download "https://www.youtube.com/watch?v=…"
```

```json
{"event": "item", "index": 1, "total": 1, …}
{"event": "progress", "percent": 42.0}
{"event": "end", "ok": true, "done": 1, "skipped": 0, "errors": 0, …}
```

```sh
lw download "https://www.youtube.com/playlist?list=…" --playlist
```

Escrever a pasta das músicas na config do cliamp (o LW faz isso sozinho ao ligar o cliamp, com backup):

```sh
lw cliamp sync
```

## Dependências

Obrigatórias:

```sh
sudo pacman -S --needed wireplumber libpulse
```

O `cliamp` não está nos repositórios. Baixe o binário da [página de releases](https://github.com/bjarneo/cliamp/releases), confira com o `checksums.txt` da mesma release e ponha em `~/.local/bin/cliamp` (com `chmod +x`). Para atualizar depois:

```sh
cliamp upgrade
```

Opcionais (sem elas só some o que está ao lado):

```sh
sudo pacman -S --needed cava ffmpeg yt-dlp playerctl zenity glib2
```

`cava` (visualizador), `ffmpeg` (BIBLIOTECA, formato da faixa, download e tags), `yt-dlp` (YouTube em ONLINE), `playerctl` (capa), `zenity` (escolher arquivos), `glib2` (o arquivo antigo vai para a lixeira ao gravar tags).

Para ver o que falta:

```sh
lw modules deps musica
```

## Problemas comuns

**Entro em MÚSICA e fica "conectando" ou aparece `LIGAR`.** O cliamp não está no caminho ou não abriu. Confira:

```sh
command -v cliamp
```

Se não aparecer nada, instale como em Dependências. Se `RICE_MUSIC_AUTOSTART=0` estiver no ambiente, o `LIGAR` é manual de propósito.

**O visualizador fica parado.** Sem o `cava` instalado ele não anda. Ele só capta o som do cliamp (outros sons do sistema não entram) e só roda enquanto toca.

**A aba ONLINE não mostra o YouTube.** Falta o `yt-dlp`:

```sh
sudo pacman -S --needed yt-dlp
```

**Música do SoundCloud toca só 30 segundos.** Faixas oficiais de grandes selos vêm como prévia (o resto pede assinatura). Uploads comuns vêm inteiros.

**Baixei uma música e ela não foi para a pasta do gênero.** O artista é novo: ele fica em `~/Músicas/Downloads` até você escolher a pasta uma vez (`g` em ONLINE). Música repetida também fica em Downloads, porque nada é sobrescrito. Cada movimento fica anotado em `~/Músicas/.organizacao-log.json`.

**Por pasta aparece "(solta na pasta)".** São as músicas que estão direto na pasta das músicas, fora de qualquer subpasta. Mova para a subpasta certa e `RELER`.

**Fechei o LW e a música parou.** É o comportamento de fechar estando em MÚSICA. Para esconder sem parar, `Ctrl+J`; ou feche de outra seção.

**Mudei a pasta das músicas e o cliamp abre a antiga.** A pasta vem só de `[music] dir` no `~/.config/lw/config.toml`. Pelo `P` da BIBLIOTECA (ou `lw library dir PASTA`) o cliamp já é avisado; se o cliamp estava ligado, a pasta nova vale quando ele ligar de novo (feche o LW em MÚSICA e abra). Se mudou o arquivo à mão:

```sh
lw cliamp sync
```

## Onde fica

- Telas: `gui/player/` (o gancho é `MusicModule.qml`); `gui/Music.qml` fala com o cliamp, `gui/Spectrum.qml` com o cava e `gui/Downloads.qml` cuida da fila de downloads
- Comandos: `extras/cmd_music.py`; a lógica em `extras/library.py`, `organize.py`, `radio.py`, `ytdl.py` e `cliamp.py`
- Config, em `~/.config/lw/config.toml`:

```toml
[music]
dir = "xdg:MUSIC"    # o padrão: a pasta de músicas do sistema (xdg-user-dir MUSIC, ~/Músicas em português)
```

- Estado: `~/.local/state/rice-minimal/gui/music-session.json` (sessão), `~/.cache/rice-minimal/music-library.json` (cache das tags), `~/.local/share/lw/yt-dlp-archive.txt` (já baixados)
