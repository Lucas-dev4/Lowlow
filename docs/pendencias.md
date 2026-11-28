# Pendências

Decisões tomadas sem confirmar, sempre pela opção mais conservadora (manter o comportamento de antes), e coisas achadas no caminho que ficaram como estavam. Apague o item quando resolver.

## Sessão 4 (MÚSICA), 2026-11-24

### Decidido sem confirmar

- **`left()` virou `exited()` no gancho.** O nome do contrato não funciona: `left` já é uma âncora final do `Item`, e chamá-lo lança erro (o `entered()` seguinte nem rodava). Nenhum módulo usava.
- **O `main()` de `library.py`, `organize.py`, `radio.py` e `ytdl.py` continua.** A GUI não usa mais, mas os testes usam e o `lw download` chama o do `ytdl.py`. Dá para tirar depois, levando os testes para `cli.main`.

### Achado e não mexido

- **O `ffmpeg` que o `yt-dlp` lança** não recebe o aviso do kernel: se o LW fechar no meio de uma conversão, ela pode seguir até acabar (não testado). O `yt-dlp` já morre junto com o `lw`.
- **`Downloads.dest`** não é usado por nenhuma tela; só passou a seguir `music.dir`.

## Sessão 5 (JOGOS), 2026-11-25

### Decidido

- **Contas no QML** (`Games.qml`, `StatsView.qml`, `InstallSheet.qml`) ficaram como exceção provisória do contrato. Mover as semanas e as recomendações para o Python é uma sessão própria.
- **O `main()` do `games.py` continua:** o vigia (`watch`) e a instalação (`install-run`) rodam por ele, e os testes o usam.
- **`games-config.json`:** o `games.py` ainda o lê, mas os textos da janela só veem o `config.toml`.

### Achado e não mexido

- **Prefixos em `+ JOGO`:** só aparecem `~/.wine*` e os de `prefix_dir` que já rodaram com Proton (têm `pfx`). Um prefixo instalado só com o Wine não entra na lista.
- **Aviso do `OnlineScreen.qml:56`** no log, de vez em quando, ao sair de ONLINE antes de uma resposta (`indexOf` de `undefined`). Já existia; é de MÚSICA.
- **Jogo da Steam com Proton:** a sessão vive enquanto o `reaper` viver. Se o Wine demorar a sair depois do jogo, esse tempo conta (não testado com jogo real de Windows).
- **Centuries Demo, 25/11:** a sessão 16:53–17:06 tem uns 5 min a mais (a Steam aberta contava antes do fix). O `games.json` não foi editado.

## Sessão 6 (escolher módulos e doctor), 2026-11-25

### Decidido

- **Desligar MÚSICA não para o cliamp** que já toca; a Waybar ainda o pausa (clique direito).
- **`settings.py` tem o próprio `backup`/`write`**, iguais aos do `cliamp.py`: o núcleo não depende de um módulo. Dá para o `cliamp.py` passar a usar os do `settings.py`.

### Achado e não mexido

- **`waypaper` e `ryujinx`** estão no repositório do CachyOS, não no do Arch: no Arch puro a linha do `pacman` falha (sessão 13).
- **Tela DOCTOR:** `↑↓` não rola a lista quando a seleção sai da área visível. Já existia.

## Sessão 7 (`lw setup` e teste na VM), 2026-11-25

### Decidido

- **Teclas do `lw setup`:** painel dos módulos e mini painel das dependências (`Tab` troca); `Espaço` liga/desliga ou marca; `i` instala o que está marcado (as obrigatórias que faltam já vêm marcadas). Textos e mapa das teclas em pt-BR, diferente da TUI do `lw`, que é em inglês.
- **Instalada = o programa existe** (mesma checagem do `lw doctor`), não `pacman -Q`.

### Achado e não mexido

- **Waybar com `/home/lucas` fixo:** o `scripts/session.py` abre a Waybar com `config/waybar/*` do repositório, sem trocar o caminho. Numa máquina com outro usuário, o módulo LW e as cores da barra quebram (`docs/teste-vm.md`).
- **`extras/theme/README.md`, `extras/supers/README.md` e `extras/wallpapers/README.md`** foram traduzidos, mas ainda descrevem fases antigas (Fase 3, `rice`).
- **Conflito noctalia-shell × quickshell:** a dependência ganhou `conflicts`. Só quem está na lista conta como conflito; se outro fork do Quickshell aparecer, entra no manifesto.

## Noite de 2026-11-26 (documentação, parte da sessão 12)

### Decidido sem confirmar

- **Licença:** não existe `LICENSE` no repositório. O rodapé do README diz "ainda não definida; todos os direitos do autor". Escolher uma (MIT, GPL…) e criar o arquivo.
- **Vídeo:** o README tem só o placeholder; trocar pela gravação.
- **Waybar, aparência e terminal** (Neovim, Fish, bat, fzf, fastfetch) saíram do README principal e foram, sem cortes, para `docs/terminal.md`, linkado de lá. Não estavam na lista de seções pedidas e apagar seria perder documentação.
- **Instalar** manda fazer `git switch modulos`, porque a `main` ainda está em `e234cfb` (antes dos módulos). Tirar a linha quando `modulos` entrar na `main`.
- **Prints:** a tela PALETTE ficou de fora (num HOME vazio ela mostra a paleta de emergência). Os prints usam dados inventados e a paleta atual do Noctalia (só lida).

