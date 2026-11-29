# Próximas

O que fica para depois do lançamento. Em cima, o plano da 1.1; embaixo, as decisões tomadas sem confirmar (sempre pela opção mais conservadora) e as coisas achadas no caminho em cada sessão. Apague o item quando resolver.

## 1.1

- **SERVIDOR no lugar do ENVIAR.** O ENVIAR (`modules/send/`) está marcado experimental. Na 1.1 vira SERVIDOR: visão geral, quem está conectado, serviços e logs (o resto da tela de servidor do protótipo), mais o "link pra baixar", que precisa de um servidor web. Mandar direto para `smb://` (com senha) também entra aqui.
- **Progresso dos agentes da IA.** Hoje PROCESSOS só sabe se um agente (Claude Code, Codex, Gemini…) está "ocupado" ou "parado" pela CPU. Mostrar em que passo ele está, quanto falta e quanto gastou pede ler o que cada agente expõe (logs, sessão, API), um por um. Também: mostrar os agentes mesmo sem o ollama (hoje o portão do módulo esconde a tela).
- **O nome LowLow nas pastas de estado.** Ficaram com o nome antigo, de propósito, para não perder nada do que já está gravado: `~/.local/state/rice-minimal/`, `~/.cache/rice-minimal/`, `~/.config/hypr/config/rice-minimal.lua`, `~/.config/autostart/rice-minimal.desktop` (vira a unidade `app-rice\x2dminimal@autostart`, de que o drop-in `lw-restart.conf` depende) e o lock `rice-minimal.lock`. Trocar pede uma migração no `install.py` (mover com backup, deixar um link do nome velho, tirar o `require` antigo do `hyprland.lua`) e testes dela.
- **Licença.** Não existe `LICENSE`; o README diz "ainda não definida". Escolher (MIT, GPL…) e criar o arquivo.
- **`scripts/restore.py` em pt-BR.** Só o `install.py` e o `instalar.sh` foram traduzidos na sessão 12; o `restore.py` ainda fala inglês ("Run again with --apply to restore…").
- **Branch padrão no GitHub.** O `git clone` do README pega a branch padrão: ela precisa ter o `instalar.sh` (hoje o trabalho está em `noite`/`modulos`).

## 2026-11-29 (corrija o que quebrou na VM)

O teste numa VM com CachyOS + Hyprland limpos achou 8 problemas; os 8 foram corrigidos com testes (commits `fix(lw)`/`feat(lw)` de 2026-11-29 na `modulos`).

### Decidido sem confirmar

- **A Waybar que "morria" na instalação: causa deduzida do código, não reproduzida.** O CachyOS limpo não abre Waybar: a barra é a do Noctalia, que o `install.py` desliga na hora (`rice-bar.toml` + `noctalia msg config-reload`). O supervisor (`session.py`) só subia no próximo login, pelo autostart. Agora o `install.py --apply` o sobe no fim (`systemctl --user start 'app-rice\x2dminimal@autostart.service'`; sem a unidade, abre o `session.py` à parte) e o `instalar.sh` repete no fim com `install.py --waybar`. **Confirmar na próxima VM** que a barra volta sem relogar.
- **O `instalar.sh` só confere o `python3` antes do manifesto**, porque é ele que lê o `module.toml`; o resto (git, lua, fish incluídos) vem das obrigatórias de SISTEMA. Pede só as de SISTEMA: os outros módulos ficam para o `lw setup`.
- **Pacote do manifesto que o `pacman -Si` não acha vai para o AUR** (o matugen e o waypaper no Arch puro), em vez de pôr `aur` à mão no manifesto. Sem `paru`/`yay`, o `instalar.sh` lista o que falta e segue com o resto.
- **A troca de editor do `lw setup` saiu do `e` para o `t`**, porque o `e` passou a marcar a linha.
- **Desligar um módulo desmarca as dependências dele**, menos as que outro módulo ligado também pede; religar marca de novo só as obrigatórias.
- **A pasta de exemplo do VSCode ganhou `compile_flags.txt` e `LEIA-ME.txt`**, além do pedido (hello.c, hello.cpp, `.vscode/settings.json` e `tasks.json`). `Ctrl+Shift+B` compila o arquivo aberto com `-std=c17`/`-std=c++20 -Wall -Wextra -g` e roda.
- **`xdg:NOME` sem a linha no `user-dirs.dirs` vira o nome em inglês** (`~/Music`, `~/Pictures`), como o `xdg-user-dirs` faz sem tradução; o `xdg-user-dir` responderia `$HOME`, que não serve de pasta de músicas.

