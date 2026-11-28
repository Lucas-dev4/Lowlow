# IA

Conversa, prompts salvos e modelos do ollama rodando na própria máquina. Nada sai do computador.

Abre com `lw ia`. Vem desligado; liga com `lw modules enable ia`.

![CHAT](../../docs/prints/ia-chat.png)

## O que faz

Fala com o servidor do ollama (`http://localhost:11434`, ou o `url` da config) pela API dele. Toda pergunta, prompt, carregamento e download passa por uma **fila do lw**: cada pedido vira um arquivo em `~/.local/share/lw/ai/fila/` e espera a vez. Perguntas, prompts e carregar andam um por vez, na ordem de chegada; downloads têm a fila deles, para um modelo grande baixando não travar o chat. É essa fila que a tela PROCESSOS mostra, junto com o que o ollama diz que está na memória e os agentes de IA rodando na máquina (Claude Code, Antigravity, Gemini CLI, Codex e afins), vistos pelo `/proc`.

Sem o ollama instalado (ou com ele parado), as telas dão lugar ao comando para instalar ou subir; o LW tenta de novo sozinho.

Trocar de tela não interrompe a resposta nem o download. Fechar o LW, sim: o pedido sai da fila e o que já chegou da resposta fica gravado na conversa.

## Telas

### CHAT

A conversa com o modelo. Em cima, os contextos para anexar à pergunta: a saída do último comando do kitty, o `hyprctl configerrors` e um arquivo. À direita, o que está anexado e as conversas salvas.

**Exemplo:** a Waybar não subiu depois do reload. Rodo `waybar` no kitty, venho para o CHAT, aperto `c` (anexa a saída do último comando), `/`, escrevo "por que a waybar não sobe?" e `⏎`. A resposta chega aos poucos; se tiver um bloco de código, `y` copia e eu colo no terminal.

### PROCESSOS

Um cartão por modelo na memória do ollama, com as tarefas que o lw mandou para ele: rodando (com tok/s) ou na fila. À direita, o detalhe do escolhido: memória, quanto está na placa de vídeo, contexto, quando descarrega e as tarefas.

![PROCESSOS](../../docs/prints/ia-processos.png)

**Exemplo:** mandei um prompt longo e quero fazer uma pergunta rápida: vejo aqui que a pergunta está "na fila", escolho o cartão com `j/k` e `x` cancela a última tarefa. `u` tira o modelo da memória quando acabei.

O ollama só conta quais modelos estão carregados; não diz o que cada um está fazendo nem tem PID por modelo. As tarefas aparecem porque é o lw quem manda os pedidos. Pedido feito direto no ollama (outro programa, `ollama run`) não aparece como tarefa.

Depois dos modelos, um cartão por **agente de IA** rodando: Claude Code, Antigravity (`agy`), Gemini CLI, Codex, Aider, OpenCode, Copilot CLI, Cursor Agent, Qwen Code, Goose, Crush e Amp. O lw acha cada um pelo nome do programa no `/proc` (sem falar com a API de nenhum): pid, pasta de trabalho, há quanto tempo roda, CPU e RAM, e **ocupado** ou **parado** pela CPU recente. A CPU e a RAM somam os comandos que o agente abriu (os testes que o Claude roda, por exemplo); por isso um agente rodando `make` aparece ocupado. Esperando a resposta do servidor dele, o agente gasta quase nada de CPU e pode aparecer parado: é só isso que o `/proc` mostra. O que ele está fazendo por dentro não aparece em lugar nenhum, e a tela não inventa.

**Exemplo:** deixei um Claude Code rodando a suíte em outro projeto e esqueci em qual terminal. Em PROCESSOS, o cartão dele mostra a pasta e "ocupado"; `t` abre um kitty nessa pasta. Se ele travou, `e` e `e` de novo manda o SIGTERM (o pedido de sair, como fechar o terminal; não é `kill -9`).

A linha de comando do agente pode ter o prompt inteiro (`claude -p --append-system-prompt …`); só o programa e as opções aparecem, nunca os valores.

### MODELOS

Os modelos baixados: tamanho, quantização, contexto máximo, quantos pedidos do lw cada um recebeu (USO) e o estado (carregado, em disco, baixando N%). Embaixo, a pasta onde o ollama guarda os modelos (o `OLLAMA_MODELS` do serviço `ollama`; sem ele, o padrão `~/.ollama/models` do usuário do serviço), quanto o disco dela tem livre e quanto os modelos ocupam; e o comando do ollama que faz o mesmo da linha escolhida. Com menos de 10 GB livres, o espaço fica amarelo.

![MODELOS](../../docs/prints/ia-modelos.png)