### Achado e não mexido

- **Textos em inglês nos programas:** as linhas do `lw doctor` (`Waybar active`, `Kitty opacity`…), os menus da TUI do `lw` (`COLOR PALETTE`, `Restore previous palette`), as dicas de algumas telas (`move`, `apply`, `search`) e `wallpapers --help`. Os READMEs mostram como o programa imprime hoje.
- **A sugestão do doctor** ainda diz `run rice sync` (`[ WARN ] Neovim colors`). Funciona (o `rice` é apelido), mas o nome atual é `lw sync`.

## Noite de 2026-11-26 (sessão 7C, Neovim com vim.pack e escolha de editor)

### Decidido sem confirmar

- **Contrato de módulo ganhou o campo `when`** (`"chave=valor"` de uma config do próprio módulo) nas dependências. Sem ele não dava para o `lw setup` escolher entre Neovim e VSCode com as dependências no manifesto. Mudança pequena no núcleo (`modules.py` valida, `doctor.py` filtra, `settings.set_value` grava a chave), documentada em `docs/modulos.md`. Se preferir outro desenho (um módulo EDITOR, por exemplo), é só trocar.
- **Escolher VSCode só troca as dependências.** O `install.py` continua instalando a config do Neovim, o `EDITOR` do `uwsm/env` e a ação "Abrir no Neovim" do Nemo ficam como estão, e o VSCode não recebe as cores do tema.
- **VSCode = pacote `code` do extra (Code - OSS).** O da Microsoft é o `visual-studio-code-bin` do AUR. Os dois dão o comando `code`, então qualquer um conta como instalado.
- **A lualine saiu,** trocada por uma barra nativa com as mesmas informações, menos o `diff` (linhas +/− do git). A barra continua com o modo, a branch, o arquivo, erros e avisos, TAB/SPC, o tipo e a posição.
- **O which-key só abre sozinho com o `Espaço` (modo normal).** O `F1` mostra tudo em qualquer modo. Os popups automáticos do `g`, `z` e `"` ficaram desligados para não aparecer nada enquanto se digita.
- **O F1 deixou de abrir o `:help`.** O `:help` continua pelo comando.
- **Sem print na `config/nvim/README.md`:** não há como tirar foto do Kitty offscreen sem abrir janela na sessão.

### Achado e não mexido

- **`test_install.test_live_system_has_nothing_pending` falha até alguém instalar.** O `~/.config/nvim` real ainda tem o `init.lua` antigo e não tem o `nvim-pack-lock.json`. Esta noite eu não podia mexer nele. É a única pendência que o `install.plan()` mostra. Para fechar: `python3 scripts/install.py --apply`.
- **Sobras do lazy.nvim:** `~/.config/nvim/lazy-lock.json` e `~/.local/share/nvim/lazy/` continuam no sistema (o install não apaga). Não atrapalham; dá para apagar à mão.
- **No headless, o `vim.pack` instala mesmo com `confirm = true`** (não há quem pergunte). Por isso o teste automático não pega quem tirar o `confirm = false`. Quem conferiu a primeira abertura com interface de verdade foi o teste manual, num pty.

## Noite de 2026-11-27 (documentação repetida)

### Decidido sem confirmar

- **READMEs não reescritos.** O pedido da sessão de documentação veio de novo, mas já estava cumprido (noite de 26/11) e atualizado pelas sessões seguintes. Se a ideia era outra versão (outro tom, outra estrutura), diga o que mudar.
- **Nomes de tela em inglês nos READMEs** (NOW PLAYING, EQUALIZER, SHORTCUTS…) ficaram como a janela mostra. Traduzir é uma decisão da GUI, não do README.

## Noite de 2026-11-27 (sessão 7C pedida de novo)

### Decidido sem confirmar

- **Nada reescrito.** O pedido já estava cumprido por `c50d129` e `77cd48c` (noite de 26/11). Só conferi e repeti os testes. Se a ideia era outra versão (outros plugins, outro menu), diga o que mudar.

### Achado e não mexido

- **Um backup a mais em `~/.local/state/rice-minimal/lw/backups/config.toml.20261127-220018.229102130`.** Erro meu no teste manual: rodei `lw editor set` com o `HOME` temporário, mas esqueci de tirar o `XDG_STATE_HOME` real do ambiente. O conteúdo é o `config.toml` do HOME temporário (`[system]` / `editor = "vscode"`), não o seu. O seu `~/.config/lw/config.toml` não foi tocado. Pela regra, não apago nada ali; pode apagar à mão. O código está certo (segue o `XDG_STATE_HOME`).