### Achado e não mexido

- **O `default-wallpaper.png` não existe numa máquina nova:** o Waypaper novo aponta para `<Imagens>/Wallpapers/default-wallpaper.png` e a pasta é criada vazia, então o doctor continua com `FAIL` em "Wallpaper reference" até a pessoa pôr uma imagem (já estava em `docs/teste-vm.md`).
- **A extensão clangd não foi testada de verdade**: os testes usam um `code` falso. Conferir na VM que o `code --install-extension llvm-vs-code-extensions.vscode-clangd` acha a extensão no Open VSX.
- **O `lw setup` lê as dependências de todos os módulos de uma vez** (`lw modules batch`); numa máquina lenta a abertura pode demorar um pouco mais que antes (o `fc-list` e o `pacman -Qq` dos conflitos rodam por dependência).

## Noite de 2026-11-28 (sessão 13, PKGBUILD lowlow-git)

### Decidido sem confirmar

- **O pacote não roda o LW de `/usr/share`.** O LW grava `backups/` na própria pasta; em vez de mexer no núcleo, o pacote traz o `lowlow-instalar`, que copia a árvore para `~/.local/share/lowlow` e roda o `instalar.sh` de lá. Não há `/usr/bin/lw`. Na 1.1, dá para levar os `backups/` para `~/.local/state` e rodar direto de `/usr/share`.
- **`quickshell` é obrigatório e `noctalia` é opcional.** O `noctalia-qs` tem `provides=quickshell` (banco do pacman), então o conflito do manifesto não atrapalha; o `noctalia` não é fornecido pelo `noctalia-shell`, e obrigar o pacote poria dois shells na máquina.
- **O editor (`neovim`/`code`, com `when`) e as obrigatórias dos outros módulos (wireplumber, libpulse da MÚSICA; ollama da IA) ficaram em `optdepends`**, porque o módulo pode estar desligado. O `git` entra em `depends` por causa do `instalar.sh`.
- **`license=('unknown')`** até a licença existir (ver 1.1); o AUR não aceita assim, então publicar espera por ela.
- **`pkgver=r0.0000000` no repositório**: o `pkgver()` calcula no build; o `.SRCINFO` se refaz na hora de publicar.

### Achado e não mexido

- `waypaper` (obrigatória) só existe no repo `cachyos`: no Arch puro o `makepkg -si` sozinho para nela; precisa de `paru`/`yay`.
- Quem já usa um clone (como você, em `~/Projetos/rice-minimal`) e rodar `lowlow-instalar` passa a ter o `lw` apontando para `~/.local/share/lowlow`. Para voltar: `python3 scripts/install.py --apply` no clone.

## Noite de 2026-11-28 (sessão 12, lançamento)

### Decidido sem confirmar

- **Pastas de estado e arquivos instalados ficaram com `rice-minimal`** (ver 1.1). O nome sai de README, docs, mensagens, User-Agent (`lowlow-lw-music/1.0`) e dos caminhos do autor nas configs (`/home/lucas/lowlow`); o `install.py` reescreve o nome novo e o antigo para a pasta do clone, qualquer que seja.
- **O `instalar.sh` instala as obrigatórias de SISTEMA do manifesto** (desde 2026-11-29; antes era uma lista própria, git, python, lua e fish). O resto é por módulo, no `lw setup`. O Hyprland não é instalado pelo `instalar.sh`: sem ele, para com o comando.
- **PATH**: o fish já põe `~/.local/bin`; para bash/zsh o `instalar.sh` acrescenta uma linha marcada ao `~/.profile` (uma vez só, backup em `backups/instalar-*`). Não mexo em `.bashrc`/`.zshrc`.
- **O `lw setup` só abre com terminal** (entrada e saída num tty); sem, o `instalar.sh` só diz para rodar. `--sem-setup` pula; `-s`/`--sim` responde sim.
- **Nomes internos que continuam**: `rice.py`, o apelido `rice`, `rice-integration.lua`, a paleta `RiceMinimal` do Noctalia, as abas do app escritas "LW".
- **As anotações desta noite foram aqui** e não em `docs/pendencias.md`, porque o arquivo virou este.

### Achado e não mexido

