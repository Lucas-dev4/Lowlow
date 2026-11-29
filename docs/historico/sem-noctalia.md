> **Migração cancelada em 2026-11-28; só a S2 (variáveis NVIDIA no ~/.config/uwsm/env) ficou.**
> S3 aplicada e desfeita; só a S2 ficou. O Noctalia continua sendo o shell (e o único agente de polkit);
> o módulo MENUS foi removido e a barra do Noctalia fica desligada (`bar.default.enabled = false`).

# LW sem Noctalia — inventário e plano de troca

Levantado em 2026-11-28, só com leitura (branch `noite`, base `2f8e189`). Nenhum código foi alterado.
Fontes: `grep` no repo; na sessão real, `ps`, `busctl --user/--system`, `pacman -Q/-Qi/-Ql`, `strings /usr/bin/noctalia`,
`noctalia msg status|config-get` (só leitura), `~/.config/noctalia/config.toml`, `~/.local/state/noctalia/settings.toml`,
`~/.config/hypr/**/*.lua`, `/etc/greetd/config.toml`, `/etc/xdg/autostart/`.

Versões: `noctalia 5.6.0`, `noctalia-greeter 1.7.1`, `cachyos-hypr-noctalia 1.2.6`, `quickshell 0.3.2`, `hypridle 0.1.8`, `hyprpaper 0.8.5`.

---

## 1. O que o repo usa do Noctalia

### 1.1 Código Python (`extras/`, `scripts/`)

| Arquivo:linha | O que usa | Para quê |
|---|---|---|
| `extras/theme/theme.py:2,5` | comentário de topo | o tema é a "ponte Waypaper/Noctalia" |
| `extras/theme/theme.py:36-37` | `GREETER_SETTLE`, `$XDG_RUNTIME_DIR/noctalia-greeter-sync` | espera a animação da paleta; pasta de envio ao greeter |
| `extras/theme/theme.py:59-61` | `noctalia msg wallpaper-get` | wallpaper mostrado agora (Waypaper é a reserva) |
| `extras/theme/theme.py:175,191,357` | comentários | acento vivo também para o Noctalia |
| `extras/theme/theme.py:460-481` | gera `noctalia.json` (paleta `dark` + `terminal`) e `lockscreen.toml` | cores do Noctalia e do bloqueio |
| `extras/theme/theme.py:528-541` | grava `~/.config/noctalia/rice-lock.toml` e `palettes/RiceMinimal.json`; `noctalia msg config-reload` | aplica a paleta no Noctalia |
| `extras/theme/theme.py:562-568` | `noctalia msg bar-hide` | o reload do Noctalia reaparece a barra dele; esconde de novo |
| `extras/theme/theme.py:616-627` | `noctalia msg wallpaper-set` | **quem desenha o wallpaper é o Noctalia** |
| `extras/theme/theme.py:632-656` | `noctalia msg greeter-sync`; lê `current/noctalia.json` | envia o tema para a tela de login |
| `extras/theme/theme.py:676` | `noctalia msg wallpaper-get` | confere se o wallpaper pegou |
| `extras/theme/profiles.py:4,21,77,88,96` | `noctalia msg config-get/config-set` | perfis Minimal/Refined (animações do Noctalia) |
| `extras/lockscreen.py:1-2,16-17` | `~/.config/noctalia`, `~/.local/state/noctalia/settings.toml` | aparência do bloqueio (só visual) |
| `extras/lockscreen.py:91,309-318` | `noctalia msg status` (`locked`), `noctalia msg session lock` | estado e teste real do bloqueio (`lock-trial`) |
| `extras/lockscreen.py:179-262,302` | `noctalia config validate`, `config-reload` | valida e aplica as chaves visuais |
| `extras/rice.py:70,76` | textos "Existing secure locker: Noctalia" | TUI do `lw` |
| `extras/cli.py:56-57` | `noctalia msg notification-show LW …` | aviso de atalho (`warn`) |
| `extras/cmd_system.py:175` | comentário (só dark) | — |
| `extras/cmd_system.py:250` | linha `noctalia <chave>` na comparação de perfis | tela PROFILE |
| `extras/cmd_system.py:298-303` | `greeter_sync` → erro "Noctalia did not accept" | `lw greeter sync` |
| `extras/doctor.py:158` | comentário sobre o `qs` do `noctalia-qs` | — |
| `extras/doctor.py:200-201` | `noctalia msg status`, `noctalia config validate` | linhas "Noctalia services/config" |
| `extras/doctor.py:206` | `noctalia msg config-get lockscreen` | linha "Native screen locker" |
| `extras/doctor.py:217` | `noctalia msg wallpaper-get` | linha "Current wallpaper" |
| `extras/doctor.py:228-233` | `gtk.css` → `noctalia.css`, `qt5ct/qt6ct` → `colors/noctalia.conf` | GTK/Qt seguem os templates do Noctalia |
| `extras/menus.py:7-9` | comentário: outro dono de `org.freedesktop.Notifications` | — |
| `extras/menus.py:675-676` | `noctalia msg session lock` (senão `loginctl lock-session`) | BLOQUEAR do painel |
| `extras/menus.py:773-797` | lê `[notification] enable_daemon` do `config.toml` do Noctalia | passo "noctalia" da troca em `lw menu status` |
| `extras/devices.py:8,108,113,117` | textos "troque no Noctalia", "volume … ficam no Noctalia" | DISPOSITIVOS não faz volume nem saída padrão |
| `extras/bluetooth.py:202` | `PIN_HINT` "pareie pelo Bluetooth do Noctalia" | erro de pareamento com PIN |
| `scripts/session.py:2,22-28` | espera `noctalia msg status` antes de subir a Waybar | autostart |
| `scripts/session.py:46,60` | `noctalia msg bar-hide/bar-show` | a barra do Noctalia é a reserva da Waybar |
| `scripts/restore.py:115` | `noctalia msg config-reload` | restauração |
| `scripts/install.py:147-148` | `qt5ct/qt6ct color_scheme_path=…/colors/noctalia.conf` | Qt segue o Noctalia |
| `scripts/install.py:228-232` | cria `~/.config/noctalia/palettes/RiceMinimal.json` | instalação |
| `scripts/prints.py:6,20,129-130` | lê a paleta do Noctalia; `noctalia` na lista de comandos bloqueados | prints |
| `scripts/restore_greeter.sh:10,20,27-28` | `/var/lib/noctalia-greeter`, `noctalia-greeter passwordless-sync` | greeter (sudo, do usuário) |
| `scripts/test_session.py`, `test_adaptive_session.py:68,107`, `test_refined_session.py:50-64` | `wallpaper-get/set`, `status`, `panel-toggle launcher` | testes ao vivo (não rodar) |

