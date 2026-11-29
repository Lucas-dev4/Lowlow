#!/usr/bin/env bash
# instalar.sh — instala o LowLow num CachyOS (ou Arch) com Hyprland, a partir da pasta onde este arquivo está.
# Passos: confere o sistema, mostra e instala as dependências obrigatórias de SISTEMA (as do manifesto,
# modules/system/module.toml) num sudo pacman só e num paru/yay só para o que for do AUR (só depois de você
# confirmar), roda o scripts/install.py --apply (que faz backup antes), garante o lw no PATH, abre o lw setup,
# sobe a Waybar e no fim lista o que fica para fazer à mão. Pode rodar quantas vezes quiser.
# Opções: -s/--sim responde "sim" às perguntas; --sem-setup não abre o lw setup no fim.
set -euo pipefail

RAIZ=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
SIM=0
SETUP=1
for arg in "$@"; do
    case $arg in
        -s|--sim) SIM=1 ;;
        --sem-setup) SETUP=0 ;;
        -h|--ajuda|--help)
            sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'
            exit 0 ;;
        *) echo "instalar.sh: opção desconhecida: $arg (veja --ajuda)" >&2; exit 2 ;;
    esac
done

passo() { printf '\n==> %s\n' "$*"; }
ok() { printf '[ OK ] %s\n' "$*"; }
aviso() { printf '[ AVISO ] %s\n' "$*"; }
falha() { printf '[ ERRO ] %s\n' "$*" >&2; exit 1; }

# Pergunta s/N; sem resposta (ou fim da entrada) vale não.
confirma() {
    if [ "$SIM" = 1 ]; then
        printf '%s [s/N] s\n' "$1"
        return 0
    fi
    local resposta=''
    read -r -p "$1 [s/N] " resposta || true
    case $resposta in s|S|sim|Sim|SIM|y|Y) return 0 ;; *) return 1 ;; esac
}

# 1. O sistema.
passo 'Conferindo o sistema'
[ "$(id -u)" != 0 ] || falha 'rode como o seu usuário, sem sudo; o sudo é pedido só para o pacman.'
OS_RELEASE=${LOWLOW_OS_RELEASE:-/etc/os-release}
[ -r "$OS_RELEASE" ] || falha "não achei $OS_RELEASE; o LowLow é para CachyOS ou Arch."
ID=$(. "$OS_RELEASE" && echo "${ID:-}")
ID_LIKE=$(. "$OS_RELEASE" && echo "${ID_LIKE:-}")
case " $ID $ID_LIKE " in
    *' arch '*|*' cachyos '*) ok "sistema: $ID" ;;
    *) falha "sistema \"$ID\" não é CachyOS nem Arch; o LowLow usa o pacman." ;;
esac
command -v pacman >/dev/null || falha 'pacman não encontrado.'
if command -v Hyprland >/dev/null || command -v hyprctl >/dev/null; then
    ok 'Hyprland instalado'
else
    falha 'Hyprland não encontrado. Instale e entre numa sessão dele antes: sudo pacman -S --needed hyprland'
fi

# 2. As dependências obrigatórias de SISTEMA, do manifesto (o mesmo caminho do "i" do lw setup): um sudo pacman
#    com tudo do repositório e um paru/yay com tudo do AUR. Só o python3 vem antes: é ele que lê o manifesto.
#    Os outros módulos pedem as suas no lw setup.
passo 'Dependências obrigatórias de SISTEMA'
if ! command -v python3 >/dev/null; then
    echo 'Comando: sudo pacman -S --needed python'
    confirma 'Instalar o python agora?' || falha 'nada foi instalado. Rode o comando acima e depois o instalar.sh de novo.'
    sudo pacman -S --needed python
    command -v python3 >/dev/null || falha 'python3 ainda não está no PATH depois do pacman.'
fi
LOTE=(python3 "$RAIZ/extras/rice.py" modules batch --required system)
PLANO=$("${LOTE[@]}") || falha "não consegui ler o manifesto de SISTEMA: $PLANO"
echo "$PLANO"
if printf '%s\n' "$PLANO" | grep -qE '^(sudo|paru|yay) '; then
    echo
    confirma 'Instalar agora?' || falha 'nada foi instalado. Rode os comandos acima e depois o instalar.sh de novo.'
    "${LOTE[@]}" --yes || falha 'a instalação dos pacotes falhou (veja acima); nada do LowLow foi gravado ainda.'
