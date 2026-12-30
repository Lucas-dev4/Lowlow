# Tema que segue o wallpaper

Troca o wallpaper e todo o resto acompanha: LW, Kitty, Fish, Neovim, Waybar, Yazi, cliamp, fzf, bat, Hyprland (bordas), tela de bloqueio e tela de login. As cores saem do Matugen, uma vez por troca, e são publicadas de uma vez só.

## Como gerar as cores

O Matugen usado é o do CachyOS (4.2.0). O comando que o tema roda, para conferir à mão:

```sh
matugen image IMAGEM --config extras/theme/matugen.toml --dry-run --json hex --mode dark --type ESQUEMA --source-color-index 0 --quiet
```

O `ESQUEMA` fica guardado em `~/.local/state/rice-minimal/theme/scheme`. O padrão é `scheme-neutral`; também tem `scheme-tonal-spot`, `scheme-vibrant` e `scheme-expressive`. Para trocar (as próximas trocas de wallpaper mantêm a escolha):

```sh
lw palette regenerate --scheme vibrant
```

### Intensidade das cores

Depois do Matugen, a saturação das cores é limitada. A **intensidade** decide o limite: `discreta` (0,23, o visual antigo), `media` (0,45, o padrão) ou `viva` (0,70). Ela fica guardada em `~/.local/state/rice-minimal/theme/intensity`, como o esquema, e vale para as próximas trocas:

```sh
lw palette regenerate --intensity viva
```

Na tela PALETTE, os chips ficam em INTENSIDADE, embaixo do esquema. Com `scheme-neutral` o Matugen já entrega cores quase cinza e a intensidade muda pouco; ela aparece de verdade com `vibrant` ou `expressive`. O texto do terminal e da Waybar continua com contraste de 4,5:1 em qualquer intensidade.

Restaurar uma paleta restaura o esquema e a intensidade dela junto (as paletas de antes da intensidade voltam como `discreta`).

O TOML do Matugen tem os templates vazios: ele nunca aplica wallpaper, nunca roda ganchos seus e nunca sobrescreve temas globais de outros programas. As cores escuras neutras dele são dessaturadas mais um pouco; as cores ANSI mantêm diferenças discretas. O contraste básico entre texto e fundo do terminal é conferido; com transparência, o contraste real depende da imagem atrás da janela.

## O caminho de uma troca

Waypaper (janela), `wallpapers` ou o LW → a escolha é gravada no Waypaper → gancho comum `theme.py wallpaper` → o Noctalia aplica a imagem → o Matugen tira as cores uma vez → os arquivos gerados são validados → um link simbólico atômico publica a geração nova → os programas abertos são atualizados → o tema vai para a tela de login (só se a paleta mudou; se isso falhar, a troca de wallpaper não falha).

O gancho pega uma trava exclusiva (`flock`) que cobre aplicar, gerar e recarregar. Ele lê a última escolha do Waypaper depois de pegar a trava, então eventos repetidos na fila reaproveitam a paleta pela impressão digital (caminho real da imagem, tamanho, data de modificação, esquema, intensidade, destaque escolhido e versão do algoritmo). Não tem polling, vigia nem serviço novo rodando.

Numa troca de verdade, antes, abre o `gui/reveal`: uma camada por cima da tela (cliques passam, sem teclado) que desenha a imagem nova em uns 5 s (no máximo 9 s). Num papel escuro com grão:

1. um rascunho claro e tremido aparece e depois some;
2. 8 canetas passam a tinta ao mesmo tempo, finas nas pontas e grossas no meio, com a ponta luminosa;
3. entra a hachura nas áreas escuras;
4. a cor entra como mancha d'água: primeiro a imagem em 6 cores, depois a imagem real;
5. um zoom lento termina em 1 e a vinheta some; a camada some por cima do wallpaper, que já é a mesma imagem.

O gancho espera até 1,5 s pela cobertura antes de trocar a imagem por baixo. Escolher de novo a imagem atual não anima nem pede a imagem de novo ao Noctalia (que repetiria a transição dele). Se o Noctalia não responder em 2 s, a animação não roda, mas a troca acontece. Imagem (PNG, JPG, WebP, BMP, GIF parado, TIFF) e vídeo (MP4, WebM, MKV, MOV, GIF animado) são aceitos; o resto é recusado antes de a tela mudar, com erro claro. O vídeo tem uma seção própria, abaixo. Para desligar a animação:

