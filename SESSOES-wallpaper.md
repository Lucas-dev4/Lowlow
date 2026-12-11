# Sessões do Claude Code — WALLPAPERS: desenho, prévia, espiar e troca por cor

Mesmo esquema do `SESSOES.md`: uma sessão por item, `/clear` entre elas, marque [x] ao terminar.
Base visual de todas: `docs/prototipos/lw-wallpaper-desenho.html` (abra no navegador; `o` carrega suas imagens).

Decisões já tomadas (valem para todas as sessões):
- Branch nova `wallpaper-desenho`, saindo da `main`.
- A transição **desenho** substitui a dos blocos: `gui/reveal/reveal.frag` e `reveal.frag.qsb` são apagados.
- Duração do desenho: ~5 s (limite duro de 9 s continua).
- Cálculo dos traços em Python + Pillow (já é dependência). Nada de numpy nem C nesta etapa.
- Fora do escopo: wallpapers em vídeo e outras transições.

---

## [x] W1 — Traços do desenho (backend)
```
Leia CLAUDE.md, extras/theme/README.md, extras/theme/theme.py (fingerprint, monitor_size, generate, reveal) e extras/cmd_system.py. Abra docs/prototipos/lw-wallpaper-desenho.html: a função trace() é a referência do algoritmo.

Crie a branch wallpaper-desenho a partir da main.

Tarefa: extras/theme/drawing.py (só Pillow + biblioteca padrão) e o subcomando `lw wallpaper drawing CAMINHO --json`.
- Corte igual ao do Noctalia (ImageOps.fit no formato de monitor_size()), largura de trabalho 640.
- Bordas: luminância normalizada (autocontraste + gama 0,55), blur leve, Sobel, afinamento na direção do gradiente, histerese (forte = percentil 88, fraco = percentil 68), rastreio vizinho a vizinho nos dois sentidos, alisamento (3 passes), descarte de rabisco (traço curto e enrolado), limite de 2600 traços, 8 canetas ordenadas por proximidade, espessura pelo comprimento. Hachura nas áreas escuras como no protótipo.
- Atenção: Kernel do Pillow em 8 bits perde as bordas fracas (um teste rápido achou só ~250 traços onde o protótipo acha ~2500). Calcule o gradiente com precisão suficiente (por exemplo em Python sobre os bytes do L já borrado) e meça.
- Saídas em ~/.cache/rice-minimal/drawing/<hash>/ (hash: caminho real, tamanho, mtime, tamanho do monitor, versão do algoritmo): strokes.json (coordenadas inteiras 0..10000, cor, espessura, ordem por caneta, hachura), flat.png (a imagem em 6 cores: quantize + leve suavização, para a "cor em etapas") e mask.png (ruído no canal alfa, centro primeiro, para o MultiEffect). Escrita atômica.
- Segunda chamada com a mesma imagem usa o cache.
- O comando devolve os caminhos, a contagem de traços e o tempo gasto.

Testes em tests/test_cli_json.py com imagem sintética gerada no teste: traços dentro de 0..10000, cache reaproveitado, imagem inválida dá erro no envelope. Meça o tempo com uma imagem 1920x1080 real e me diga (meta < 1 s). Plano primeiro e espere meu ok. Testes passando (fora a baseline), scripts/integrity.py, commit "feat(wallpaper): traços do desenho calculados e guardados em cache".
```

## [x] W2 — Prévia da paleta e cores do terminal (backend)
```
Leia CLAUDE.md e extras/cmd_system.py. Referência visual: painel direito de docs/prototipos/lw-wallpaper-desenho.html (PALETA QUE VAI SAIR, CORES DO TERMINAL, mini Waybar e mini terminal).

Tarefa: `lw wallpaper preview CAMINHO --json`.
- Usa theme.generate() (Matugen em --dry-run, não publica nada) e theme.terminal_colors(). Devolve: as cores da paleta, as 7 cores do terminal (red, green, yellow, blue, magenta, cyan, accent), as tints da Waybar, o destaque atual (da paleta publicada) e o novo, e se é o wallpaper que já está na tela.
- Cache por theme.fingerprint() em ~/.cache/rice-minimal/preview/. Escrita atômica.
- Também prepara o desenho da W1 (drawing.prepare). Se o desenho falhar, a prévia sai igual, com um aviso em warnings.
- Nunca mexe em ~/.local/state/rice-minimal/.

Testes com matugen falso no PATH (como os testes existentes fazem): cores certas, cache reaproveitado, desenho quebrado vira warning. Testes passando, integrity, commit "feat(wallpaper): prévia da paleta e das cores do terminal".
```

