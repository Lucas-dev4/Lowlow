#!/usr/bin/env bash
# testar.sh — monta o lowlow-git numa pasta temporária a partir deste repositório, sem instalar nada.
# O source do GitHub vira git+file:// do repo local só na cópia (o que conta é o último commit, não a
# árvore de trabalho). makepkg --nodeps: não chama o pacman nem o sudo. No fim lista o pacote e confere
# que o lowlow-instalar e o instalar.sh estão lá. Uso: packaging/testar.sh [pasta] (padrão: mktemp -d).
set -euo pipefail

AQUI=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
REPO=$(cd "$AQUI/.." && pwd -P)
TEMP=${1:-$(mktemp -d /tmp/lowlow-pkg.XXXXXX)}
mkdir -p "$TEMP/receita" "$TEMP/build" "$TEMP/src" "$TEMP/pkg"
cp "$AQUI/PKGBUILD" "$AQUI/lowlow-git.install" "$AQUI/lowlow-instalar" "$TEMP/receita/"
sed -i "s|git+https://github.com/Lucas-dev4/lowlow.git|git+file://$REPO|" "$TEMP/receita/PKGBUILD"
grep -q "git+file://$REPO" "$TEMP/receita/PKGBUILD" || { echo 'testar.sh: não troquei o source' >&2; exit 1; }

cd "$TEMP/receita"
BUILDDIR="$TEMP/build" SRCDEST="$TEMP/src" PKGDEST="$TEMP/pkg" SRCPKGDEST="$TEMP/pkg" \
    makepkg --nodeps --noconfirm --cleanbuild --force
PACOTE=$(ls "$TEMP"/pkg/lowlow-git-*.pkg.tar.* | head -n1)
echo "pacote: $PACOTE"
CONTEUDO=$(bsdtar -tf "$PACOTE")
for f in usr/bin/lowlow-instalar usr/share/lowlow/instalar.sh usr/share/lowlow/extras/rice.py \
         usr/share/lowlow/modules/system/module.toml .INSTALL; do
    grep -qx "$f" <<<"$CONTEUDO" || { echo "testar.sh: falta $f no pacote" >&2; exit 1; }
done
! grep -q '^usr/share/lowlow/backups/' <<<"$CONTEUDO" || { echo 'testar.sh: backups/ entrou no pacote' >&2; exit 1; }
echo "ok: $(grep -c . <<<"$CONTEUDO") entradas; pasta $TEMP"