### 1.2 GUI (`gui/`)

| Arquivo:linha | O que usa |
|---|---|
| `gui/Theme.qml:18` | lê a paleta em `~/.config/noctalia/palettes/RiceMinimal.json` (**a cor de toda a janela vem daí**) |
| `gui/Music.qml:51,154,159` | volume do MÚSICA: `noctalia msg volume-up/volume-down/volume-mute` (mesmo OSD do `SUPER+=/−`) |
| `gui/screens/ShortcutWords.js:74,155-167` | frases do COMANDO viram `noctalia msg <sub>` (`noct`, `noctPrefix`) |
| `gui/screens/DoctorScreen.qml:31` | regex põe "Noctalia" em SERVICES |
| `gui/screens/PaletteScreen.qml:157` | texto "Kitty, Waybar e Noctalia… só dark" |
| `gui/reveal/shell.qml:12` | conta que o Noctalia já pôs o wallpaper por baixo |
| `gui/devices/DevicesScreen.qml:3,137,424` | textos "Volume … ficam no Noctalia", "pareie pelo Bluetooth do Noctalia" |
| `gui/menus/MenusScreen.qml:3-4,69,100` | cartão "A TROCA DO NOCTALIA" |

### 1.3 Configs, manifestos e dependências

| Arquivo:linha | O que diz |
|---|---|
| `modules/system/module.toml:28-33` | `qs` ← `quickshell`, `conflicts = ["noctalia-qs"]` |
| `modules/system/module.toml:41-47` | **dependência obrigatória** `noctalia`, `conflicts = ["noctalia-shell", "noctalia-shell-git"]`, "troca o wallpaper, bloqueia a tela e recebe o tema" |
| `modules/devices/module.toml:3` | "Volume, saída padrão e o Bluetooth com PIN ficam no Noctalia" |
| `modules/menus/module.toml:3,7` | menus "no lugar dos do Noctalia" |
| `config/autostart/rice-minimal.desktop:4` | "Waybar with Noctalia fallback" |
| `config/greeter/greeter.toml:1-2` | config do `noctalia-greeter` (instalado em `/var/lib/noctalia-greeter/`) |
| `config/hypr/*.lua` | **nenhuma** referência (os atalhos do Noctalia estão no `~/.config/hypr` real, seção 2.3) |

