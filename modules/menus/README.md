# MENUS

Lançador de apps, painel rápido e central de notificações do LW, no lugar dos do Noctalia. Para quem quer os três menus com a cara do LW e a lógica no `lw`.

Abre com `lw menus` (a seção na janela). Vem desligado; liga com `lw modules enable menus`. Os menus em si sobem com `lw menu run`.

![MENUS](../../docs/prints/menus-secao.png)

## O que faz

Os três menus não moram na janela do LW: são um segundo Quickshell (`gui/menus.qml`), aberto por `lw menu run`, que fica no ar mesmo com o LW fechado. Ele só desenha; o que buscar, o que abrir, o estado do painel e o histórico vêm de `lw menu …`. A seção MENUS da janela mostra se esse processo está no ar, quem é o servidor de notificações agora e, no cartão SEM NOCTALIA, quem faz hoje cada função que o Noctalia fazia (o plano inteiro está em `docs/sem-noctalia.md`).

Só existe um servidor de notificações por vez. Se outro programa já tem o nome `org.freedesktop.Notifications` (o Noctalia, hoje), `lw menu run` abre os menus **sem** o servidor e avisa. Nada no módulo mexe no Noctalia, nos atalhos do Hyprland nem no autostart: a troca é à mão, pelo passo a passo abaixo.

## Telas

### MENUS (na janela do LW)

Quatro cartões (o processo, o atalho do lançador, o do painel e quem serve as notificações), o cartão SEM NOCTALIA e os atalhos de hoje que usam `SUPER+Espaço` ou `SUPER+CTRL+Espaço` (lidos de `~/.config/hypr`, sem escrever nada).

O cartão SEM NOCTALIA tem uma linha por função do Noctalia (F1 a F27 do plano, mais as variáveis da NVIDIA): `[ OK ]` o substituto já faz, `[ -- ]` o Noctalia ainda faz (ou a função está desligada de propósito), `[FAIL]` ninguém faz ou o substituto está lá e não funciona. Embaixo de cada linha pendente vem o passo para você rodar: o `sudo pacman -S …` ou a sessão do plano. No fim, "o Noctalia pode sair: sim/não". As linhas marcadas como opcionais (tema na tela de login, emoji, janela de configurações do Noctalia, sons) não têm substituto e não travam esse "sim". Nada no cartão instala, liga ou muda alguma coisa; ele se relê a cada 15 segundos e no `r`.

**Exemplo:** instalei o `hyprpolkitagent` e liguei o serviço: abro `lw menus`, aperto `r`; a linha "Senha de administrador (polkit)" passa de `[ -- ]` para `[ OK ]` assim que `polkit_agent = false` estiver no Noctalia (com os dois ligados, ela fica em `[FAIL]`, "dois agentes de polkit"). A barra lateral conta `sem noctalia 3/25`.

### Lançador

Busca apps (os `.desktop` do sistema), comandos do `lw` e arquivos. O que você mais abriu aparece em RECENTES. Prefixos mudam a busca: `>` roda um comando, `=` faz uma conta, `/` procura arquivo, `!` busca na web.

![Lançador](../../docs/prints/menus-lancador.png)

**Exemplo:** quero o Firefox: `SUPER+Espaço`, escrevo `fi`, `⏎`. Para saber quanto é 2^10: `=2^10`, e o `⏎` copia `1024`.

### Painel rápido

Wi-Fi, Bluetooth, não perturbe, luz noturna, microfone e modo jogo em botões; volume, brilho e a saída de áudio; o que toca no cliamp; bateria, rede e tempo ligado; bloquear, suspender, reiniciar e desligar.

![Painel rápido](../../docs/prints/menus-painel.png)

**Exemplo:** vou jogar: `SUPER+CTRL+Espaço`, setas até "Modo jogo", `espaço`. As animações do Hyprland desligam e o não perturbe liga; desligar o modo jogo devolve os dois como estavam.

