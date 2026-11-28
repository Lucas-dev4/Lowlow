# DISPOSITIVOS

O que está ligado no computador e como ele anda: impressora, som, monitores, controle, pendrive, Bluetooth, uso e temperatura ao vivo, saúde dos discos e testes rápidos de CPU, GPU, RAM, disco e rede.

Abre com `lw devices`.

![Aba DISPOSITIVOS](../../docs/prints/dispositivos.png)

## O que faz

Junta numa tela o que normalmente pede um programa para cada coisa. Tudo vem de programas do sistema (`lpstat`, `pactl`, `hyprctl`, `lsblk`, `bluetoothctl`, `lscpu`, `lspci`), dos sensores do kernel (`/sys/class/hwmon`) e do registro do `smartd`, então só aparece o que eles dizem: sem impressora no CUPS, não há linha de impressora. Nada pede senha: a saúde dos discos é lida do que o `smartd` (que roda como root, em segundo plano) grava. Ao entrar, lê as três abas; enquanto a tela está aberta, DISPOSITIVOS e BLUETOOTH releem a cada 5 s (o pendrive que entrou aparece sozinho), e HARDWARE relê o uso e a temperatura a cada 2 s e os discos a cada minuto.

O que o Noctalia já faz não está aqui: volume, mudo e trocar a saída ou a entrada padrão ficam na central de controle dele. A tela só diz qual é a saída padrão. Parear aparelho que pede PIN também é com ele.

## Telas

### DISPOSITIVOS

Uma tela com três abas (`[` e `]` trocam). À esquerda a lista, à direita o escolhido, os botões e o comando de verdade que o botão roda.

#### Aba DISPOSITIVOS

Impressoras do CUPS (estado, fila, se é a padrão), saídas e microfones do PipeWire, monitores do Hyprland, controles e pendrives.

| Tipo | Botões |
|---|---|
| impressora | IMPRIMIR TESTE (a página de teste do CUPS), CANCELAR FILA |
| áudio | TESTAR ESQ/DIR: a voz "front left" e depois "front right", baixinho (25% do volume da saída) |
| microfone | TESTAR MIC: uma barra com o nível por 5 s (`Esc` para antes) |
| vídeo | nenhum: só leitura (desligar um monitor daqui pode apagar a única tela) |
| controle | nenhum: o teste de botões e o mapeamento ficam em JOGOS › EMULADORES |
| pendrive | MONTAR ou ABRIR (no gerenciador de arquivos), EJETAR (desmonta e desliga) |

**Exemplo:** quero saber se a impressora está funcionando: abro a aba, escolho a impressora com `j`/`k`, aperto `⏎` (IMPRIMIR TESTE). A fila aparece em "fila" e o rodapé diz o número do trabalho.

**Exemplo:** vou tirar o pendrive: escolho o pendrive, `l` até EJETAR, `⏎`. Quando o rodapé diz "pode tirar", pode.

#### Aba BLUETOOTH

![Aba BLUETOOTH](../../docs/prints/dispositivos-bluetooth.png)

O adaptador (ligado ou não) e os aparelhos: conectados primeiro, depois os pareados, depois os novos que a busca achou. Cada um mostra tipo, bateria (se o aparelho informa) e se é confiável (confiável conecta sozinho).

**Exemplo:** o fone não conectou sozinho: abro BLUETOOTH, escolho o fone, `⏎` (CONECTAR). Para um aparelho novo: deixo ele em modo de pareamento, aperto `s` (procura por 10 s), escolho e `⏎` (PAREAR). Se ele pedir PIN, pareio pelo Bluetooth do Noctalia.

#### Aba HARDWARE

![Aba HARDWARE](../../docs/prints/dispositivos-hardware.png)

CPU (modelo, núcleos, clock), GPU (modelo, driver), RAM, discos e rede, cada um com um teste rápido. Na lista, ao lado de cada linha, o valor de agora: uso e temperatura da CPU e da GPU, o uso da RAM e a pior saúde entre os discos. `⏎` roda o teste; o número vai para o histórico e aparece com a barra ao lado dos anteriores. A comparação é só com os teus resultados: o LW não tem tabela de outras máquinas. `b` (ou o botão BTOP) abre o `btop` num Kitty flutuante.

**AO VIVO** (CPU, GPU e RAM): o uso em %, a temperatura e, na CPU, uma barrinha por núcleo. A placa NVIDIA é lida pelo `nvidia-smi`, mas só se estiver acordada: num notebook com a placa dormindo, aparece "dormindo" em vez de acordá-la só para medir.