- O `install.py --apply` repete no fim a dica do greeter que o `instalar.sh` também mostra.
- O `kitty.conf` instalado na sua máquina difere do repositório só no comentário da linha 3 até o próximo `install.py --apply` (o `lw doctor` pode avisar).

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

- **Teclas do `lw setup`** (refeitas em 2026-11-29): uma lista só; `w`/`s` e setas andam, `e` (ou `Espaço`) marca, `t` troca o editor, `i` instala o marcado em lote. Textos e mapa das teclas em pt-BR, diferente da TUI do `lw`, que é em inglês.
- **Instalada = o programa existe** (mesma checagem do `lw doctor`), não `pacman -Q`.

### Achado e não mexido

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

## Noite de 2026-11-27 (sessão 8, módulo TERMINAL)

### Decidido sem confirmar

- **Hyprland ao vivo por `hyprctl eval`, não `hyprctl keyword`.** O rice usa config em Lua (0.57) e o resto do código (tema, perfis) já aplica assim; o `eval` roda o mesmo Lua que vai para o arquivo, então o ao vivo e o gravado não divergem. Não testei nenhum dos dois na sessão real (regra da noite).
- **Uma tela só, TERMINAL, com as 8 abas em chips** e o separador `│ hyprland`, como no protótipo. Se preferir ANIMAÇÕES/JANELAS/INPUT numa tela HYPRLAND à parte na barra lateral, é trocar o manifesto e dividir o `TerminalScreen.qml`.
- **O LW não edita `kitty.conf`, `config.fish` nem `rice-appearance.lua`.** Grava em `~/.config/lw/terminal/` e cada um daqueles ganhou uma linha que carrega o do LW (o `install.py` põe o include do kitty depois das cores do wallpaper). Assim o próximo `install.py --apply` não apaga a escolha.
- **Controle remoto do kitty ligado no `kitty.conf` do rice:** `allow_remote_control socket-only` e `listen_on unix:${XDG_RUNTIME_DIR}/lw-kitty-{kitty_pid}`, mais `dynamic_background_opacity yes`. Qualquer programa seu pode mandar comandos para o kitty por esse socket (a pasta é só sua, 0700). Sem isso não há `kitty @`.
- **Prompt, saudação e fastfetch não mudam ao vivo,** só na prévia: um fish já aberto não troca o prompt sem recarregar. Valem no próximo terminal depois do `w`.
- **`u` tem um nível:** desfaz o ao vivo; sem nada ao vivo, devolve os arquivos do último `w` (e volta ao vivo os valores de antes dele). Não empilha vários `w`.
- **Saída sem gravar não desfaz:** o que ficou ao vivo continua até o kitty reler a config ou o Hyprland recarregar, como no protótipo. O rodapé mostra "N mudança(s) ao vivo".
- **Módulo ligado por padrão** (`default = true`) e **sem atalho** do Hyprland: abre com `lw terminal`. Para desligar: `lw modules disable terminal`.
- **Fora do protótipo, por enquanto:** curva arrastável (só os presets), o "BIT acenando" e o `lw bit` (eram "proposta"), a cor arco-íris do fastfetch, e a caixa TESTE/TOUCHPAD da aba INPUT (no lugar, um texto que explica os valores). O gif de `~/Imagens/gifs` virou MODELO do tipo pasta, que cada um aponta para onde quiser.
- **Os prints antigos não foram regerados;** só os dois novos (`terminal-kitty.png`, `terminal-janelas.png`).

### Achado e não mexido

- **`test_install.test_live_system_has_nothing_pending` falha até instalar:** o `kitty.conf`, o `config.fish` e o `rice-appearance.lua` do repositório ganharam as linhas acima. A suíte desta noite passou com `LW_SKIP_LIVE=1` (como manda o `docs/BASELINE.md`). Para fechar: `python3 scripts/install.py --apply`, e abrir um kitty novo (o controle remoto só existe em kitty aberto depois disso). **A próxima noite vai parar no começo se isso não for feito.**
- **O include do kitty para arquivo ausente** só gera uma linha "Could not find included config file … ignoring" no log de debug do kitty; não aparece para quem usa.

## Noite de 2026-11-27 (sessão 9, módulo DISPOSITIVOS)

### Decidido sem confirmar