### 1.4 Testes e docs

- Testes que citam `noctalia` (contagem de linhas): `tests/test_cli_json.py` 30, `test_adaptive.py` 6, `test_rice_final.py` 4, `test_gui.py` 3, `test_modules.py` 3, `test_setup.py` 3, `test_profiles.py` 2, `test_install.py` 1, `test_restore.py` 1. Cada sessão de migração ajusta os do que mexer.
- Docs: `docs/modulos.md:85,209,229,344` (exemplo de `conflicts`, dependências obrigatórias, exceção "`noctalia` (volume)" no fluxo do MÚSICA); `modules/system/README.md:31,240,273,275`; `modules/devices/README.md:13,44,168`; `modules/menus/README.md:3,11-19,79,158-227` (a troca manual); `extras/theme/README.md:25,58,80,88`; `extras/wallpapers/README.md:41`; `README.md:384` (créditos); `RICE-FINAL.md`, `PHASE4.md`, `SESSOES.md`, `docs/teste-vm.md`, `docs/terminal.md`, protótipos HTML (só texto).

---

## 2. O que o Noctalia faz na sessão real

### 2.1 Processos e nomes no D-Bus (lidos em 2026-11-28)

- `noctalia` PID 1033, filho do `Hyprland` (aberto por `~/.config/hypr/config/autostart.lua:6`, `hl.exec_cmd("noctalia")`).
- No barramento da sessão ele é dono de: `org.freedesktop.Notifications`, `org.freedesktop.ScreenSaver`, `org.kde.StatusNotifierWatcher`, `dev.noctalia.Mpris`, `dev.noctalia.Debug`.
- No barramento do sistema tem 3 conexões (`:1.37`, `:1.38`, `:1.45`): polkit, BlueZ, logind/NetworkManager (ver 2.2).
- `noctalia msg status` → `barVisible: false` (a barra dele fica escondida; a Waybar é a barra), `locked: false`.
- Do lado: `blueman-applet` e `blueman-tray` (PID 1155/1358, por `/etc/xdg/autostart/blueman.desktop`), `qs … gui/menus.qml` (os MENUS do LW já no ar, PID 78864, **sem** o servidor de notificações), `waybar` (via `scripts/session.py`), `hypridle` instalado e **parado**, `hyprpaper` instalado e **parado**, nenhum `hyprlock`, nenhum agente de polkit além do `pkttyagent` da fila noturna.

### 2.2 Funções, inclusive as invisíveis

Confirmadas pela config e pelos símbolos do binário (`strings /usr/bin/noctalia`).