Reiniciar e desligar só valem segurando o botão 1 s, para não ir num clique sem querer.

### Central de notificações

O histórico agrupado por app, o mais novo em cima, com o não perturbe. As notificações também aparecem como toasts no canto, que somem depois de `toast_seconds`; a crítica fica até fechar e passa mesmo com o não perturbe.

![Central](../../docs/prints/menus-central.png)

**Exemplo:** saí da mesa e quero ver o que chegou: `lw menu center` (ou `n` na seção MENUS). `c` limpa tudo; o `×` de um grupo limpa só aquele app.

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `s` | seção MENUS | sobe os menus (`lw menu run`) |
| `x` | seção MENUS | para os menus |
| `l` / `p` / `n` | seção MENUS | abre o lançador / o painel / a central |
| `r` | seção MENUS | relê o estado |
| `↑↓` ou `Ctrl+J/K` | lançador | move |
| `⏎` | lançador | abre (conta: copia o resultado) |
| `Ctrl+⏎` | lançador | abre o arquivo no editor |
| `Alt+⏎` | lançador | abre a pasta do arquivo |
| `←→↑↓` ou `hjkl` | painel | move entre os botões |
| `espaço` ou `⏎` | painel | liga/desliga o botão |
| `-` / `+` | painel | volume |
| `d` | central | não perturbe |
| `c` | central | limpa tudo |
| `Esc` | qualquer menu | fecha |

`SUPER+Espaço` e `SUPER+CTRL+Espaço` só abrem os menus depois da troca dos atalhos (abaixo).

## Comandos `lw`

Quem faz hoje cada função do Noctalia (só lê: processos, nomes no D-Bus, `systemctl --user is-active`, os `.lua` de `~/.config/hypr` e `noctalia msg config-get`). Estados, do mais grave ao menos: `erro`, `faltando`, `noctalia`, `ativo`, `desligado`; `pode_sair` só é `true` sem nenhuma linha não opcional em `erro`, `faltando` ou `noctalia`:

```sh
lw menu funcoes --json
```

```json
{"ok": true, "action": "menu funcoes", "data": {"noctalia": {"running": true, "pid": 1033, "installed": true}, "items": [{"id": "polkit", "f": "F1", "funcao": "Senha de administrador (polkit)", "antes": "Noctalia", "substituto": "hyprpolkitagent", "estado": "noctalia", "detalhe": "hyprpolkitagent não instalado; o Noctalia ainda faz", "sessao": "S3", "opcional": false, "passo": "sudo pacman -S --needed hyprpolkitagent"}, …], "pode_sair": false, "pendentes": 23, "prontas": 2, "total": 25}, "warnings": []}
```

O processo está no ar? Quem serve as notificações? O que falta da troca (só lê):

```sh
lw menu status --json
```

```json
{"ok": true, "action": "menu status", "data": {"running": false, "pids": [], "owner": {"pid": 1033, "program": "noctalia"}, "ours": false, "parts": {"launcher": true, "panel": true, "notifications": true}, "binds": […], "switch": [{"id": "noctalia", "done": false, "text": "noctalia ainda é o servidor de notificações"}, …]}, "warnings": []}
```

Sobe e para o processo dos menus:

```sh
lw menu run
```

```sh
lw menu stop
```

Abre ou fecha cada menu (sobe o processo antes, se preciso). São esses que vão nos atalhos:

```sh
lw menu launcher
```

```sh
lw menu panel
```

```sh
lw menu center
```

O que o lançador mostra para um texto, e abrir um item (`--how editor` ou `folder` para arquivo):

```sh
lw menu search =2^10 --json
```

```json
{"ok": true, "action": "menu search", "data": {"mode": "CONTA", "query": "2^10", "items": [{"id": "calc:2^10", "title": "2^10", "preview": {"kind": "CONTA", "big": "1024", …}, "group": "RESULTADO"}]}, "warnings": []}
```