- **Nome DISPOSITIVOS, não MECÂNICAS** (o protótipo usa MECÂNICAS; o CLAUDE.md e o `docs/modulos.md` já diziam DISPOSITIVOS, id `devices`). Uma tela só, com as três abas em chips, como TERMINAL.
- **`default = true`**: o `lw bt` saiu de SISTEMA e mora aqui; desligado por padrão, ele sumiria de quem já usava. `lw bt` sozinho continua abrindo o menu no terminal.
- **Fora, porque o Noctalia já faz**: volume, mudo, "definir padrão" de saída/entrada (a tela só mostra qual é a padrão), temperatura e uso de CPU/RAM do protótipo. Parear com PIN também: o erro do `pair` manda para o Bluetooth do Noctalia.
- **Fora, por segurança**: "DESLIGAR" e "IDENTIFICAR" monitor do protótipo. Monitores são só leitura.
- **Fora, por já existir**: "TESTAR BOTÕES" do controle. A linha do controle aponta para JOGOS › EMULADORES (mesma leitura, `emulators.pads()`).
- **Sem comparação com outras máquinas** ("outra CPU (ex.)" do protótipo): só os teus resultados anteriores, como pedido ("nada inventado").
- **Teste de som a 25% do volume da saída** (`paplay --volume=16384`, perto de -36 dB) com as vozes "front left/right" do alsa-utils, não o `speaker-test` do protótipo (que não escolhe a saída).
- **Teste de disco grava 512 MB** em `~/.cache/lw/fio-teste.tmp` e apaga no fim; mede o disco onde está a pasta pessoal.
- **Teste de rede só com `iperf_server`** em `[devices]` (padrão vazio = desligado). Não há servidor público padrão.
- **Histórico só com o `settings.write` (temp + rename), sem backup**: é dado do LW como o `games.json`, não arquivo do usuário.
- **`vkmark` sem opções**: roda as cenas padrão (perto de 1 min) e abre uma janela na sessão. Não testei de verdade (não está instalado).
- **Prints com dados inventados** (impressora, áudio, Bluetooth, CPU e GPU falsos); RAM e placa de rede do print são as da máquina que gerou.

### Achado e não mexido

- Nenhum dos programas de teste (`sysbench`, `fio`, `vkmark`, `iperf3`) está instalado aqui; os testes deles só rodaram com programas falsos. Para usar: `sudo pacman -S --needed sysbench fio vkmark iperf3`.
- Os prints antigos não foram regerados; só os três novos de DISPOSITIVOS.

## Noite de 2026-11-28 (sessão 10, módulo ENVIAR)

### Decidido sem confirmar

- **A config é `[send]`, não `[enviar]`.** O pedido dizia `[enviar]`, mas o contrato liga a tabela ao id do módulo, e o `docs/modulos.md` já tinha escolhido o id `send` (ids em inglês, como os outros). Para ter `[enviar]` seria trocar o id para `enviar` (quebra a regra dos ids) ou mexer no núcleo. O nome na tela é ENVIAR, e `lw modules enable enviar` e `lw enviar` funcionam.
- **Módulo desligado por padrão** (`default = false`): não muda a barra lateral de quem já usa. Liga com `lw modules enable enviar`.
- **Destinos em uma tabela de textos** (`"Nome" = "tipo:alvo"`), porque o contrato só aceita texto, lista ou tabela de textos. Sem destinos por padrão (nada pessoal no código).
- **Samba só como pasta montada** (`pasta:/mnt/...`). Mandar direto para `smb://` (gio/gvfs ou smbclient) precisaria de senha e não dava para testar.
- **Celulares do KDE Connect entram sozinhos** quando estão pareados e ao alcance, sem configurar. Configurado só serve para dar outro nome.
- **Nunca sobrescreve:** na pasta vira `nome (2).ext`; no servidor, `rsync --ignore-existing` (avisa "não sobrescrevi"), com as partes em `--partial-dir=.lw-parcial` para retomar depois de `x`.
- **rsync com `ssh -o BatchMode=yes`:** a tela nunca pede senha; sem chave, falha com a mensagem do ssh.
- **Receber = gravar `incoming_path`** no `kdeconnect_share/config` de cada aparelho pareado (lido do `trusted_devices`), com backup e temp + rename, só essa linha. Não há "desligar receber" (o `[ on ]` do protótipo): recusar arquivos é do próprio KDE Connect. Não reinicio o `kdeconnectd` (regra de não mexer em serviços); o README diz para reabrir se não valer.
- **Um envio por vez:** soltar arquivos com um envio andando dá aviso ("espere terminar, x para") em vez de fila.
- **Fora do protótipo:** "Link pra baixar" (era proposta, precisa de servidor web) e o resto da tela de servidor (visão geral, conectados, serviços, logs).