elif [ "$PLANO" = 'nada a instalar' ]; then
    ok 'tudo instalado'
fi
if printf '%s\n' "$PLANO" | grep -q '^não instala: '; then
    aviso 'parte do que SISTEMA usa não foi instalada (veja "não instala" acima); depois, lw setup ou lw doctor.'
fi
for comando in luac fish; do
    command -v "$comando" >/dev/null || falha "$comando não está no PATH; o install.py confere as configs com ele."
done

# 3. Os arquivos (backup em backups/install-*, desfaz sozinho se algo falhar).
passo 'Instalando os arquivos do LowLow'
python3 "$RAIZ/scripts/install.py" --apply

# 4. O lw no PATH. O fish já põe ~/.local/bin (config/fish/config.fish); para bash/zsh vai uma linha no
#    ~/.profile, uma vez só, com backup antes.
passo 'Comando lw no PATH'
BIN="$HOME/.local/bin"
[ -x "$BIN/lw" ] || falha "$BIN/lw não foi criado pelo install.py."
case ":$PATH:" in
    *":$BIN:"*) ok "$BIN já está no PATH" ;;
    *)
        PERFIL="$HOME/.profile"
        MARCA='# LowLow: o comando lw fica em ~/.local/bin'
        if [ -f "$PERFIL" ] && grep -qxF "$MARCA" "$PERFIL"; then
            ok "$PERFIL já põe $BIN no PATH (vale no próximo login)"
        else
            if [ -f "$PERFIL" ]; then
                COPIA="$RAIZ/backups/instalar-$(date +%Y%m%d-%H%M%S)"
                mkdir -p "$COPIA"
                cp -p "$PERFIL" "$COPIA/profile"
                echo "backup: $COPIA/profile"
            fi
            TEMP=$(mktemp "$HOME/.profile.lowlow.XXXXXX")
            { [ -f "$PERFIL" ] && cat "$PERFIL"; printf '\n%s\n%s\n' "$MARCA" 'case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) PATH="$HOME/.local/bin:$PATH"; export PATH ;; esac'; } > "$TEMP"
            chmod 644 "$TEMP"
            mv -f "$TEMP" "$PERFIL"
            ok "linha adicionada em $PERFIL (vale no próximo login)"
        fi
        export PATH="$BIN:$PATH"
        ;;
esac

# 5. Escolher os módulos e instalar o que cada um usa.
passo 'Módulos'
if [ "$SETUP" = 1 ] && [ -t 0 ] && [ -t 1 ]; then
    "$BIN/lw" setup || aviso 'o lw setup saiu com erro; rode "lw setup" de novo.'
else
    echo 'Para escolher os módulos e instalar o que eles usam: lw setup'
fi

# 6. A barra: o install desliga a do Noctalia, então a Waybar sobe já nesta sessão (instalada agora ou no setup).
passo 'Waybar'
python3 "$RAIZ/scripts/install.py" --waybar || aviso 'não consegui subir a Waybar; ela sobe no próximo login.'

# 7. O editor: com o VSCode, a extensão clangd e a pasta de exemplo de C/C++ (não faz nada com o Neovim).
EDITOR_PRONTO=$("$BIN/lw" editor prepare 2>&1) || EDITOR_PRONTO="lw editor prepare falhou: $EDITOR_PRONTO"

# 8. O que é manual.
passo 'Falta fazer à mão'
cat <<FIM
- Tela de login (greeter), precisa de sudo:
    python3 $RAIZ/scripts/install.py --greeter | sudo install -m 644 /dev/stdin /var/lib/noctalia-greeter/greeter.toml
- O cliamp (player da MÚSICA) não está nos repositórios: veja modules/music/README.md.
- Saia e entre de novo no Hyprland para a sessão subir com tudo. Depois confira com: lw doctor
FIM
case $EDITOR_PRONTO in *'nada a preparar') ;; *) printf '\n%s\n' "$EDITOR_PRONTO" ;; esac
ok 'LowLow instalado'
