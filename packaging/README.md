# packaging/ — o pacote lowlow-git (AUR)

| Arquivo | Papel |
|---|---|
| `PKGBUILD` | o pacote: árvore do git em `/usr/share/lowlow` + `/usr/bin/lowlow-instalar` |
| `lowlow-instalar` | copia `/usr/share/lowlow` para `~/.local/share/lowlow` e roda o `instalar.sh` de lá |
| `lowlow-git.install` | o aviso do pacman depois de instalar/atualizar |
| `.SRCINFO` | gerado: `makepkg --printsrcinfo > .SRCINFO` (o AUR exige) |
| `testar.sh` | build numa pasta temporária com o repo local (`git+file://`), `--nodeps`, sem instalar |

## Por que o lowlow-instalar

O LW grava `backups/` na própria pasta (install.py, `lw backups`, bloqueio), então não roda de `/usr/share`,
que é só de leitura. O pacote entrega os arquivos e as dependências; cada usuário roda `lowlow-instalar`
(sem sudo) uma vez, e de novo depois de cada atualização (o `post_upgrade` lembra). Ele apaga só os arquivos
que ele mesmo copiou e que sumiram da versão nova; `backups/` nunca.

## Dependências

Regra (conferida em `tests/test_pacote.py` contra `modules/*/module.toml`):
- `depends`: o mínimo do `instalar.sh` (python, git, lua, fish) e as obrigatórias de SISTEMA sem `when`
  nem `conflicts`. `quickshell` entra porque o `noctalia-qs` (o conflito do manifesto) tem
  `provides=quickshell`: quem já tem o noctalia-qs não troca nada.
- `optdepends`: `noctalia` (quem usa o `noctalia-shell` não deve ganhar os dois shells), o editor
  (`when`), as opcionais de SISTEMA e tudo dos outros módulos, com o módulo na descrição.
- Fora: o `cliamp` (MÚSICA), que é `manual` no manifesto e não tem pacote; o aviso do `.install` aponta o README.

Fora dos repositórios oficiais do Arch (core/extra/multilib), lido do banco local do pacman em 2026-11-28:
- `waypaper` (obrigatória) e `ryujinx`, `pokemon-colorscripts-git` (opcionais): no CachyOS vêm do repo
  `cachyos`; no Arch puro, do AUR. Por isso, no Arch, instale com um ajudante do AUR (`paru`/`yay`),
  que resolve o `waypaper`; `makepkg -si` sozinho para nele.
- `cbonsai`: só AUR.
- `cliamp`: nem repositório nem AUR conferido; segue o `modules/music/README.md`.

## Testar (sem instalar nada)

    packaging/testar.sh            # usa o último commit do repo local
    namcap /tmp/lowlow-pkg.*/pkg/lowlow-git-*.pkg.tar.zst   # se tiver o namcap

## Publicar no AUR (depois, à mão)

1. O GitHub precisa ter `Lucas-dev4/lowlow` com o `instalar.sh` no branch padrão (o `makepkg` clona dele).
2. Escolher a licença e trocar `license=('unknown')` pelo SPDX (ex.: `MIT`) com o `LICENSE` na raiz;
   o AUR recusa pacote sem licença válida.
3. Conta no aur.archlinux.org com a sua chave SSH, e então:

       git clone ssh://aur@aur.archlinux.org/lowlow-git.git /tmp/aur-lowlow-git
       cp packaging/{PKGBUILD,lowlow-git.install,lowlow-instalar} /tmp/aur-lowlow-git/
       cd /tmp/aur-lowlow-git && makepkg --printsrcinfo > .SRCINFO
       git add PKGBUILD .SRCINFO lowlow-git.install lowlow-instalar
       git commit -m 'lowlow-git: primeira versão' && git push

4. Conferir: `paru -S lowlow-git` num PC limpo, depois `lowlow-instalar` como o usuário.
Atualizar o pacote só é preciso quando o PKGBUILD muda (dependências novas num manifesto): o `-git` pega o código
novo sozinho a cada build.
