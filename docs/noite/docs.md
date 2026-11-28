# Noite de 2026-11-26: documentação (parte da sessão 12)

Suíte no começo: `python3 -m unittest discover -s tests -q` → 362 testes, OK.

## Plano

1. `docs/modelo-modulo.md`: o modelo de README de módulo (o que faz; telas com o que mostram e um exemplo; atalhos; comandos `lw` com exemplo de saída; dependências; problemas comuns).
2. Prints offscreen: um script (`scripts/prints.py`) que abre o `gui/` no Quickshell com `QT_QPA_PLATFORM=offscreen`, num `HOME` temporário com dados de mentira (wallpapers gerados, jogos inventados, cliamp falso) e salva PNGs pelo IPC `shot` em `docs/prints/`. Não encosta na sessão, no som nem no `~/.config` real.
3. `README.md` reescrito: o que é (5 linhas), placeholder do vídeo, prints, instalar/testar/restaurar (um comando por bloco), módulos com link, "Arquivos: Nemo e Yazi", comando `lw` (setup, diagnóstico, doctor), rodapé (autor, licença, créditos). Sem o histórico.
4. READMEs de `modules/system`, `modules/music`, `modules/games` no modelo.
5. READMEs de `extras/` (theme, wallpapers, supers) em pt-BR, sem a Fase 3 como presente e com `lw` no lugar de `rice`.
6. `CLAUDE.md`: regra de atualizar o README do módulo pelo modelo.
7. `scripts/integrity.py` para atualizar `config/integrity.json` (os READMEs estão nele).
8. Commits separados: README principal (+ prints e script), módulos (+ modelo e CLAUDE.md), extras.

## Resumo

1. Feito: README principal reescrito (o que é, vídeo, prints, instalar/testar/restaurar com um comando por bloco, módulos, Nemo e Yazi, `lw`, rodapé), sem histórico; Waybar e terminal foram para `docs/terminal.md`.
2. Prints em `docs/prints/` gerados por `scripts/prints.py` (offscreen, HOME temporário, dados inventados).
3. READMEs de SISTEMA, MÚSICA e JOGOS no modelo novo (`docs/modelo-modulo.md`); regra no `CLAUDE.md`.
4. READMEs de `extras/` (tema, wallpapers, supers) em pt-BR, com `lw` no lugar de `rice` e sem a Fase 3 como presente.
5. Suíte: 362 testes OK no começo e no fim. Commits: `a5bbab5`, `a6cc315`, `9bcf24d` (+ este arquivo e as pendências).
6. Pendente (`docs/pendencias.md`): escolher a licença, gravar o vídeo, tirar o `git switch modulos` quando entrar na `main`, textos em inglês no doctor/TUI.
7. Teste manual: abra o README.md e os 3 de `modules/` no GitHub (ou `glow`) e confira se as imagens aparecem e os links abrem.
8. `python3 scripts/prints.py /tmp/p` → 6 PNGs 1440×900; nenhuma janela abre na sessão.
9. Copie e cole um bloco de cada seção (ex.: `lw modules deps musica`, `lw doctor`) e veja se roda como o README diz.
10. Leia a seção "Arquivos: Nemo e Yazi" e confira as dicas de `nvim`/`nano` no seu fluxo.

# Noite de 2026-11-27: mesmo pedido de documentação, repetido

Suíte no começo: 374 testes, OK.

## Plano

Conferir o que já está commitado contra o pedido e corrigir só o que faltar. Não reescrever o que já está certo (opção conservadora).

## Resumo

1. Nada reescrito: o pedido já estava cumprido por `a5bbab5`, `a6cc315` e `9bcf24d`, e as sessões 7C–11 mantiveram os READMEs em dia (editor no `lw setup`, `vim.pack` nos créditos, `lw editor` em SISTEMA).
2. Conferido: topo em 5 linhas, placeholder do vídeo, 6 prints em `docs/prints/`, um comando por bloco `sh`, sem histórico, módulos com link, Nemo e Yazi, `lw setup`/diagnóstico/doctor, rodapé.
3. Conferido: SISTEMA, MÚSICA e JOGOS com os subtítulos do `docs/modelo-modulo.md`; regra no `CLAUDE.md` (linha 30); `extras/*/README.md` em pt-BR, sem `rice` como comando e sem a Fase 3 como presente.
4. Inglês que sobrou e ficou de propósito: nomes de tela como aparecem na janela (NOW PLAYING, SHORTCUTS…), saída real do `lw doctor` ("missing; run rice sync"), nomes de arquivo (`rice.py`, `rice-integration.lua`, `backups/phase3-…`).
5. Suíte no fim: 374 testes, OK. Um commit só, com este arquivo e as pendências.
6. Pendente: as mesmas de antes (licença, vídeo, textos em inglês no doctor/TUI); prints não foram regerados (a GUI quase não mudou desde 26/11).
7. Teste manual: `glow README.md` (ou abrir no GitHub) e conferir se as imagens e os links para `modules/` e `config/nvim/README.md` abrem.
8. Copie um bloco por seção (`lw modules deps musica`, `lw editor get --json`, `lw doctor`) e veja se a saída bate com o README.
