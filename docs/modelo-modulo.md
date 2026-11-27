# Modelo de README de módulo

Todo módulo do LW tem um `modules/<id>/README.md` neste formato. Quem cria ou muda um módulo atualiza o README dele na mesma sessão.

Regras de escrita:

- pt-BR informal, direto, sem trechos em inglês. Nome de tela, de tecla e de comando fica como aparece no programa (`NOW PLAYING`, `Shift+↑`, `lw game scan`), mas a explicação é em português.
- Cada comando para copiar e colar num bloco próprio.
- Sem histórico ("antes era assim"): isso fica no `git log`.
- Caminhos pessoais aparecem como padrão de `~/.config/lw/config.toml`, nunca como regra.

O esqueleto, na ordem:

````markdown
# NOME DO MÓDULO

Uma ou duas linhas: o que ele faz e para quem.

Abre com `Super+X` ou `lw xxx`.

![Tela principal](../../docs/prints/xxx.png)

## O que faz

Um parágrafo curto: o que ele resolve, de onde vêm os dados, o que acontece ao entrar e ao sair da seção.

## Telas

### NOME DA TELA

O que mostra, em uma ou duas frases.

**Exemplo:** uma situação real de uso, passo a passo curto ("quero X: abro a tela, aperto `a`, …").

(uma subseção por tela, na ordem da barra lateral)

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `espaço` | qualquer tela | … |

## Comandos `lw`

Uma linha do que o grupo de comandos faz, o comando num bloco e um exemplo de saída (cortado com `…` se for grande):

```sh
lw xxx list --json
```

```json
{"ok": true, "action": "xxx list", "data": {…}, "warnings": []}
```

## Dependências

Obrigatórias, cada uma num bloco:

```sh
sudo pacman -S --needed pacote
```

Opcionais: o que some sem cada uma.

## Problemas comuns

**Sintoma que a pessoa vê.** Por que acontece e o que fazer, com o comando num bloco se tiver.

## Onde fica

- Telas: `gui/<pasta>/`
- Comandos: `extras/cmd_xxx.py`
- Config: `[xxx]` em `~/.config/lw/config.toml`
- Estado e dados: …
````