| # | Função | Prova | Hoje |
|---|---|---|---|
| F1 | **Agente de polkit** (janela de senha do `pkexec`/apps) | `polkit_agent = true` em `config.toml`; `/org/noctalia/PolkitAuthenticationAgent` | ativo, é o único agente gráfico (no terminal, só o `pkttyagent` aberto por quem chamou) |
| F2 | **Agente de PIN do Bluetooth** | `org.bluez.Agent1`, `RegisterAgent`, `RequestPinCode`, `RequestPasskey` | ativo; o `blueman-applet` também registra agente. Qual é o padrão no BlueZ **não deu para ver** sem mexer |
| F3 | **Agente de senha do Wi-Fi** (NetworkManager) | `org.freedesktop.NetworkManager.SecretAgent`, `GetSecrets` | ativo; a máquina está no cabo (`ethernet:connected`), quase não usa |
| F4 | **Servidor de notificações** + histórico + "não perturbe" + sons | dono de `org.freedesktop.Notifications`; `notification.enable_daemon = true`; `audio.enable_notification_sounds = true`; histórico em `~/.local/state/noctalia/notification_history.enc` | ativo |
| F5 | **Bloqueio de tela** (`ext-session-lock`, PAM, digital) | `lockscreen.enabled = true`, `fingerprint = true` (o `fprintd` não está instalado, então só senha); visual em `rice-lock.toml` | ativo (`SUPER+L`) |
| F6 | **Bloquear quando o logind pede** (`loginctl lock-session`) | `org.freedesktop.login1.Session`, "ignoring Unlock signal not sent by logind" | ativo — é por isso que o fallback do `lw menu power lock` funcionaria hoje |
| F7 | **Bloquear antes de suspender** | `lockscreen.lock_before_suspend = true`; monitora `PrepareForSleep` | ativo (invisível: sem ele, a máquina acorda desbloqueada) |
| F8 | **Idle** (bloquear / desligar tela / suspender por tempo) | `idle.behavior.*.enabled = false` (600 s / 900 s configurados mas desligados) | **desligado** |
| F9 | **Inibir o idle** para quem pede (vídeo no Firefox, jogos) | dono de `org.freedesktop.ScreenSaver`; `caffeine-*` | ativo, mas sem efeito porque F8 está desligado |
| F10 | **OSD** de volume, mic, brilho, mídia, Bluetooth, teclas de trava | `osd.enabled = true`, `kinds.*` | ativo nas teclas do 2.3 |
| F11 | Volume / mic / mudo | `volume-*`, `mic-*` | ativo (`SUPER+=/−`, teclas XF86, MÚSICA) |
| F12 | Brilho | `brightness-*`; `enable_ddcutil = false` | provavelmente **sem efeito**: monitor único `HDMI-A-1`, sem backlight; só funcionaria com ddcutil |
| F13 | Teclas de mídia (MPRIS) | `media toggle/next/previous`; dono de `dev.noctalia.Mpris` | ativo |
| F14 | **Wallpaper** (desenha o fundo, transições) | `wallpaper.enabled = true`; Waypaper com `backend = none`; `theme.py:616-627` | ativo, é o único que desenha o fundo |
| F15 | Tema: paleta própria + **templates GTK3/GTK4/Qt/KDE/btop/alacritty** | `theme.templates.builtin_ids`; `doctor.py:228-233` | ativo; GTK e Qt só mudam de cor por ele |
| F16 | Envio do tema para o greeter | `noctalia msg greeter-sync` (`auto_sync = false`; o LW manda por `lw greeter sync`) | ativo sob demanda |
| F17 | Barra | `bar.default` (lançador, relógio, sysmon, mídia, **tray, notificações**, rede, volume, sessão) | escondida; é a reserva da Waybar (`scripts/session.py`) |
| F18 | **Bandeja (tray)** | dono de `org.kde.StatusNotifierWatcher` | o watcher está ativo, mas a barra dele está escondida e a Waybar não tem `tray`: os ícones (blueman-tray) **não aparecem em lugar nenhum hoje** |
| F19 | Lançador e emoji | `SUPER+Espaço`, `SUPER+.` | ativo |
| F20 | Central de controle e notificações | `SUPER+X`, `SUPER+A` | ativo |
| F21 | Menu de sessão (bloquear, sair, suspender, reiniciar, desligar) | `SUPER+CTRL+Espaço`; `shell.session.actions` | ativo |
| F22 | Troca de janelas | `SUPER+Tab` (`ALT+Tab` já é do Hyprland) | ativo |
| F23 | Histórico da área de transferência | `SUPER+V`; `~/.local/state/noctalia/clipboard/` | ativo |
| F24 | Capturas de tela → `swash` | `Print`, `SUPER+Print`; `shell.screenshot.pipe_command` | ativo |
| F25 | Janela de configurações | `SUPER+Z` | ativo |
| F26 | Luz noturna, perfis de energia, layout de teclado, DPMS, Wi-Fi/BT liga-desliga | `nightlight.enabled = false`; `power-set`; etc. | luz noturna desligada; o resto só por IPC/painel |
| F27 | Sons de energia e de captura | `enable_power_sounds`, `enable_screenshot_sounds` | ativo |

### 2.3 Atalhos do Hyprland real que chamam o Noctalia

Todos em `~/.config/hypr/config/binds.lua` (fora do repo; `local noctCall = "noctalia msg "` na linha 2):
`:30` SUPER+Tab · `:70-71` SUPER+−/= · `:87` SUPER+Z · `:88` SUPER+X · `:89` SUPER+Espaço · `:90` SUPER+. · `:91` SUPER+L · `:92` SUPER+CTRL+Espaço · `:99-102` volume/mudo/mic · `:105-108` mídia · `:111-112` brilho · `:120-121` Print · `:124` SUPER+V · `:127` SUPER+A.
Também: `autostart.lua:6` (`noctalia`), `windowrules.lua:56,120-122` (regras das janelas e camadas `noctalia-*`; inofensivas sem ele).