```sh
touch ~/.local/state/rice-minimal/theme/reveal-off
```

Uma falha na animação nunca faz falhar a troca. Se os traços não puderem ser calculados, a camada abre mesmo assim, só com a cor (uns 2,5 s). Sem GPU, mostra a imagem e some.

Os traços saem do `extras/theme/drawing.py`, calculados antes de a camada abrir. Ele pega as bordas da imagem cortada como o Noctalia corta, em 640 px, e as transforma em até 2600 traços divididos em 8 canetas. Também gera a hachura das áreas escuras, a imagem em 6 cores (`flat.png`) e uma máscara de ruído (`mask.png`), que decide por onde a mancha de cor entra. Tudo fica em `~/.cache/rice-minimal/drawing/<hash>/`. O hash usa o caminho real, o tamanho e a data da imagem, mais o tamanho do monitor e a versão do algoritmo. A pasta aparece inteira de uma vez. A primeira troca para uma imagem nova leva até ~0,5 s a mais por causa do cálculo; as seguintes vêm do cache. Para calcular à mão:

```sh
lw wallpaper drawing IMAGEM --json
```

A camada é o `gui/reveal/shell.qml`, com as fases, as cores e os tempos. O desenho aos poucos fica no `gui/reveal/drawing.js`: cada quadro pinta só o pedaço novo de cada traço.

## Wallpaper em vídeo

O Noctalia não mostra vídeo. Quem toca é o **mpvpaper**, que o LW abre ele mesmo (`extras/theme/video.py`); o plugin `noctalia/mpvpaper` fica desligado. O plugin tira o wallpaper do Noctalia com uma função interna dos plugins; por fora, o equivalente é a chave global `wallpaper.enabled`:

```sh
noctalia msg config-set wallpaper.enabled false
```

**Quadro da paleta.** Cada vídeo tem um quadro (o meio, no `auto`, ou o segundo escolhido com `lw wallpaper frame VIDEO --at SEGUNDOS`), guardado em `frames.json` como o destaque. O ffmpeg tira o quadro em PNG, já reduzido para a altura do monitor (como a cópia leve), em `~/.cache/rice-minimal/video/frames/`. Paleta, destaque, prévia, desenho e miniatura saem dele, e a impressão digital da paleta inclui o segundo.

**Cópia leve.** Quando o vídeo é mais alto que o monitor (os 4K num monitor 1080p), o mpvpaper toca uma cópia H.264 sem áudio (`-an`, `scale=-2:ALTURA`), feita uma vez em `~/.cache/rice-minimal/video/<hash>.mp4`. Ela sai pela placa (`h264_nvenc -preset p5 -cq 21`) quando o `ffmpeg -encoders` lista o NVENC; se ele não abrir (driver fora de sincronia, sem placa NVIDIA), sai pelo processador (`libx264 -preset veryfast -crf 20`). **Ninguém espera a cópia:** ela roda num processo solto com prioridade baixa (`nice -n 19 ionice -c 3`, `video.py copy`), começa na prévia (`lw wallpaper preview` de um vídeo) ou no apply, e uma trava (`<hash>.mp4.lock`) impede duas cópias do mesmo vídeo. Enquanto ela não fica pronta, o mpvpaper toca o original, decodificado pela placa (`hwdec=auto`); a cópia vale da próxima vez que o vídeo abrir.

Medido com cache vazio num monitor 1080p (o NVENC listado, mas sem abrir aqui; cópia pelo libx264):

| vídeo 4K | antes: até o desenho começar | agora: até o desenho começar | cópia pronta (solta) |
|---|---|---|---|
| silksong-grove (18 s) | 5,2 s | 0,4 s | 5,9 s |
| talia-yang (20 s) | 8,4 s | 0,5 s | 9,1 s |

**O apply de um vídeo**, sob a mesma trava:

