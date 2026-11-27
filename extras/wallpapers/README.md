# Wallpapers no terminal

O comando `wallpapers` abre um seletor de wallpapers no terminal (curses, só com a biblioteca padrão do Python). Para navegar não precisa de miniatura, interface gráfica nem serviço rodando; para aplicar, precisa da sessão do Hyprland com o Noctalia aberta. Na janela do LW, o mesmo fica em SISTEMA → WALLPAPERS.

```sh
wallpapers
```

## Teclas

- `j`/`↓` e `k`/`↑` andam.
- `/` filtra pelo nome; `Enter` termina a busca.
- `Enter` fora da busca aplica o wallpaper.
- `r` escolhe um ao acaso.
- `q` ou `Esc` sai.

O `*` marca o wallpaper em uso (comparando o caminho real, então links simbólicos também funcionam).

## Sem abrir a tela

Listar a pasta, o wallpaper atual e as imagens, sem mudar nada:

```sh
wallpapers --list
```

Aplicar um arquivo direto (pelo mesmo caminho do `Enter`):

```sh
wallpapers --apply '/caminho/com espaços/imagem.png'
```

## De onde vêm as imagens

A pasta é a do Waypaper, em `~/.config/waypaper/config.ini` (a chave `folder`; por exemplo `~/Imagens/Wallpapers`). Subpastas entram ou não conforme as opções do Waypaper. O seletor não copia nem cria imagens.

## Como aplica

O seletor chama o Waypaper com `--no-post-command` e, na hora, roda o gancho comum do tema. Quem guarda a escolha é o Waypaper; o seletor não tem estado próprio. O gancho lê a escolha gravada em vez de montar o nome do arquivo num comando de shell, então espaços, aspas, ponto e vírgula e cifrão no nome não quebram nada.

Quem desenha o wallpaper é sempre o Noctalia (`backend = none` no Waypaper). O que acontece depois (cores, recarga dos programas, recuperação) está em [o tema que segue o wallpaper](../theme/README.md).