**Exemplo:** quero um modelo menor: `p`, escrevo `llama3.2:3b`, `⏎`. A linha aparece com o andamento; quando termina, `⏎` nela carrega na memória sem abrir conversa.

### PROMPTS

Prompts salvos que viram comando: o template, de onde vem a entrada e o comando para usar no terminal. `{{entrada}}` no template é trocado pelo que vier pelo pipe.

**Exemplo:** quero a mensagem de commit: no terminal, `git diff --staged | lw ai run commit | wl-copy`. Na tela, `⏎` testa com uma entrada digitada, `e` edita o template (Ctrl+S grava) e `a` cria um novo.

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `/` ou `i` | CHAT | escrever a pergunta (`⏎` manda, `Esc` volta) |
| `c` | CHAT | anexa o próximo contexto (sem nenhum livre, tira todos) |
| `a` | CHAT | anexa um arquivo |
| `n` | CHAT | conversa nova |
| `j/k` | CHAT | abre a conversa de baixo/de cima |
| `y` | CHAT | copia o último bloco de código da resposta |
| `x` | CHAT, PROMPTS | para a resposta |
| `j/k` `h/l` | PROCESSOS | escolhe o cartão |
| `f` | PROCESSOS | filtro: todas, ocupadas, ociosas |
| `x` | PROCESSOS | cancela a última tarefa do modelo escolhido |
| `t` | PROCESSOS | abre um kitty na pasta do agente escolhido |
| `e` `e` | PROCESSOS | encerra o agente escolhido (SIGTERM; o primeiro `e` só avisa) |
| `u` | PROCESSOS, MODELOS | descarrega o modelo da memória |
| `⏎` | MODELOS | carrega o modelo |
| `p` | MODELOS | baixa um modelo pelo nome |
| `x` | MODELOS | para o download |
| `d` `d` | MODELOS, PROMPTS | apaga (o primeiro `d` só avisa) |
| `⏎` | PROMPTS | testa com uma entrada digitada |
| `e` | PROMPTS | edita o template (`Ctrl+S` grava, `Esc` desiste) |
| `a` | PROMPTS | prompt novo |
| `r` | qualquer tela | relê o ollama |

## Comandos `lw`

O ollama está de pé? O que está na memória, a fila e os processos (modelo + tarefas):

```sh
lw ai status --json
```

```json
{"ok": true, "action": "ai status", "data": {"url": "http://localhost:11434", "installed": true, "running": true, "version": "0.12.0", "model": "qwen2.5-coder:7b", "loaded": [{"name": "qwen2.5-coder:7b", "size": 5000000000, "vram": 4000000000, "gpu": 80, "ctx": null, "expires_in": 241, …}], "tasks": [{"id": "…", "kind": "chat", "model": "qwen2.5-coder:7b", "title": "chat · por que a waybar não sobe?", "pid": 4182, "state": "rodando", "tokens": 52, "tps": 38.5, …}], "processes": […], …}, "warnings": []}
```

O `data.agents` do status, um por agente de IA rodando (`cpu` em % de um núcleo, `ram` em bytes, `age` em segundos, `children` os processos que ele abriu, `start` o início do processo no relógio do kernel):

```json
"agents": [{"id": "claude", "name": "Claude Code", "pid": 182692, "cwd": "/home/eu/Projetos/rice-minimal", "command": "claude -p --permission-mode --append-system-prompt", "age": 333, "cpu": 9.3, "ram": 314896384, "children": 2, "state": "ocupado", "start": 709768}]
```

Abrir um terminal na pasta do agente e encerrá-lo (`--start` confere que o pid ainda é o mesmo processo):

```sh
lw ai agent open 182692 --json
```

```sh
lw ai agent stop 182692 --start 709768 --json
```

Os modelos baixados, com a pasta deles (`data.store`: `path`, `origin`, `exists`, `free`, `total`):

```sh
lw ai models --json
```

Carregar, descarregar (o mesmo que `ollama stop`), baixar e apagar:

```sh
lw ai load llama3.2:3b --json
```

```sh
lw ai unload llama3.2:3b --json
```

```sh
lw ai pull llama3.2:3b
```

```sh
lw ai rm llama3.2:3b --json
```

Perguntar (uma linha JSON por pedaço da resposta; `--chat ID` continua uma conversa, `--attach` anexa `kitty`, `hypr` ou `file:CAMINHO`):

```sh
lw ai ask "por que a waybar não sobe?" --attach kitty
```

```json
{"chat": "c20261128-093000-123456", "model": "qwen2.5-coder:7b", "state": "na fila", "context": ["saída do último comando · lw-kitty-4182"]}
{"chat": "c20261128-093000-123456", "state": "rodando", "task": "…"}
{"token": "No log "}
…
{"chat": "c20261128-093000-123456", "done": true, "tps": 40.0, "tokens": 80, "seconds": 2.5, "code": "sed -i …"}
```