1. sem o mpvpaper instalado, recusa antes de a tela mudar;
2. o quadro fica pronto (menos de 1 s; do cache, depois da primeira vez) e a cópia leve começa solta, se falta;
3. a camada do desenho abre, desenhando o quadro;
4. com a tela coberta, o Noctalia recebe o quadro como wallpaper (a reserva, se o mpvpaper cair); um vídeo anterior fecha e o Noctalia volta a desenhar;
5. a paleta é gerada e o greeter recebe o quadro (com o wallpaper do Noctalia desligado, o greeter-sync não manda imagem). O bloqueio também: o `lockscreen.toml` da geração aponta para o quadro;
6. o gancho marca o vídeo em `$XDG_RUNTIME_DIR/rice-video-next.json` e um ajudante solto (`theme.py video-play --after PID`) espera o processo da camada sair (no máximo 10 s). Aí, com a trava, ele abre o mpvpaper **pausado no quadro** (`pause=yes start=S`, socket do mpv em `$XDG_RUNTIME_DIR/rice-video.sock`) com a cópia se ela ficou pronta, senão com o original; desliga o wallpaper do Noctalia (`wallpaper.enabled false`: o mpvpaper aparece no mesmo quadro, sem salto) e tira a pausa pelo socket. Se outro wallpaper foi aplicado antes de a camada sumir, a marca mudou e o ajudante não abre nada. Sem camada (reveal-off, sem GPU), isso tudo acontece na hora.

O que está tocando fica em `$XDG_RUNTIME_DIR/rice-video.json` (vídeo, quadro, arquivo tocado, pid). `current_wallpaper()` e `on_screen()` respondem pelo vídeo quando o mpvpaper está vivo. Aplicar de novo o vídeo que já toca não anima; só gera a paleta outra vez se o quadro mudou.

**Quadro estável.** O Noctalia, o greeter e o bloqueio guardam o caminho da imagem, então o quadro que eles recebem é uma cópia do PNG do cache em `STATE/stills/` (`still_image()`). A paleta de um vídeo leva esse caminho em `still`, e `publish()` o acrescenta a uma paleta antiga que não o tenha. Depois de gerar a paleta, todo apply chama `sync_lock()`: se a paleta veio do cache ou ficou a anterior (o gerador falhou) e o bloqueio ainda aponta outro wallpaper, as mesmas cores são publicadas de novo com o wallpaper novo.

**Voltar para uma imagem:** com a camada cobrindo, o Noctalia recebe a imagem, volta a desenhar (`wallpaper.enabled true`) e o mpvpaper fecha.

**Login e SYNC ALL:** com um vídeo escolhido no Waypaper, ele abre já tocando. Com uma imagem, o login religa o wallpaper do Noctalia se uma sessão com vídeo o deixou desligado.

**Pausa automática:** `--auto-pause --auto-mode FULL` por padrão (pausa com janela em tela cheia). Escolha em `~/.config/lw/config.toml`; vale no próximo apply de vídeo:

```toml
[system]
video_auto_pause = "full"   # "max": também com janela maximizada; "off": nunca pausa
```

Com o mpvpaper 1.8 (sem `--auto-mode`), só existe o `--auto-pause`, que é a tela cheia. Uma janela lado a lado do Hyprland não conta como maximizada.

Para conferir à mão o que o mpvpaper recebe (o LW monta este comando):

```sh
mpvpaper --auto-pause --auto-mode FULL -o "no-audio loop-file=inf panscan=1.0 hwdec=auto hr-seek=yes start=9.000 pause=no" '*' VIDEO
```

## Onde fica o estado

Em `~/.local/state/rice-minimal/theme/`:

- `current` e `previous`: links para pastas de paleta que não mudam depois de criadas.
- Cada pasta tem `palette.json`, `colors.css`, `kitty.conf`, `hyprland.lua`, `colors.fish` e `nvim.lua`.
- `status.json`: o último resultado do gancho e os erros do gerador, se tiver.
- `scheme`, `intensity` e `accents.json`: o esquema, a intensidade e o destaque escolhido por wallpaper.
- `frames.json`: o segundo do quadro da paleta escolhido por vídeo (sem entrada é o meio).
- `generation.lock`: a trava (o sistema solta quando o processo acaba).
- `actions.jsonl`: cada passo de cada troca, mostrado no `LOG` do LW.