### Achado e não mexido

- O KDE Connect não está instalado aqui: os destinos de celular e o receber só rodaram com um `kdeconnect-cli` falso, e o formato do `kdeconnect_share/config` (`[General]`, `incoming_path="…"`) veio do que conheço do código do KDE Connect, sem conferir num aparelho de verdade. Para testar: `sudo pacman -S --needed kdeconnect`.
- O rsync foi testado de verdade só para uma pasta local (sem ssh); por ssh, só com programa falso.

## Noite de 2026-11-28 (sessão 11, módulo IA)

### Decidido sem confirmar

- **Id `ai`, nome IA, `default = false`**, `lw ia` abre e `lw modules enable ia` liga. A config é `[ai]` (o id, como `[send]`).
- **PROCESSOS só com o que existe**: o `/api/ps` do ollama (nome, tamanho, `size_vram`, `expires_at`, ctx quando ele manda) e a fila do lw. Fora do protótipo: o cartão "claude code" (não é do ollama), PID e CPU por modelo (o ollama não dá; o PID mostrado é o do pedido do lw), e o total de VRAM (o ollama não dá; a barra mostra quanto do modelo está na placa, como o PROCESSOR do `ollama ps`).
- **A fila**: um arquivo por pedido em `~/.local/share/lw/ai/fila/` + `flock` por faixa. `gerar` (chat, prompt, carregar) um por vez, `baixar` (pull) à parte. A ordem de chegada é garantida conferindo os mais velhos, porque o `flock` sozinho não garante. `unload` e `rm` não entram na fila (são instantâneos e precisam valer com algo rodando).
- **tok/s ao vivo = pedaços por segundo** (cada pedaço do stream do ollama é um token), só depois de 1 s; no fim vale o `eval_count / eval_duration` do ollama.
- **USO em MODELOS = quantos pedidos do lw** cada modelo recebeu (`uso.json`); o ollama não conta uso.
- **Sem BIBLIOTECA** (o chip do protótipo): o ollama não tem API de busca no ollama.com. `p` baixa pelo nome.
- **Contextos**: "último erro do terminal" virou a saída do último comando do kitty (`kitty @ get-text --extent last_non_empty_output` no kitty com `lw-kitty-*` mais recente); "arquivo do nvim" virou um arquivo escolhido no zenity (o LW não fala com o nvim). Cada contexto vai cortado nos últimos 16 mil caracteres.
- **Prompts sem atalho global** (`Super+?`, `Super+T` do protótipo): não mexo nos atalhos do Hyprland. Viram comando (`lw ai run ID`). Template só com `{{entrada}}`; as variáveis que rodariam comando (`{{git diff --staged}}`, `{{selection}}`) ficam no pipe de quem chama.
- **Prompts de exemplo no código** (explicar erro, commit, resumir log, traduzir) valem enquanto `~/.config/lw/ai/prompts.json` não existe; a primeira gravação escreve a lista inteira ali.
- **Gate**: sem o ollama, as telas somem e aparece `sudo pacman -S --needed ollama` (e `-cuda`/`-rocm`); instalado e parado, `sudo systemctl enable --now ollama`. O LW nunca roda nenhum dos dois.
- **A pergunta e o download moram no gancho** (`AiModule.qml`), não na tela: trocar de tela não os mata. Fechar o LW mata (Theme.lw), e a resposta parcial fica gravada com `cut`.
- **O `scripts/prints.py` importa o `FakeOllama` de `tests/test_cli_json.py`** para o print de IA, em vez de duplicar o servidor falso.

### Achado e não mexido

- O ollama não está instalado aqui: tudo rodou só contra o servidor falso (`FakeOllama`), que imita as rotas `/api/version`, `/api/ps`, `/api/tags`, `/api/show`, `/api/chat`, `/api/generate`, `/api/pull` e `/api/delete` como a documentação do ollama descreve. Conferir com um de verdade: `sudo pacman -S --needed ollama`.
- O `context_length` no `/api/ps` só existe em versões novas do ollama; sem ele, o ctx da barra lateral fica `—` (o de MODELOS vem do `/api/show` e aparece).
- O `kitty @ get-text --extent last_non_empty_output` não foi testado num kitty de verdade (só com programa falso).