As conversas, uma conversa e o texto de um contexto:

```sh
lw ai chats --json
```

```sh
lw ai chat c20261128-093000-123456 --json
```

```sh
lw ai context hypr --json
```

Cancelar um pedido da fila (o id vem do `lw ai status`):

```sh
lw ai cancel ID --json
```

Os prompts. Sem `TEXTO`, o `run` lê a entrada padrão e imprime só a resposta (para o pipe); com `--lines`, uma linha JSON por pedaço:

```sh
lw ai prompt list --json
```

```sh
lw ai prompt save revisar --name "revisar C" --template "Aponte bugs sem reescrever o código:
{{entrada}}" --json
```

```sh
lw ai prompt remove revisar --json
```

```sh
journalctl -b -p 4 | lw ai run resumir
```

## Dependências

Obrigatória, o ollama (escolha um):

```sh
sudo pacman -S --needed ollama
```

```sh
sudo pacman -S --needed ollama-cuda
```

```sh
sudo pacman -S --needed ollama-rocm
```

O `ollama-cuda` usa placa NVIDIA; o `ollama-rocm`, AMD. Depois, suba o servidor:

```sh
sudo systemctl enable --now ollama
```

E baixe um modelo:

```sh
lw ai pull llama3.2:3b
```

Opcionais:

- `wl-copy` (`wl-clipboard`): sem ele, o `y` não copia.
- `zenity`: sem ele, não dá para anexar arquivo pela tela (o `--attach file:` do terminal funciona).
- `kitty` com o `listen_on` do rice e `hyprctl`: sem eles, os contextos deles ficam apagados. Sem `kitty`, o `t` de PROCESSOS não abre terminal.
- `systemctl`: de onde vem a pasta dos modelos (`systemctl show ollama`); sem ele, vale `~/.ollama/models`.

## Problemas comuns

**A tela diz "ollama parado".** O programa está instalado, mas o servidor não responde no `url`. Suba o serviço:

```sh
sudo systemctl enable --now ollama
```

**"nenhum modelo instalado".** O ollama está de pé, mas vazio. Baixe um em MODELOS (`p`) ou:

```sh
lw ai pull llama3.2:3b
```

**A pergunta fica "na fila" para sempre.** Outra tarefa está rodando antes dela (veja em PROCESSOS). `x` no cartão cancela a última; um pedido cujo processo morreu sai sozinho da fila.

**O contexto do kitty está apagado.** Só vale para o kitty aberto depois do `install` do rice (o `listen_on` do `kitty.conf`). E o kitty só sabe onde começa e termina a saída de um comando com a integração de shell ligada (o padrão dele no fish).

**Um agente aparece "parado" enquanto pensa.** A CPU dele fica perto de zero esperando a resposta do servidor do modelo, e "ocupado" é só CPU recente (o padrão é 2 % de um núcleo). Para mudar o limite:

```toml
[ai]
busy_cpu = 1
```

**Um agente não aparece.** O lw reconhece pelo nome do programa (a lista está em `extras/agents.py`, `KNOWN`). Agente com outro nome não entra; um agente rodando por `npx` aparece se o script tiver o nome dele.

**PROCESSOS some sem o ollama.** Sem o servidor do ollama, o módulo mostra o como subir no lugar das telas, e os agentes não aparecem (o `lw ai status --json` traz `agents` mesmo assim).

**O tok/s do PROCESSOS é diferente do fim.** Enquanto a resposta chega, o lw conta os pedaços por segundo (cada pedaço do ollama é um token); no fim vale a conta do próprio ollama (`eval_count` / `eval_duration`).

## Onde fica

- Telas: `gui/ai/`
- Comandos: `extras/cmd_ai.py` (lógica em `extras/ai.py`)
- Config: `[ai]` em `~/.config/lw/config.toml` (`url`, `model`: vazio usa o carregado, senão o primeiro instalado; `busy_cpu`: a CPU recente, em % de um núcleo, a partir da qual um agente conta como ocupado)
- Agentes: lidos do `/proc` (`extras/agents.py`); a leitura anterior de CPU fica em `$XDG_RUNTIME_DIR/lw/agentes.json`
- Prompts: `~/.config/lw/ai/prompts.json` (sem ele, valem os de exemplo; backup antes de gravar em `~/.local/state/rice-minimal/lw/backups`)
- Conversas: `~/.local/share/lw/ai/conversas/`
- Fila: `~/.local/share/lw/ai/fila/`
- Uso por modelo e o último tok/s: `~/.local/share/lw/ai/uso.json`
