# DISPOSITIVOS

O que está ligado no computador e como ele anda: impressora, som, monitores, controle, pendrive, Bluetooth e testes rápidos de CPU, GPU, RAM, disco e rede.

Abre com `lw devices`.

![Aba DISPOSITIVOS](../../docs/prints/dispositivos.png)

## O que faz

Junta numa tela o que normalmente pede um programa para cada coisa. Tudo vem de programas do sistema (`lpstat`, `pactl`, `hyprctl`, `lsblk`, `bluetoothctl`, `lscpu`, `lspci`), então só aparece o que eles dizem: sem impressora no CUPS, não há linha de impressora. Ao entrar, lê as três abas; enquanto a tela está aberta, DISPOSITIVOS e BLUETOOTH releem a cada 5 s (o pendrive que entrou aparece sozinho).

O que o Noctalia já faz não está aqui: volume, mudo e trocar a saída ou a entrada padrão ficam na central de controle dele, e temperatura e uso de CPU nos widgets da barra. A tela só diz qual é a saída padrão. Parear aparelho que pede PIN também é com ele.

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

CPU (modelo, núcleos, clock), GPU (modelo, driver), RAM, discos e rede, cada um com um teste rápido. `⏎` roda o teste; o número vai para o histórico e aparece com a barra ao lado dos anteriores. A comparação é só com os teus resultados: o LW não tem tabela de outras máquinas.

| Linha | Teste | Unidade | Leva |
|---|---|---|---|
| CPU | `sysbench cpu` em todos os núcleos | eventos/s | 5 s |
| RAM | `sysbench memory` | MiB/s | 5 s |
| DISCO | `fio` lendo 512 MB em `~/.cache/lw` (apaga no fim) | MB/s | uns segundos |
| GPU | `vkmark` (abre uma janela) | pontos | perto de 1 min |
| REDE | `iperf3` contra o servidor da config | Mb/s | 5 s |

**Exemplo:** troquei a pasta térmica e quero ver se a CPU melhorou: HARDWARE, CPU, `⏎`. O resultado aparece em cima, com "antes" e "melhor".

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `[` / `]` | qualquer aba | aba anterior / próxima |
| `j`/`k`, `↑`/`↓` | qualquer aba | anda na lista |
| `h`/`l`, `←`/`→` | qualquer aba | escolhe o botão |
| `⏎` | qualquer aba | faz o botão escolhido |
| `r` | qualquer aba | relê agora |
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

## Dependências

Nenhuma é obrigatória: cada parte some sem o programa dela, e a aba DISPOSITIVOS diz o pacote do que falta.

```sh
sudo pacman -S --needed cups libpulse alsa-utils udisks2 bluez-utils pciutils
```

Os testes de HARDWARE:

```sh
sudo pacman -S --needed sysbench fio vkmark iperf3
```

- `cups`: a impressora. `libpulse`: saídas, microfones e os dois testes de som. `alsa-utils`: os sons do teste esquerda/direita. `udisks2`: montar e ejetar. `bluez-utils`: a aba BLUETOOTH e o `lw bt`. `pciutils`: a placa de vídeo.
- `sysbench` (CPU e RAM), `fio` (disco), `vkmark` (GPU), `iperf3` (rede).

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

**O teste de DISCO falha com "Invalid argument".** O `fio` lê direto do disco (`--direct=1`), e isso não funciona se o `~/.cache` estiver num tmpfs.

## Onde fica

- Telas: `gui/devices/` (o gancho é `DevicesModule.qml`)
- Comandos: `extras/cmd_devices.py`; a lógica em `extras/devices.py`, `extras/bluetooth.py` e `extras/hardware.py`
- Config: `[devices]` em `~/.config/lw/config.toml` (`iperf_server`, vazio por padrão)
- Estado e dados: o histórico dos testes em `~/.local/share/lw/hardware.json` (os 20 últimos de cada teste)