### 2.4 Pacotes amarrados

- `cachyos-hypr-noctalia` **depende** de `noctalia`: tirar um exige tirar o outro. Ele só instala `/etc/skel` e **`/etc/profile.d/Hyprland.sh`**, que exporta `GBM_BACKEND=nvidia-drm` e `EGL_PLATFORM=wayland` quando só há NVIDIA. **Esta máquina só tem `/sys/module/nvidia`** (sem amdgpu/i915): essas variáveis precisam existir em outro lugar antes de remover o pacote.
- `noctalia-greeter` (a tela de login, via `/etc/greetd/config.toml` → `noctalia-greeter-session`) tem o `noctalia` só como **opcional** ("wallpaper and palette sync"). Continua funcionando sem ele, com o último tema enviado.
- Já instalados e úteis: `hypridle`, `hyprpaper`, `hyprsunset`, `cliphist`, `brightnessctl`, `ddcutil`, `playerctl`, `wpctl`, `blueman`, `matugen`, `waypaper`, `power-profiles-daemon`. Do pacote cachyos também vêm `grim`, `slurp`, `swash`, `wl-clipboard`.
- Faltam: `hyprlock`, `hyprpolkitagent`.

### 2.5 Pendências da sessão 11B (`docs/pendencias.md:197-208`)

- **Bloqueio via `loginctl`**: `lw menu power lock` cai em `loginctl lock-session` sem o Noctalia, mas isso só bloqueia se alguém escutar o sinal (F6). Hoje quem escuta é o Noctalia; depois será o `hypridle` (`lock_cmd`).
- **Widget de notificações da barra**: só existe na barra do Noctalia (F17); a Waybar não tem. Vira um módulo `custom/` da Waybar lendo os MENUS.
- **Volume do MÚSICA**: `gui/Music.qml:154,159` chama `noctalia msg`; `docs/modulos.md:344` lista `noctalia` como exceção do fluxo ao vivo.
- Mais: `SUPER+Espaço`/`SUPER+CTRL+Espaço` ainda do Noctalia; `lw menu status` só entende `hl.bind` comentado, não `hl.unbind`.

---

## 3. Substituto e risco de faltar, função por função

Risco = o que acontece se a função sumir sem substituto. **Alto**: segurança ou sessão quebrada. **Médio**: algo do dia a dia para de funcionar. **Baixo**: conforto.