Se a geração falhar, a última paleta boa continua. Na primeira vez, ou com o cache faltando ou corrompido, vale uma paleta de emergência fixa. As gerações antigas ficam guardadas para recuperação; não apague.

## Como cada programa recebe as cores

| Programa | Como | Quando atualiza |
| --- | --- | --- |
| Waybar | o CSS importa as cores geradas; fundos transparentes | `SIGUSR2` recarrega a barra aberta |
| Kitty | um include só de cores no fim da config | `SIGUSR1` recarrega os Kitty abertos |
| Hyprland | um include com as cores das bordas | `hyprctl eval` aplica só as bordas |
| Fish | um ajudante pequeno em `conf.d`; o prompt continua o mesmo | no próximo prompt |
| Neovim | um include Lua pequeno, sem plugin novo | ao voltar o foco, trocar de buffer ou `:RiceTheme` |
| LW | `~/.config/noctalia/palettes/RiceMinimal.json`, trocado de forma atômica | na hora |

A opacidade do Kitty (`background_opacity 0.85`), o padding e o resto das opções ficam como estão. O Hyprland fica sem blur, sombra, canto arredondado e animação (no perfil Minimal), com bordas de 1 px.

Fish e Neovim que já estavam abertos antes da instalação precisam carregar a config uma vez: no Fish, `source ~/.config/fish/config.fish`; no Neovim, `:source ~/.config/nvim/init.lua`. Os novos já abrem certos. Nada injeta comando num terminal ou editor aberto.

### Terminal mais vivo

O texto do terminal é a exceção à paleta discreta: as cores ANSI do Kitty, o realce do Fish e o `LS_COLORS`/`EZA_COLORS` mantêm o tom de cada cor mas sobem a saturação, e a luminosidade só até onde um contraste de 4,5:1 precisa. Tons perto do vermelho são desviados para um comando nunca parecer erro, e o destaque fica mais suave quanto menos colorida for a imagem: saturação 0,30 até 5% de pixels coloridos, 0,70 a partir de 20%, numa curva contínua entre os dois (uma foto quase cinza dá um cáqui apagado, não um laranja vivo). As barras e o Noctalia continuam discretos.

### Destaque escolhível

O destaque (terminal, LW, Waybar, Noctalia) vem de um tom da imagem, não da escolha do Matugen. No **auto** (o padrão), quando a imagem tem pelo menos 1% de pixels vivos e claros, é o tom deles, o que chama atenção (o quimono verde num fundo marrom, as luzes douradas). Senão, é o tom com mais área colorida. Um vivo no vermelho vira laranja, como qualquer destaque perto do vermelho. A prévia oferece até 4 tons candidatos, o do auto primeiro:

- `grupo`: os maiores grupos de cor por área;
- `vivo`: o tom dos pixels vivos **e** claros ao mesmo tempo (as luzes, o que salta aos olhos), com o tom médio desses pixels pesado pelo brilho. Aparece sempre que estiver a 12° ou mais do grupo maior (luzes douradas num fundo laranja);
- `suave`: uma segunda passada só com a saturação baixa (12% a 25%), que pega cores apagadas de uma foto quase cinza, como um jeans azul.

Fora o vivo, cada candidato fica a pelo menos 40° de todos os outros.

Na tela WALLPAPERS, os chips em DESTAQUE, no painel da prévia, escolhem entre `auto` e os candidatos; cada um mostra a cor que o terminal receberia. A escolha fica guardada por wallpaper em `~/.local/state/rice-minimal/theme/accents.json` e vale no próximo apply (escolher para a imagem que já está na tela e aplicar de novo regenera sem animar). Pelo terminal:

```sh
lw wallpaper preview IMAGEM --json
```

```sh
lw wallpaper accent IMAGEM --hue 73
```

```sh
lw wallpaper accent IMAGEM --hue auto
```

### Waybar legível em qualquer wallpaper