**SAÚDE DOS DISCOS** (linha DISCO): cada disco com saúde (`boa`, `atenção`, `ruim` ou `sem dados`), temperatura, desgaste (o quanto da vida útil do SSD já foi), reserva (NVMe), horas ligado, a hora da última leitura do `smartd` e o espaço de cada partição montada. A saúde sai dos números que o `smartd` registra:

| Saúde | Quando |
|---|---|
| ruim | aviso crítico do NVMe, reserva no limite, desgaste de 90% ou mais, 100 ou mais setores com defeito |
| atenção | desgaste de 70% ou mais, algum setor realocado, pendente ou incorrigível, erro de mídia |
| boa | nada disso |

**Avisos** (em vermelho, embaixo da lista, e o número em "alertas" na barra lateral): temperatura acima do limite (CPU, GPU ou disco), saúde que piorou desde a última vez que você aceitou, contador de defeito que cresceu, saúde ruim e partição com 95% ou mais. O LW guarda a "linha de base" de cada disco na primeira leitura; quando a saúde piora, o aviso fica até você aceitar o estado novo (botão ACEITAR na linha DISCO, ou `lw hw ack`). Os limites ficam na config:

```toml
[devices]
cpu_temp_limit = 90
gpu_temp_limit = 85
disk_temp_limit = 65
```

| Linha | Teste | Unidade | Leva |
|---|---|---|---|
| CPU | `sysbench cpu` em todos os núcleos | eventos/s | 5 s |
| RAM | `sysbench memory` | MiB/s | 5 s |
| DISCO | `fio` lendo 512 MB em `~/.cache/lw` (apaga no fim) | MB/s | uns segundos |
| GPU | `vkmark` (abre uma janela) | pontos | perto de 1 min |
| REDE | `iperf3` contra o servidor da config | Mb/s | 5 s |

**Exemplo:** troquei a pasta térmica e quero ver se a CPU melhorou: HARDWARE, CPU, `⏎`. O resultado aparece em cima, com "antes" e "melhor"; no AO VIVO vejo a temperatura durante o teste.

**Exemplo:** apareceu "sda: saúde piorou (boa → atenção)": abro HARDWARE, DISCO, e leio o motivo embaixo do disco ("setores realocados: 8"). Faço backup do que importa; se quiser só ser avisado quando piorar de novo, `l` até ACEITAR sda e `⏎`.

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `[` / `]` | qualquer aba | aba anterior / próxima |
| `j`/`k`, `↑`/`↓` | qualquer aba | anda na lista |
| `h`/`l`, `←`/`→` | qualquer aba | escolhe o botão |
| `⏎` | qualquer aba | faz o botão escolhido |
| `r` | qualquer aba | relê agora |
| `b` | HARDWARE | abre o `btop` num Kitty flutuante |
| `Esc` | DISPOSITIVOS | para o teste do microfone |
| `s` | BLUETOOTH | procura aparelhos por 10 s |
| `b` | BLUETOOTH | liga/desliga o adaptador |
| `t` | BLUETOOTH | confia / deixa de confiar |
| `d` `d` | BLUETOOTH | esquece o aparelho (duas vezes, para não ser sem querer) |

## Comandos `lw`

Os dispositivos e o que falta instalar para ver o resto:

```sh
lw dev list --json
```

```json
{"ok": true, "action": "dev list", "data": {"devices": [{"id": "printer:DeskJet", "kind": "impressora", "name": "DeskJet",
 "bus": "USB · CUPS", "state": "pronta", "ok": true, "info": [["fila", "0 trabalho(s)"], …],
 "actions": [{"id": "test", "label": "IMPRIMIR TESTE"}, {"id": "cancel", "label": "CANCELAR FILA"}],
 "command": "lp -d DeskJet /usr/share/cups/data/testprint", "note": ""}, …], "missing": []}, "warnings": []}
```

Uma ação num dispositivo da lista (`test`, `cancel`, `mount`, `open`, `eject`):

```sh
lw dev act printer:DeskJet test --json
```

O nível do microfone, uma linha JSON a cada 0,1 s por 5 s (é um fluxo, sem envelope):

```sh
lw dev mic alsa_input.usb-headset
```

Bluetooth no terminal (`Enter` conecta, `s` procura, `p` pareia, `t` confia, `d` esquece, `o` liga o adaptador):