## Noite de 2026-11-28 (MÚSICA: pastas na LIBRARY)

### Decidido sem confirmar

- **A pasta de uma música é a primeira subpasta** da pasta das músicas (`~/Músicas/Funk/MC X/a.mp3` → `Funk`); música direto na raiz aparece em "(solta na pasta)".
- **Trocar a pasta é `P`, não `p`**: o `p` já é "faixa anterior" em toda a MÚSICA. Também há o botão `PASTA…` no rodapé.
- **O agrupamento (`f`) não é lembrado** entre aberturas do LW; sempre abre por artista, como antes.
- **A pasta nova não reinicia o cliamp ligado**: o `initial_directory` vale na próxima vez que ele ligar.
- **A GUI guarda a pasta nova em `Music.chosenDir`**: a config dos módulos (`Modules.config`) só é lida quando o LW abre, e recarregá-la seria mexer no núcleo.

### Para depois

- **Várias pastas na biblioteca** (item 1 do plano): `[music] dirs = [...]` com pastas extras (outro HD, pendrive) além do `dir`, que continua sendo a dos downloads, do organize e do cliamp. Comandos `lw library dirs [add|remove] PASTA --json`, gravando com backup; o `scan` leria todas e cada faixa ganharia `source` (de qual pasta veio). Na LIBRARY, uma lista das pastas com adicionar (zenity) e remover (só tira da lista, nunca apaga do disco).

## Noite de 2026-11-28 (DISPOSITIVOS: btop, sensores e saúde dos discos)

### Decidido sem confirmar

- **Sem atalho novo do Hyprland para o btop**: o pedido era "botão/tecla"; ficou o botão BTOP e a tecla `b` dentro da aba HARDWARE, e só a regra de janela (`lw-btop` flutua) no `rice-integration.lua`. Um `SUPER+…` global fica para você escolher.
- **A saúde vem só do attrlog do smartd (`-A`)**: o registro não traz o PASSED/FAILED do disco, então a saúde é calculada pelos números (desgaste, reserva, aviso crítico do NVMe, setores com defeito). Os limites (70%/90% de desgaste, 100 setores = ruim) são meus.
- **Nomes do NVMe no attrlog**: o `smartd` 7.5 grava o NVMe como "nome;valor;" (recurso marcado como experimental no manual). Os nomes que o LW procura (`percentage-used`, `available-spare`, `critical-warning`, `media-errors`, `power-on-hours`, `temperature`) foram deduzidos; a comparação ignora traço, sublinhado e maiúscula, mas **precisa ser conferida com um arquivo de verdade** depois de ativar o smartd (`head -1 /var/lib/smartmontools/*.nvme.csv`).
- **Linha de base**: a primeira leitura vira a base; a saúde que melhora não abaixa a base sozinha. O aviso de "piorou" fica até o `lw hw ack DISCO` (botão ACEITAR).
- **Limites de temperatura**: CPU 90 °C, GPU 85 °C, disco 65 °C (`[devices] *_temp_limit`).
- **NVIDIA dormindo não é acordada**: com `runtime_status = suspended`, o LW não chama o `nvidia-smi`.
- **Aviso com o LW fechado**: não instalei timer nenhum; o README mostra o `lw-hw-check.timer` do systemd do usuário para você ativar.

### Para você rodar

- Ativar o smartd (README do DISPOSITIVOS, "Saúde dos discos: ativar o smartd"): `sudo mkdir -p /var/lib/smartmontools`, o `SMARTD_ARGS` em `/etc/conf.d/smartd` e `sudo systemctl enable --now smartd`. Hoje o serviço está parado e o `/etc/conf.d/smartd` vazio.
- Temperatura ao vivo do SSD SATA: `echo drivetemp | sudo tee /etc/modules-load.d/drivetemp.conf` (sem ele, vem do smartd a cada 30 min).
- A regra `lw-btop` só vale depois do `install.py --apply` + `hyprctl reload` (não mexi no ~/.config nem na sessão).

## Noite de 2026-11-28 (IA: agentes em PROCESSOS e pasta dos modelos)

### Decidido sem confirmar