| # | Função | Substituto | Risco de faltar |
|---|---|---|---|
| F1 | Agente de polkit | **`hyprpolkitagent`** (pacote, serviço `systemd --user`) | **Alto**: apps que pedem senha de admin (Nemo, GParted, `pkexec`, atualizador) falham calados. No terminal sobra o `pkttyagent` |
| F2 | PIN do Bluetooth | **`blueman-applet`** (já roda); DISPOSITIVOS passa a mandar para o `blueman-manager` | Baixo: o blueman já é agente. Conferir com um pareamento de PIN real |
| F3 | Senha do Wi-Fi | `nmtui` (pergunta sozinho); opcional `network-manager-applet` | Baixo: a máquina está no cabo |
| F4 | Notificações | **MENUS** (`lw menu run`, servidor próprio, central `lw notif`); som opcional baixo (`paplay`, ≤ -30 dB) | Médio: `notify-send` e apps ficam sem aviso; `extras/cli.py:57` cai só no rodapé do LW |
| F5 | Bloqueio de tela | **`hyprlock`** (traz o próprio `/etc/pam.d/hyprlock`; o LW não toca em PAM); `lockscreen.py` passa a gerar `hyprlock.conf` com a paleta | **Alto**: sem bloqueio, ou um bloqueio que não destrava (preso na tela). Recuperação documentada antes: TTY + `hyprctl --instance 0 'keyword misc:allow_session_lock_restore 1'` e abrir o `hyprlock` de novo |
| F6 | Bloquear no `loginctl lock-session` | **`hypridle`** com `lock_cmd = pidof hyprlock \|\| hyprlock` | **Alto** para o BLOQUEAR do MENUS (vira botão que não faz nada) |
| F7 | Bloquear antes de suspender | **`hypridle`** com `before_sleep_cmd = loginctl lock-session`, `after_sleep_cmd = hyprctl dispatch dpms on` | **Alto**: acorda desbloqueado. Invisível — ninguém percebe até acontecer |
| F8 | Idle | `hypridle` **sem listeners** (igual a hoje: tudo desligado) | Nenhum hoje |
| F9 | Inibir idle | o `hypridle` escuta `org.freedesktop.ScreenSaver` sozinho | Nenhum hoje (idle desligado) |
| F10 | OSD | **MENUS** ganha um OSD (`lw menu osd volume|brilho|mic`, camada do `menus.qml`); antes disso, sem OSD | Baixo |
| F11 | Volume / mic / mudo | `wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+/-`, `set-mute … toggle`, `@DEFAULT_AUDIO_SOURCE@`; `Music.qml` usa o mesmo comando | Médio: teclas de volume e o VOL do MÚSICA param |
| F12 | Brilho | `ddcutil setvcp 10` para o HDMI (opcional, `brightnessctl` não serve sem backlight) | Nenhum (hoje provavelmente já não funciona) |
| F13 | Teclas de mídia | `playerctl play-pause/next/previous` | Baixo |
| F14 | Wallpaper | **`hyprpaper`** (já instalado; Waypaper com `backend = hyprpaper`, ou o `theme.py` chama `hyprctl hyprpaper`) | Médio: fundo preto; `theme.py` e o doctor falham no `wallpaper-set/get` |
| F15 | Paleta e templates GTK/Qt/btop | `theme.py` passa a escrever `gtk.css`, as cores do qt5ct/qt6ct e do btop (ou `matugen` com templates do repo, uma vez); `gui/Theme.qml` lê a paleta em `~/.local/state/rice-minimal/current/` | Médio: a cor da **janela do LW** depende do caminho em `Theme.qml:18`; GTK/Qt congelam na última cor (os arquivos ficam no disco) |
| F16 | Tema no greeter | sem substituto: o `noctalia-greeter` fica com a última aparência enviada; GREETER mostra "envio indisponível" | Baixo |
| F17 | Barra de reserva | Waybar só, com o `scripts/session.py` reiniciando-a (sem `bar-show`) | Baixo |
| F18 | Bandeja | módulo `tray` da Waybar (ela vira o watcher) | Baixo (hoje já invisível) |
| F19 | Lançador / emoji | **MENUS** lançador; emoji fica sem (pendência) | Médio para o lançador, baixo para o emoji |
| F20 | Central / notificações | **MENUS** painel e central | Médio |
| F21 | Menu de sessão | **MENUS** painel (`lw menu power`, já existe) | Médio |
| F22 | Troca de janelas | `ALT+Tab` do Hyprland já existe; `SUPER+Tab` pode apontar para o mesmo | Baixo |
| F23 | Área de transferência | `cliphist` (`wl-paste --watch cliphist store` no autostart) + lista no lançador dos MENUS | Baixo; o histórico do Noctalia fica no disco, não é migrado |
| F24 | Captura de tela | `grim -g "$(slurp)" - \| swash --stdin …` (mesmo `pipe_command` de hoje) | Baixo |
| F25 | Configurações do Noctalia | some (não há o que configurar) | Nenhum |
| F26 | Luz noturna, energia etc. | `hyprsunset` (desligado como hoje), `powerprofilesctl`; painel dos MENUS se quiser | Nenhum |
| F27 | Sons de energia/captura | nenhum | Nenhum |
| — | Variáveis NVIDIA do `cachyos-hypr-noctalia` | copiar `GBM_BACKEND`/`EGL_PLATFORM` para `~/.config/uwsm/env` (ou `hl.env` no `environment.lua`) **antes** de remover o pacote | **Alto**: o Hyprland pode não subir depois do login |

---

## 4. Ordem de migração

Uma sessão por linha, cada uma reversível sozinha e testada antes de seguir. Durante as sessões 1–7 o Noctalia **continua instalado e rodando**; cada troca desliga só a parte dele correspondente (pela config dele ou tirando o atalho), então dá para voltar comentando uma linha. Pacotes: o LW escreve o `sudo pacman -S …`, você roda. Atalhos e autostart do `~/.config/hypr` real: o LW gera um arquivo próprio (`config/hypr/rice-sem-noctalia.lua`, carregado por último) e você confere; o `binds.lua` só é comentado por você, com backup.