```sh
lw bt
```

O mesmo em JSON (`connect`, `disconnect`, `pair`, `trust`, `untrust`, `remove`, `power-on`, `power-off`):

```sh
lw bt list --json
```

```sh
lw bt do connect AC:80:0A:1F:22:9B --json
```

```sh
lw bt scan --seconds 10 --json
```

O hardware, um teste (`cpu`, `ram`, `disk`, `gpu`, `net`) e o histórico:

```sh
lw hw info --json
```

```sh
lw hw test cpu --json
```

```json
{"ok": true, "action": "hw test", "data": {"id": "cpu", "value": 17800.5, "unit": "eventos/s",
 "previous": {"at": 1764280000, "value": 17650.2, "unit": "eventos/s"}, "best": 17712.8, "recent": […]}, "warnings": []}
```

```sh
lw hw history --json
```

O uso e a temperatura agora (CPU, GPU, RAM, discos), com os avisos de limite:

```sh
lw hw live --json
```

```json
{"ok": true, "action": "hw live", "data": {"cpu": {"usage": 24.6, "cores": [23.1, 61.5, …], "temp": 44.0, "limit": 90},
 "ram": {"used": 4.2, "total": 23.3, "percent": 18.1}, "swap": {"used": 0.0, "total": 23.3},
 "gpu": {"temp": 37.4, "usage": 23, "source": "nvidia", "note": "", "limit": 85},
 "disks": [{"name": "nvme0n1", "temp": 36.9}], "disk_limit": 65, "alerts": []}, "warnings": []}
```

Os discos com saúde, desgaste e espaço (o registro do `smartd`), os avisos e se o `smartd` está rodando:

```sh
lw hw disks --json
```

```json
{"ok": true, "action": "hw disks", "data": {"disks": [{"name": "nvme0n1", "model": "SSD X", "kind": "NVMe", "temp": 36.9,
 "wear": 3, "spare": 100, "hours": 2140, "health": "boa", "reasons": [], "worse": false, "baseline": "boa", "stale": false,
 "space": [{"part": "nvme0n1p2", "mount": "/", "size": "255.5 GB", "used": "112.7 GB", "free": "139.1 GB", "percent": 44.1}], …}],
 "alerts": [], "smartd": {"active": true, "dir": "/var/lib/smartmontools", "files": 2, "note": ""}}, "warnings": []}
```

Aceitar a saúde de agora de um disco como a nova linha de base (o aviso de "piorou" some até piorar de novo):

```sh
lw hw ack sda --json
```

Todos os avisos de uma vez; com `--notify`, manda cada aviso novo pelo `notify-send` (o mesmo problema não avisa duas vezes):

```sh
lw hw check --notify --json
```

Abrir o `btop` num Kitty flutuante (classe `lw-btop`, regra no `config/hypr/rice-integration.lua`):

```sh
lw hw btop --json
```

## Dependências

Nenhuma é obrigatória: cada parte some sem o programa dela, e a aba DISPOSITIVOS diz o pacote do que falta.

```sh
sudo pacman -S --needed cups libpulse alsa-utils udisks2 bluez-utils pciutils
```

Os testes de HARDWARE:

```sh
sudo pacman -S --needed sysbench fio vkmark iperf3
```

A saúde dos discos e o monitor completo (a temperatura da NVIDIA vem do `nvidia-utils`, que o driver já instala):

```sh
sudo pacman -S --needed smartmontools btop kitty
```

- `cups`: a impressora. `libpulse`: saídas, microfones e os dois testes de som. `alsa-utils`: os sons do teste esquerda/direita. `udisks2`: montar e ejetar. `bluez-utils`: a aba BLUETOOTH e o `lw bt`. `pciutils`: a placa de vídeo.
- `sysbench` (CPU e RAM), `fio` (disco), `vkmark` (GPU), `iperf3` (rede).
- `smartmontools`: o `smartd`, que grava o registro dos discos. `btop` e `kitty`: o monitor completo. `nvidia-utils`: temperatura e uso da placa NVIDIA (as AMD usam o sensor do kernel).

### Saúde dos discos: ativar o smartd

O LW não roda nada como root: quem lê o SMART é o `smartd`, um serviço do sistema. Ele precisa gravar o registro (`-A`) numa pasta que todo mundo lê. Uma vez só:

```sh
sudo mkdir -p /var/lib/smartmontools
```