```sh
lw menu open app:firefox.desktop
```

O estado do painel e as mudanças (`wifi`, `bluetooth`, `dnd`, `night`, `mic`, `game` com `on`/`off`; `volume` e `brightness` com número; `sink` com o nome da saída):

```sh
lw menu quick --json
```

```sh
lw menu set dnd on
```

```sh
lw menu media toggle
```

Energia (reiniciar e desligar pedem `--yes`):

```sh
lw menu power lock
```

```sh
lw menu power poweroff --yes
```

O histórico de notificações:

```sh
lw menu notif list --json
```

```json
{"ok": true, "action": "menu notif list", "data": {"dnd": true, "total": 3, "groups": [{"app": "JOGOS", "count": 1, "items": […]}, …]}, "warnings": []}
```

```sh
lw menu notif clear --app cliamp
```

## Trocar o Noctalia pelos menus

O LW não faz nenhum destes passos; faça na ordem e confira com `lw menu status` (ou na seção MENUS).

1. Ligar o módulo:

```sh
lw modules enable menus
```

2. Tirar o servidor de notificações do Noctalia. Em `~/.config/noctalia/config.toml`:

```toml
[notification]
enable_daemon = false
```

E reiniciar o Noctalia (ou sair e entrar de novo na sessão). `lw menu status` deve dizer "nenhum outro servidor de notificações".

3. Trocar os atalhos. Em `~/.config/hypr/config/binds.lua`, comente as linhas de `mainMod .. " + Space"` e `mainMod .. " + CONTROL + Space"` (com `--` na frente) e ponha no lugar:

```lua
hl.bind("SUPER + Space", hl.dsp.exec_cmd("lw menu launcher"))
hl.bind("SUPER + CONTROL + Space", hl.dsp.exec_cmd("lw menu panel"))
```

4. Subir os menus com a sessão. Em `~/.config/hypr/config/autostart.lua`, junto dos outros `hl.exec_cmd`:

```lua
hl.exec_cmd("lw menu run")
```

5. Subir agora, sem reiniciar a sessão:

```sh
lw menu run
```

Para voltar: desfaça os passos 2 a 4 e rode `lw menu stop`.

### Senha de administrador (polkit)

Quem abre a janela de senha do `pkexec` e dos apps passa a ser o `hyprpolkitagent`. O polkit aceita um agente por sessão, então o do Noctalia sai antes de o novo subir. A linha "Senha de administrador (polkit)" da tela SEM NOCTALIA mostra o próximo passo.

1. Instalar:

```sh
sudo pacman -S --needed hyprpolkitagent
```

2. Guardar a config atual do Noctalia (o `config-set` grava em `~/.local/state/noctalia/settings.toml`):

```sh
cp -a ~/.local/state/noctalia/settings.toml ~/.local/state/noctalia/settings.toml.antes-polkit
```

3. Tirar o agente do Noctalia e ligar o novo com a sessão:

```sh
noctalia msg config-set shell.polkit_agent false && systemctl --user enable --now hyprpolkitagent
```

4. Conferir: a linha fica `[ OK ]` e este comando abre a janela do `hyprpolkitagent`:

```sh
pkexec true
```

Para voltar:

```sh
systemctl --user disable --now hyprpolkitagent && noctalia msg config-set shell.polkit_agent true
```

## Dependências

Obrigatória, o Quickshell (já vem com o LW):

```sh
sudo pacman -S --needed quickshell
```

Opcionais (o que some sem cada uma):

