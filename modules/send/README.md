# ENVIAR

Arrasta qualquer arquivo para a janela e ele vai para onde você escolheu: uma pasta (no computador ou num samba já montado), o celular pelo KDE Connect ou um servidor pelo rsync. O que o celular manda cai numa pasta sua.

> **Experimental — vira SERVIDOR na 1.1.** As telas e os comandos podem mudar de nome e de jeito até lá.

Vem desligado. Para ligar:

```sh
lw modules enable enviar
```

Depois abre com `lw enviar`.

![Tela ENVIAR](../../docs/prints/enviar.png)

## O que faz

Os destinos são os que você põe em `~/.config/lw/config.toml`; os celulares pareados no KDE Connect e ao alcance entram sozinhos. Destino cujo programa não está instalado some da lista (embaixo dela aparece o que instalar). Nada é sobrescrito: numa pasta, o nome repetido vira `foto (2).jpg`, e a cópia só ganha o nome de verdade quando termina; no servidor, o rsync não mexe em arquivo que já existe lá. Enquanto a tela está aberta, ela relê a cada 5 s: o celular que chegou perto aparece, e o que chegou na pasta de recebidos entra em TRANSFERÊNCIAS com um aviso no rodapé.

## Telas

### ENVIAR

À esquerda, a área de soltar e TRANSFERÊNCIAS (↑ o que você mandou desde que abriu o LW, com o andamento; ↓ os últimos que chegaram). À direita, PARA ONDE (o destino escolhido, com o ponto verde se dá para usar agora), RECEBER e, embaixo, o comando de verdade que o envio roda.

**Exemplo:** quero mandar as fotos da viagem para o servidor: escolho o servidor com `j`/`k`, arrasto a pasta do gerenciador de arquivos para a janela e acompanho a barra. Se preciso parar, `x`; o que estava pela metade fica guardado no servidor (numa pasta `.lw-parcial`) e o próximo envio continua de onde parou.

**Exemplo:** quero passar um PDF para o celular: escolho o celular, `⏎`, escolho o arquivo. Ele vai para o KDE Connect, e o celular avisa quando chegar.

**Exemplo:** quero que as fotos que mando do celular caiam em `~/Downloads/Recebidos`: aperto `e` uma vez. O `[ off ]` de RECEBER vira `[ on ]`.

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `j` / `k` | ENVIAR | escolhe o destino |
| `⏎` | ENVIAR | escolhe os arquivos (vários de uma vez) e manda para o destino |
| arrastar | ENVIAR | manda o que você soltar para o destino escolhido |
| `x` | ENVIAR | para o envio |
| `e` | ENVIAR | o que o celular mandar cai na pasta de recebidos |
| `r` | ENVIAR | relê destinos e recebidos |

## Comandos `lw`

Os destinos que dá para usar agora, o que falta instalar e o estado do receber:

```sh
lw send list --json
```

```json
{"ok": true, "action": "send list", "data": {"destinations": [{"id": "Casa", "name": "Casa", "kind": "pasta", "target": "/mnt/casa/publico", "label": "pasta", "ready": true, "note": "", "auto": false, "command": "cp -r ARQUIVO /mnt/casa/publico/   # sem sobrescrever: nome (2)"}, …], "missing": [{"command": "kdeconnect-cli", "package": "kdeconnect", "why": "os destinos de celular e o receber do celular"}], "receive": {"dir": "/home/voce/Downloads/Recebidos", "ready": false, "recent": […], …}}, "warnings": []}
```

Manda um ou mais arquivos ou pastas para um destino (o `id` do `lw send list`). Sai uma linha JSON por andamento, sem envelope, e o código de saída é 1 se algum falhou:

```sh
lw send push Casa ~/Imagens/foto.jpg ~/Documentos/notas
```

```json
{"file": "/home/voce/Imagens/foto.jpg", "name": "foto.jpg", "size": 3000, "dest": "Casa", "percent": 0}
{"file": "/home/voce/Imagens/foto.jpg", "percent": 100}
{"file": "/home/voce/Imagens/foto.jpg", "done": true, "saved": "/mnt/casa/publico/foto (2).jpg", "note": "já tinha foto.jpg; ficou foto (2).jpg"}
…
{"finished": true, "sent": 2, "failed": 0, "dest": "Casa"}
```

Faz o que os aparelhos pareados no KDE Connect mandarem cair na pasta de recebidos (cria a pasta):

```sh
lw send receive --json
```

```json
{"ok": true, "action": "send receive", "data": {"dir": "/home/voce/Downloads/Recebidos", "changed": ["Celular"], "backups": ["/home/voce/.local/state/rice-minimal/lw/backups/kdeconnect-abc123-share.config.20261128-090000.000000000"], "note": "vale para o próximo arquivo; se não valer, feche e abra o KDE Connect", …}, "warnings": []}
```

## Dependências

Nenhuma obrigatória: pasta não precisa de programa.

Opcionais:

```sh
sudo pacman -S --needed kdeconnect rsync zenity
```

- sem `kdeconnect`: os celulares e o RECEBER somem.
- sem `rsync`: os servidores somem.
- sem `zenity`: `⏎` e o clique não abrem o seletor; arrastar continua funcionando.

## Problemas comuns

**O servidor dá "Permission denied" ou "Host key verification failed".** O ssh não entra sem senha. Entre uma vez no terminal para aceitar a chave do servidor e confira se a sua chave está lá:

```sh
ssh-copy-id servidor
```

**O celular não aparece.** Ele precisa estar pareado e com o KDE Connect aberto na mesma rede. Confira o que o computador vê:

```sh
kdeconnect-cli --list-available
```

**Apertei `e`, mas as fotos continuam caindo em Downloads.** O KDE Connect lê a pasta quando abre. Feche e abra o KDE Connect (ou saia e entre na sessão).

**"já existia lá com esse nome; não sobrescrevi".** O servidor já tem um arquivo com esse nome. Renomeie antes de mandar ou apague o de lá.

## Onde fica

- Telas: `gui/send/`
- Comandos: `extras/cmd_send.py` (a lógica em `extras/send.py`)
- Config, em `~/.config/lw/config.toml` (sem destinos por padrão; cada um é uma linha, com o nome que aparece na tela):

```toml
[modules]
send = true

[send]
receive_dir = "~/Downloads/Recebidos"

[send.destinations]
"Pasta da casa" = "pasta:/mnt/casa/publico"
"Celular" = "kdeconnect:Nome do celular no KDE Connect"
"Servidor" = "rsync:servidor:/srv/entrada"
```

- `pasta:` qualquer pasta. Samba é a pasta onde ele está montado; se não estiver montado, o destino fica vermelho e não manda nada.
- `kdeconnect:` o nome do aparelho como o KDE Connect mostra. Celular pareado e perto aparece sem configurar; configurar só serve para dar outro nome a ele.
- `rsync:` o que vem depois é o destino do rsync (`servidor:/caminho` ou `usuario@servidor:/caminho`). O ssh precisa entrar sem senha (com chave): a tela nunca pede senha.

- Estado e dados: nenhum do LW; o receber muda só a linha `incoming_path` de `~/.config/kdeconnect/<aparelho>/kdeconnect_share/config`, com backup em `~/.local/state/rice-minimal/lw/backups/`