- **Reconhecimento só pelo nome do programa** (`comm`, `argv[0]` ou o script quando roda por node/bun/deno/python), numa lista fixa em `extras/agents.py` (`KNOWN`): Claude Code, Antigravity (`agy`/`antigravity`), Gemini CLI, Codex, Aider, OpenCode, Copilot CLI, Cursor Agent, Qwen Code, Goose, Crush, Amp. Procurar na linha inteira dava falso positivo (os shells do Claude têm `.claude/shell-snapshots` na linha).
- **Antigravity não estava rodando** na hora: o teste usa o que o binário instalado indica (`~/.local/bin/agy`, ELF → `comm=agy`). Se o `agy` se relançar com outro nome, conferir com `ps -o pid,comm,args -C agy` com ele aberto. O IDE `antigravity` (se existir) também entra pela mesma regra.
- **Pai e filho do mesmo agente viram um só só quando o filho é direto** (codex node → binário nativo, gemini relançado). Um `claude` aberto por um shell de outro claude aparece à parte.
- **"ocupado" = CPU recente da árvore ≥ 2 % de um núcleo** (`[ai] busy_cpu`). Esperando a resposta do servidor, o agente gasta quase nada e aparece "parado"; não tem como ver mais que isso sem a API dele. O limite precisa ser calibrado com um Claude parado no prompt (só vi um ocupado: 9–15 %).
- **Encerrar = SIGTERM**, nunca SIGKILL; recusa se o pid não for mais um agente reconhecido ou se o início do processo mudou (`--start`).
- **Linha de comando**: só o programa e as opções saem no JSON (o `claude -p` carrega o prompt inteiro nos argumentos).
- **Sem o ollama, PROCESSOS some** (o portão do módulo troca as telas pelo "como subir"). Os agentes continuam no `lw ai status --json`. Mostrar agentes sem ollama pede mudar o portão (`ready` do gancho); não mexi.
- **Pasta dos modelos**: `systemctl show ollama -p Environment` (só leitura); sem `OLLAMA_MODELS`, `HOME/.ollama/models` do serviço; sem serviço, `~/.ollama/models`. `EnvironmentFile=` não é lido.

## Noite de 2026-11-28 (pendências pequenas: greeter, Waybar, PATH, jogos, nvim, lw:)

### Decidido sem confirmar

- **A sua lista de jogos não foi copiada para `~/.config/lw/`** (o modo noturno não mexe no `~/.config` real). Até rodar `mkdir -p ~/.config/lw && git show fb56a49:extras/games-list.json > ~/.config/lw/games-list.json`, JOGOS mostra a lista e o mistério vazios.
- **Lista de jogos:** o padrão de `games.compat_list` virou `~/.config/lw/games-list.json`; sem esse arquivo vale o exemplo vazio `extras/games-list.json` (só as `categories` ficaram). Um caminho escolhido no `config.toml` que não existe continua dando erro, como antes.
- **Greeter:** o `config/greeter/greeter.toml` do repositório continua com `lucas`; quem troca pelo usuário atual é o `python3 scripts/install.py --greeter` (a dica no fim do `--apply` traz o `sudo install`). O `restore_greeter.sh` pega o usuário do `$SUDO_USER` e se recusa a rodar sem ele (root direto, sem sudo), antes de mudar qualquer coisa.
- **Waybar:** as cópias com os caminhos certos ficam em `$XDG_RUNTIME_DIR/lw-waybar/` e são refeitas a cada `session.py`. Editar `config/waybar/*` e mandar a Waybar recarregar (SIGUSR2) não pega a edição até a próxima sessão (ou `Super+Ctrl+Alt+B`).
- **fish:** `fish_add_path -P ~/.local/bin` (mexe só no `PATH` da sessão, não grava variável universal).
- **"rice:" → "lw:"** também em "atalho do LW:" (ATALHOS) e "lw exited … without JSON" (`RiceCommand.qml`). Os nomes internos (`rice.py`, `Theme.rice`, `rice-integration.lua`, o apelido `rice`) ficaram.

### Achado e não mexido

- **A lista antiga continua no histórico do git** e também em `docs/lw-jogos-prototype.html` (protótipo, de onde ela saiu). Os requisitos por jogo em `extras/compat-data.json` ficaram: são dados de hardware, não a lista.
- **`/home/lucas` em outros arquivos que não passam pelo `render()`:** `config/waypaper/config.ini` e o `rice-minimal.desktop` passam (install.py); o `scripts/test_adaptive_session.py:96` continua fixo (fora da suíte).
