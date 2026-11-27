# Supers: os atalhos do Hyprland no terminal

O comando `supers` (ou `Super+Ctrl+Alt+S`) abre um editor dos atalhos do Hyprland no terminal. É a mesma base que a tela SHORTCUTS do LW usa: `extras/shortcuts.py` importa o `Supers` daqui. O projeto original é o [Super](https://github.com/Lucas-dev4/Super); a cópia que está em `referencias/` é só para consulta e não é alterada.

```sh
supers
```

Por padrão ele edita `~/.config/hypr/config/binds.lua`. Para outro arquivo:

```sh
supers ~/caminho/binds.lua
```

## Segurança

- Escrita atômica (arquivo temporário e troca) e um backup único antes de cada gravação.
- Valida o Lua antes de gravar, checa conflito de combinação e se o arquivo mudou por fora enquanto você editava.
- Só edita atalhos estáticos: os criados em laços ou com expressões Lua ficam intactos.

## Comandos

Conferir os atalhos sem mudar nada:

```sh
supers --check
```

Voltar um backup:

```sh
supers --restore CAMINHO_DO_BACKUP
```

Rodar os testes de segurança:

```sh
python3 extras/supers/test_safety.py
```

## Arquivos

- `Supers`: o editor.
- `safe_io.py`: escrita segura, escape de texto Lua e normalização das teclas.
- `test_safety.py`: os testes.