## [x] W3 — A transição desenho (gui/reveal)
```
Leia CLAUDE.md, gui/reveal/shell.qml, a função reveal() em extras/theme/theme.py e extras/theme/README.md. Referência: overlay() e strokesTo() em docs/prototipos/lw-wallpaper-desenho.html — é esse o resultado esperado.

Tarefa: trocar a animação de blocos pelo desenho.
- theme.reveal(): antes de abrir o qs, garante o desenho em cache (drawing.prepare); passa RICE_REVEAL_STROKES, RICE_REVEAL_FLAT e RICE_REVEAL_MASK. Se o cálculo falhar, abre mesmo assim, só com a cor. Nunca faz a troca de wallpaper falhar. reveal-off continua valendo.
- gui/reveal/shell.qml reescrito, mantendo o contrato atual (cobre a tela, escreve RICE_REVEAL_READY, sai sozinho, limite de 9 s, cliques passam): papel escuro com grão → rascunho (traço claro e tremido, some depois) → tinta com pressão (fino nas pontas, grosso no meio; 8 canetas com ponta luminosa) → hachura → cor chapada (flat.png) e depois a imagem real, as duas pelo MultiEffect com mask.png (maskThresholdMin animado, maskSpreadAtMin para borda suave) → zoom lento que termina em 1 + vinheta → some.
- Traços num Canvas desenhado aos poucos: só o pedaço novo a cada quadro, sem redesenhar tudo.
- Sem GPU (GraphicsInfo.Software): mostra a imagem e some, como hoje.
- Apague reveal.frag e reveal.frag.qsb.
- Atualize extras/theme/README.md (a seção da animação) e o README do módulo SISTEMA.

Eu não consigo testar Wayland aí: escreva um roteiro manual curto para eu rodar (lw wallpaper apply com 2 imagens, com e sem cache, com reveal-off). Plano primeiro e espere meu ok. Testes passando, integrity, commit "feat(wallpaper): transição desenho no lugar dos blocos".
```

## [x] W4 — Painel de prévia na tela WALLPAPERS
```
Leia CLAUDE.md, gui/screens/WallpaperScreen.qml, gui/Theme.qml e gui/components/. Referência: o painel direito de docs/prototipos/lw-wallpaper-desenho.html.

Tarefa: no painel da prévia, abaixo da imagem:
- PALETA QUE VAI SAIR: 7 amostras + "destaque #atual → #novo" (ou "é a paleta que já está na tela").
- CORES DO TERMINAL: as 7 cores + mini Waybar (workspaces, relógio, CPU/RAM/VOL) e mini terminal (prompt, ls, [ OK ] [WARN] [FAIL]) pintados com elas.
- Ao andar na grade, espera 300 ms e só então chama `lw wallpaper preview` (cancelando a anterior); enquanto isso mostra "calculando…" e a amostra anterior esmaecida.
- A GUI não calcula cor nenhuma: tudo vem do JSON. Cores e tempos novos só no Theme.qml.
- Rodapé de teclas atualizado.

Testes da GUI que existirem para a tela, integrity, commit "feat(wallpaper): prévia da paleta e do terminal na tela".
```

## [x] W5 — Espiar com espaço
```
Leia CLAUDE.md e gui/screens/WallpaperScreen.qml. Referência: peekOn/peekOff em docs/prototipos/lw-wallpaper-desenho.html.

Tarefa: segurar espaço na tela WALLPAPERS mostra o wallpaper selecionado ocupando a janela inteira do LW (que abre em tela cheia), com uma faixa fina no topo nas cores da prévia (as da W2) e "espiando NOME · solte para voltar" embaixo. Soltar volta. Nada é aplicado e o wallpaper real não muda. Sem processo novo.
Rodapé de teclas, README do módulo, integrity, commit "feat(wallpaper): espiar com espaço".
```

## [x] W6 — Troca rápida por cor dominante
```
Leia CLAUDE.md, docs/modulos.md, gui/reveal/shell.qml (modelo de janela overlay), theme.image_hue() e o sistema de atalhos (extras/shortcuts.py). Referência: o menu "TROCA RÁPIDA · por cor" de docs/prototipos/lw-wallpaper-desenho.html (Tab).

Tarefa:
- `lw wallpaper groups --json`: cada wallpaper com a tonalidade e o quanto é colorido (theme.image_hue, com cache pela miniatura) e o grupo: vermelho, laranja, amarelo, verde, ciano, azul, roxo, rosa, neutro (pouco colorido). Teste com imagens sintéticas de cada cor.
- gui/quick/shell.qml: janela overlay própria (sem abrir o LW). Fileira de grupos não vazios com a contagem (↑↓) e faixa de miniaturas do grupo (←→). A imagem aparece na tela inteira enquanto anda, sem aplicar. ⏎ chama `lw wallpaper apply` (que já roda o desenho e gera as cores). Esc fecha sem mudar nada.
- Atalho Super+W pelo sistema de atalhos do módulo (manifesto + README), sem editar o hyprland.lua à mão.
Plano primeiro e espere meu ok. Testes, integrity, commit "feat(wallpaper): troca rápida por cor dominante".
```

---

Depois de cada sessão: rode o roteiro manual que ela deixar e traga os erros numa sessão "corrija o que quebrou na W<n>: <erros>".