| Sessão | O que faz | Pronto quando |
|---|---|---|
| **S1 — Status no MENUS** | `lw menu funcoes --json` + cartão "SEM NOCTALIA" na tela MENUS (seção 5). Só leitura. Vem primeiro porque é o painel de controle das próximas | a tela lista F1–F27 com o estado de hoje; teste em `tests/test_cli_json.py` |
| **S2 — Ambiente NVIDIA** | copiar as duas variáveis do `/etc/profile.d/Hyprland.sh` para o ambiente da sessão do usuário; o doctor confere | `lw doctor` mostra `GBM_BACKEND` vindo do arquivo do usuário |
| **S3 — Polkit** | `sudo pacman -S hyprpolkitagent`; `systemctl --user enable --now hyprpolkitagent`; `polkit_agent = false` no Noctalia | `pkexec true` abre a janela do hyprpolkitagent; status F1 = ativo |
| **S4 — Bloqueio, idle e suspensão** | `sudo pacman -S hyprlock`; `lockscreen.py` gera `hyprlock.conf` com a paleta; `hypridle.conf` com `lock_cmd`, `before_sleep_cmd`, sem listeners; `SUPER+L` e `lw menu power lock` → `loginctl lock-session`; `lockscreen.enabled = false` e `lock_before_suspend = false` no Noctalia. Testar primeiro com o `lw lock-trial` adaptado e a receita de recuperação na mão | `loginctl lock-session` e uma suspensão real bloqueiam pelo hyprlock; F5/F6/F7/F8/F9 = ativo |
| **S5 — Volume, mídia e OSD** | atalhos de volume/mic/mídia → `wpctl`/`playerctl`; `Music.qml:154,159` → `wpctl` por um subcomando (`lw music system-volume`); OSD dos MENUS; tirar a exceção de `docs/modulos.md:344` | teclas e VOL do MÚSICA mexem o mesmo número; F10/F11/F13 = ativo |
| **S6 — Wallpaper e tema** | `theme.py` aplica por `hyprpaper`; Waypaper `backend = hyprpaper`; templates GTK/Qt/btop gerados pelo LW; `Theme.qml:18` lê a paleta do state do LW; `lockscreen`, `profiles` e doctor sem `noctalia msg`; GREETER avisa "envio indisponível" | trocar o wallpaper muda fundo, LW, Kitty, GTK e Qt com o Noctalia **parado** (`theme.wallpaper.enabled = false` nele) |
| **S7 — Menus e barra** | a troca do `modules/menus/README.md` (notificações, `SUPER+Espaço`, `SUPER+CTRL+Espaço`, `SUPER+A`, `SUPER+X`); `cliphist` + `SUPER+V`; `Print` → `grim`/`slurp`/`swash`; Waybar com `tray` e `custom/notificacoes`; `session.py` sem `bar-hide/bar-show`; DISPOSITIVOS e Bluetooth com os textos novos (blueman); `cli.py:57` → `notify-send` | com o Noctalia **fechado à mão** (`pkill noctalia`, sem tirar do autostart), todas as linhas do status ficam ativas; uma sessão inteira de uso sem ele |
| **S8 — Fora das dependências** | tirar `noctalia` de `modules/system/module.toml:41-47` (entram `hyprlock`, `hypridle`, `hyprpaper`, `hyprpolkitagent`, `cliphist` onde couber), sem os `conflicts` de `noctalia-shell*`; `lw setup` sem os conflitos do Noctalia; testes e READMEs (`modules/system`, `devices`, `menus`, `extras/theme`, `wallpapers`) sem "Noctalia"; `autostart.lua:6` comentado por você; por fim `sudo pacman -Rns noctalia cachyos-hypr-noctalia` | `lw setup` e `lw doctor` limpos num HOME temporário sem `noctalia`; login novo sem ele; suíte verde |

Fica de fora de propósito: o `noctalia-greeter` (é a tela de login — PAM, greetd e `/etc` não são do LW). Trocar o greeter, se um dia for preciso, é outra decisão.

---

## 5. Tela de status no MENUS: "SEM NOCTALIA"

**Subcomando** (sessão S1): `lw menu funcoes --json`, só leitura, no `extras/menus.py`.

