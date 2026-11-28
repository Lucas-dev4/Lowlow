# Noite — IA 2: agentes de IA na tela PROCESSOS e pasta dos modelos (2026-11-28)

Suíte no início: verde (455 testes, 1 skip).

## O que a sessão real mostrou no /proc (só leitura)
- Claude Code: `comm=claude`, `argv[0]=claude`, mas o `exe` é `~/.local/share/claude/versions/2.1.332`
  (o nome do arquivo é a versão). Os shells filhos têm `.claude/shell-snapshots` na linha de comando →
  procurar "claude" na linha inteira daria falso positivo; só vale o nome do programa.
- A linha de comando do claude carrega o prompt inteiro (`--append-system-prompt …`): não sai no JSON,
  só o programa e as opções que começam com `-`.
- Antigravity CLI: `~/.local/bin/agy` (ELF); não estava rodando → o teste usa `comm=agy`, `exe=…/agy`.
- Codex: `~/.local/bin/codex` é script node → `node …/@openai/codex/bin/codex.js`, que abre o binário
  nativo `codex` como filho. Gemini CLI também é node e se relança como filho. → o pai e o filho do
  mesmo agente viram um só (o de cima), com CPU/RAM somados.
- ollama: `/usr/bin/ollama serve`, usuário `ollama`; o serviço tem `OLLAMA_MODELS=/var/lib/ollama`.

## Plano
1. `extras/agents.py` (novo, só leitura): varre `/proc` (PROC trocável no teste), reconhece pelo nome do
   programa (`comm`, nome de `argv[0]`, ou `argv[1]` quando `argv[0]` é node/bun/deno/python) numa
   tabela: Claude Code, Antigravity, Gemini CLI, Codex, Aider, OpenCode, Copilot CLI, Cursor Agent, Qwen
   Code, Goose, Crush, Amp. Para cada um: nome, pid, cwd, há quanto tempo roda (starttime), CPU% e RAM
   da árvore (o agente + os filhos que ele abriu, ex.: os comandos que ele roda), nº de filhos, e
   "ocupado"/"parado" pela CPU recente (duas leituras; a anterior fica em `$XDG_RUNTIME_DIR/lw/agentes.json`
   para a janela ser o intervalo entre leituras da tela; sem leitura recente, espera 0,4 s).
   Limite em `[ai] busy_cpu` (padrão 2 %). Nada de tarefa interna: só o que o /proc mostra.
2. Ações: `lw ai agent open PID` (kitty `--directory` na cwd, destacado) e `lw ai agent stop PID`
   (SIGTERM, só se o PID ainda for um agente reconhecido com o mesmo starttime).
3. `lw ai status` ganha `agents`; `lw ai models` ganha `store` (pasta: `OLLAMA_MODELS` do
   `systemctl show ollama -p Environment`, senão `~/.ollama/models`; espaço livre por `os.statvfs`).
4. GUI: PROCESSOS ganha a seção AGENTES (cartões com nome, pid, pasta, tempo, CPU, RAM, estado);
   `t` abre terminal na pasta, `e e` encerra (confirmação como o `d d` de MODELOS). MODELOS mostra a pasta e
   o espaço livre no rodapé.
5. Testes em `tests/test_cli_json.py` com /proc falso (claude e agy como na sessão real, codex node+nativo,
   shell filho com ".claude" na linha que não pode contar), systemctl/kitty falsos. README, pendências, commit.