- `busctl` (`systemd`): sem ele, os menus não sabem quem serve as notificações e nunca ligam o servidor.
- `nmcli` (`networkmanager`): o botão de Wi-Fi e a linha de rede.
- `bluetoothctl` (`bluez-utils`): o botão de Bluetooth.
- `wpctl` (`wireplumber`): volume e microfone.
- `pactl` (`libpulse`): trocar a saída de áudio.
- `brightnessctl`: o brilho (só em tela com backlight).
- `hyprsunset`: a luz noturna.
- `playerctl`: o que toca no cliamp.
- `fd`: busca de arquivos rápida (sem ele, uma varredura com limite).
- `wl-copy` (`wl-clipboard`): copiar o resultado das contas.
- `hyprpolkitagent`: a janela de senha de administrador no lugar da do Noctalia (seção [Senha de administrador](#senha-de-administrador-polkit)).

```sh
sudo pacman -S --needed networkmanager bluez-utils wireplumber libpulse brightnessctl hyprsunset playerctl fd wl-clipboard hyprpolkitagent
```

## Problemas comuns

**`lw menu run` avisa "noctalia já é o servidor de notificações".** É de propósito: dois servidores brigam pelo mesmo nome. Os menus abrem sem as notificações até o passo 2 da troca.

**`SUPER+Espaço` ainda abre o lançador do Noctalia.** O atalho antigo continua em `binds.lua`. A seção MENUS lista o arquivo e a linha em "ATALHOS DE HOJE"; comente essa linha (passo 3).

**O botão de brilho não aparece.** A tela não tem backlight (monitor externo) ou falta o `brightnessctl`.

**A notificação chegou e não apareceu toast.** O não perturbe ou o modo jogo está ligado; ela está na central. Só a crítica passa.

**Os menus não abrem com o LW fechado.** O processo dos menus é outro: confira com `lw menu status` e suba com `lw menu run`.

**Uma linha de atalho fica em `[FAIL]` com "… sem atalho".** Nenhum `.lua` de `~/.config/hypr` liga essa tecla, então nem o Noctalia nem o substituto respondem a ela. O `lw menu funcoes` só lê `hl.bind` (não entende `hl.unbind`).

**A linha do polkit fica em `[FAIL]`, "dois agentes de polkit".** O serviço subiu com o Noctalia ainda agente, e o polkit recusa o segundo. Rode o passo que a linha mostra (`noctalia msg config-set shell.polkit_agent false && systemctl --user restart hyprpolkitagent`).

**A linha do polkit diz "hyprpolkitagent falhou".** Leia `journalctl --user -u hyprpolkitagent -n 20`. Se for "already exists" (o Noctalia ainda segura o registro mesmo com `polkit_agent = false`), reinicie o Noctalia e depois o serviço:

```sh
pkill -x noctalia; setsid -f noctalia >/dev/null 2>&1; sleep 2; systemctl --user restart hyprpolkitagent
```

**A linha da NVIDIA diz "ainda vem do cachyos-hypr-noctalia".** As variáveis ainda não estão no `~/.config/uwsm/env`. Rode `python3 scripts/install.py --apply` (veja o README do [SISTEMA](../system/README.md#problemas-comuns)).

**A linha da NVIDIA diz "entre de novo na sessão".** O `GBM_BACKEND` já está em `~/.config/uwsm/env`, mas o Hyprland que está rodando subiu antes disso. Vale no próximo login.

## Onde fica

- Seção na janela: `gui/menus/MenusModule.qml`, `gui/menus/MenusScreen.qml`
- Os menus: `gui/menus.qml` (a raiz do segundo Quickshell) e `gui/menus/` (`Launcher`, `QuickPanel`, `Center`, `Toasts`, `Notifier`)
- Comandos: `extras/cmd_menus.py` (lógica em `extras/menus.py`)
- Config: `[menus]` em `~/.config/lw/config.toml` (`launcher`, `panel`, `notifications`, `file_dirs` = `["~"]`, `web`, `night_temp` = 4500, `toast_seconds` = 5, `history` = 100)
- Dados: `~/.local/share/lw/menus/` (`notificacoes.json` o histórico, `uso.json` o que o lançador abriu, `estado.json` não perturbe e modo jogo)