```json
{"ok": true, "action": "menu funcoes", "data": {
  "noctalia": {"running": true, "pid": 1033, "installed": true},
  "items": [
    {"id": "polkit", "funcao": "Senha de administrador (polkit)",
     "antes": "Noctalia", "substituto": "hyprpolkitagent",
     "estado": "faltando", "detalhe": "hyprpolkitagent não instalado; o Noctalia ainda é o agente",
     "sessao": "S3"}
  ]}, "warnings": []}
```

**Estados** (um por linha, nesta ordem de gravidade):
- `erro` — o substituto está lá mas não funciona (serviço `failed`, config inválida, dois donos do mesmo nome no D-Bus, comando que sai ≠ 0).
- `faltando` — nem o substituto nem o Noctalia fazem a função (ex.: Noctalia fechado e `hyprlock` ausente). É a linha vermelha.
- `noctalia` — ainda é o Noctalia quem faz (o estado de hoje para quase tudo).
- `ativo` — o substituto faz e o Noctalia não.
- `desligado` — função que você deixou desligada (idle, luz noturna, emoji); não conta como falta.

**Como cada linha é conferida** (só leitura, cada uma com limite de tempo, como o `lw menu status`):

| Linha | Conferência |
|---|---|
| polkit | `systemctl --user is-active hyprpolkitagent`; `polkit_agent` no `config.toml` do Noctalia |
| PIN Bluetooth | processo `blueman-applet` |
| senha Wi-Fi | `nmtui` presente (ou `nm-applet` rodando) |
| notificações | dono de `org.freedesktop.Notifications` (já existe em `menus.bus_owner()`) |
| bloqueio | `hyprlock` presente + `hyprlock.conf` gerado; `lockscreen.enabled` no Noctalia |
| bloquear no logind / antes de suspender | `hypridle` rodando + `lock_cmd`/`before_sleep_cmd` no `hypridle.conf` |
| idle / inibir | `hypridle` rodando; dono de `org.freedesktop.ScreenSaver` |
| volume, mídia, brilho | os atalhos (`hyprctl binds -j`) apontam para `wpctl`/`playerctl`, não para `noctalia msg` |
| OSD | parte `osd` dos MENUS no ar |
| wallpaper | `hyprpaper` rodando e `hyprctl hyprpaper listactive` com o arquivo do Waypaper |
| tema GTK/Qt | os arquivos do doctor (`doctor.py:228-233`) apontam para o LW |
| lançador, painel, central | já existem em `lw menu status` (reaproveita) |
| bandeja, área de transferência, captura | Waybar com `tray`; `wl-paste --watch cliphist` rodando; atalho `Print` |
| ambiente NVIDIA | `GBM_BACKEND` no ambiente do Hyprland (`/proc/<pid do Hyprland>/environ`) e a origem dele |
| greeter | sempre `desligado` depois da S6 ("envio do tema indisponível") |

**Na tela** (`gui/menus/MenusScreen.qml`, seguindo `docs/prototipos/lw-menus.html`): o cartão "A TROCA DO NOCTALIA" vira "SEM NOCTALIA", uma linha por função — `FUNÇÃO · SUBSTITUTO · ESTADO` com a tag `[ OK ]`, `[ -- ]`, `[FAIL]`, como no doctor — e embaixo "o Noctalia pode sair: sim/não (n linhas faltando)". Nada na tela instala, liga ou muda; cada linha mostra o `sudo pacman -S …` ou o passo do README para você rodar. Teste novo em `tests/test_cli_json.py` com HOME temporário e D-Bus/processos simulados, cobrindo os cinco estados.

---

## 6. Decisões tomadas sem confirmar (a mais conservadora)

- O `noctalia-greeter` fica; só o envio do tema para ele some.
- Idle continua desligado depois da troca (o `hypridle` entra só para F6, F7 e F9).
- A ordem começa pela tela de status e pelo ambiente NVIDIA, antes de qualquer troca de função.
- O Noctalia só sai do autostart e dos pacotes na última sessão, depois de um dia inteiro de uso com ele fechado.
- Qual agente de Bluetooth é o padrão hoje (Noctalia ou blueman) não foi verificado; S7 confere com um pareamento de PIN real antes de mudar os textos.
- O histórico de notificações e da área de transferência do Noctalia (`~/.local/state/noctalia/`) não é migrado nem apagado.