```sh
echo 'SMARTD_ARGS="-A /var/lib/smartmontools/ -s /var/lib/smartmontools/ -i 1800"' | sudo tee /etc/conf.d/smartd
```

```sh
sudo systemctl enable --now smartd
```

Ele lê os discos ao subir e depois a cada 30 min (`-i 1800`). Confira se os arquivos apareceram (um `.csv` por disco):

```sh
ls -l /var/lib/smartmontools/
```

Se o registro ficar em outro lugar, diga na config:

```toml
[devices]
smartd_dir = "/var/lib/smartmontools"
```

### Aviso com o LW fechado

A tela só avisa enquanto está aberta. Para receber a notificação mesmo com ela fechada, um timer do systemd do teu usuário roda o `lw hw check --notify` a cada 30 min:

```sh
mkdir -p ~/.config/systemd/user
```

```sh
printf '[Unit]\nDescription=LW: avisos de temperatura e saúde dos discos\n\n[Service]\nType=oneshot\nExecStart=%%h/.local/bin/lw hw check --notify --json\n' > ~/.config/systemd/user/lw-hw-check.service
```

```sh
printf '[Unit]\nDescription=LW: avisos de hardware a cada 30 min\n\n[Timer]\nOnBootSec=5min\nOnUnitActiveSec=30min\n\n[Install]\nWantedBy=timers.target\n' > ~/.config/systemd/user/lw-hw-check.timer
```

```sh
systemctl --user enable --now lw-hw-check.timer
```

## Problemas comuns

**A impressora não aparece.** O CUPS precisa estar rodando e a impressora cadastrada nele. Veja o que ele conhece:

```sh
lpstat -p -d
```

**Parear falha com "AuthenticationFailed".** O aparelho pediu PIN ou confirmação, e o `bluetoothctl` sem terminal não responde. Pareie pelo Bluetooth do Noctalia; depois ele aparece aqui como pareado.

**EJETAR diz que o pendrive está ocupado.** Algum programa (terminal, gerenciador de arquivos) está dentro da pasta dele. Feche e tente de novo.

**O teste de REDE fica desligado.** Ele precisa de outra máquina rodando `iperf3 -s`. Ponha o endereço dela na config:

```toml
[devices]
iperf_server = "192.168.0.20"
```

**Os discos ficam em "sem dados".** O `smartd` não está gravando o registro: veja "Saúde dos discos: ativar o smartd" acima. A nota embaixo dos discos diz qual parte falta (pacote, serviço parado ou pasta vazia). Logo depois de ativar, espere ele terminar a primeira leitura (alguns segundos).

**A temperatura do SSD SATA só muda a cada 30 min.** Sem o módulo `drivetemp` do kernel, ela vem do registro do `smartd`. Com ele carregado, vem ao vivo:

```sh
echo drivetemp | sudo tee /etc/modules-load.d/drivetemp.conf
```

**A GPU NVIDIA aparece "dormindo".** A placa está desligada para economizar (notebook híbrido); o LW não a acorda só para medir. Abra um jogo ou o `nvidia-smi` e ela volta a aparecer.

**O btop abre lado a lado em vez de flutuar.** A regra da classe `lw-btop` está no `rice-integration.lua` do repositório; copie a config para o `~/.config` e recarregue o Hyprland:

```sh
python3 ~/Projetos/rice-minimal/scripts/install.py --apply
```

```sh
hyprctl reload
```

**O teste de DISCO falha com "Invalid argument".** O `fio` lê direto do disco (`--direct=1`), e isso não funciona se o `~/.cache` estiver num tmpfs.

## Onde fica

- Telas: `gui/devices/` (o gancho é `DevicesModule.qml`)
- Comandos: `extras/cmd_devices.py`; a lógica em `extras/devices.py`, `extras/bluetooth.py`, `extras/hardware.py` e `extras/health.py` (ao vivo e discos)
- Regra de janela: a classe `lw-btop` flutua em `config/hypr/rice-integration.lua`
- Config: `[devices]` em `~/.config/lw/config.toml`: `iperf_server` (vazio), `cpu_temp_limit` (90), `gpu_temp_limit` (85), `disk_temp_limit` (65), `smartd_dir` (`/var/lib/smartmontools`)
- Estado e dados: o histórico dos testes em `~/.local/share/lw/hardware.json` (os 20 últimos de cada teste); a linha de base de cada disco e os avisos já mandados em `~/.local/share/lw/disks.json`