O texto da Waybar é escolhido a partir de uma amostra da faixa de cima da imagem (supondo a imagem centralizada cobrindo a tela). Cada módulo tem a sua cor e mantém o seu tom (CPU verde, RAM amarelo, VOL ciano, relógio e área de trabalho ativa no destaque do terminal), escurecido ou clareado só até onde a faixa do wallpaper atrás dele precisa para 4,5:1. Onde nenhuma cor dá conta, um halo leve liga só naquele módulo. Os separadores ficam com 40% de opacidade. O `palette.json` guarda o contraste medido de cada módulo.

É uma estimativa para o layout de hoje (13 px, monitor em foco): imagens muito misturadas, outra escala ou vários monitores podem baixar o contraste num ponto. Depois de mudar a geometria do monitor, gere de novo:

```sh
lw palette regenerate
```

### O que fica de fora

O Noctalia continua dono do próprio visual, das notificações, do lançador e dos templates que ele já tinha. GTK, Qt e btop seguem os templates do Noctalia. Firefox, VS Code e jogos não são sincronizados. O atalho do painel de wallpaper do Noctalia saiu porque passava por fora do gancho; uma troca feita direto pelo Noctalia ainda passa por fora, e o `SYNC ALL` do LW conserta:

```sh
lw sync
```

## Ao entrar na sessão

O autostart abre o `scripts/session.py`. Ele espera o Noctalia, confere e reaproveita a paleta `current`, devolve pelo Noctalia o wallpaper gravado no Waypaper e abre a Waybar. **O Matugen não roda no login**, a não ser na troca do wallpaper do mês (`lw wallpaper monthly`), que espera o chaveiro abrir e não segura a Waybar. Se a Waybar cair, a barra do Noctalia volta. Fish, Kitty e Neovim novos leem as cores do cache; o Hyprland carrega o include gerado ao ler a config.

## Comandos e recuperação

Pelo `lw`:

```sh
lw palette show
```

```sh
lw palette regenerate
```

```sh
lw palette restore
```

O `restore` troca as duas gerações guardadas e recarrega os programas, sem mudar o wallpaper. Rodar de novo volta para a outra.

No painel do terminal (`lw` sem nada), o mesmo fica em COLOR PALETTE (ver, atualizar as cores, restaurar a anterior).

Direto pelo script, da pasta do projeto:

```sh
python3 extras/theme/theme.py show
```

```sh
python3 extras/theme/theme.py regenerate
```

```sh
python3 extras/theme/theme.py restore
```

### Desfazer a integração do tema inteira

Existe um backup de antes da integração do tema (`backups/phase3-20261105-220201-094267`). Restaurar ele tira os includes de cor e volta os arquivos de config ao que eram. Primeiro, veja o que mudaria:

```sh
python3 ~/lowlow/scripts/restore.py ~/lowlow/backups/phase3-20261105-220201-094267
```

Para restaurar de verdade:

```sh
python3 ~/lowlow/scripts/restore.py ~/lowlow/backups/phase3-20261105-220201-094267 --apply
```

Depois, recarregue o Hyprland, os Kitty e a Waybar:

```sh
hyprctl reload config-only
```

```sh
pkill -USR1 -u "$USER" -x kitty
```

```sh
pkill -USR2 -u "$USER" -x waybar
```

O restaurador guarda os arquivos atuais antes, tira os includes que foram acrescentados e não reinicia a sessão gráfica. Abra um Fish novo depois. Num Neovim já aberto, tire os autocmds de cor com `:lua pcall(vim.api.nvim_del_augroup_by_name, 'RiceAdaptive')` e use `:colorscheme default`. As paletas guardadas e os arquivos em `extras/` continuam no disco, só param de ser carregados.

## Testes

`tests/test_adaptive.py` cobre falha na geração, paleta de emergência na primeira vez, cache corrompido, eventos repetidos, trava exclusiva, desfazer, recusa de cor insegura, nomes de arquivo esquisitos e contraste em wallpaper claro, escuro e misto:

```sh
python3 -m unittest tests.test_adaptive -q
```

Referências: [uso do Matugen](https://github.com/InioX/matugen/wiki/Usage), [opções do Hyprland](https://wiki.hypr.land/configuring/core/config-options/), [includes e recarga do Kitty](https://sw.kovidgoyal.net/kitty/conf/).
