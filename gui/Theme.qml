// Theme.qml — singleton com TODAS as cores, fontes, tamanhos e tempos de animação do LW.
// As cores vêm da paleta do wallpaper (arquivo gerado pelo extras/theme/theme.py) e mudam ao vivo.
// Para mudar o visual do app inteiro, mexa aqui.
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Every color, the font and every animation time live here (the prototype's :root,
// docs/lw-prototype.html). Colors come only from the wallpaper's palette:
// reload_components() replaces RiceMinimal.json atomically after every palette
// change, so its stable path is watchable; STATE/current is a symlink to
// immutable directories and would never fire.
Singleton {
    id: root

    readonly property string palettePath: Quickshell.env("RICE_GUI_PALETTE")
        || Quickshell.env("HOME") + "/.config/noctalia/palettes/RiceMinimal.json"
    // Quickshell kills its child processes on exit, ignoring any signal handling.
    // The fork keeps a change running if this window closes halfway through.
    readonly property var rice: ["setsid", "--fork", "--wait", "/usr/bin/python3", Quickshell.shellDir + "/../extras/rice.py"]
    // Without the fork, for what must stop with a signal: searches and downloads.
    readonly property var lw: ["/usr/bin/python3", Quickshell.shellDir + "/../extras/rice.py"]
    readonly property string statePath: Quickshell.env("RICE_THEME_STATE")
        || Quickshell.env("HOME") + "/.local/state/rice-minimal/theme"
    // GUI-only preferences (favorites, shortcut descriptions); never read by the backend.
    readonly property string guiStatePath: Quickshell.env("HOME") + "/.local/state/rice-minimal/gui"

    // ---- type --------------------------------------------------------------
    // The Nerd Font build is the JetBrains Mono installed here; plain "JetBrains Mono"
    // fell back to Noto Sans Mono.
    readonly property string font: "JetBrainsMono Nerd Font Mono"
    readonly property int fontSize: 13
    readonly property int small: 11

    // ---- espaço ------------------------------------------------------------
    // O esqueleto das telas: título, conteúdo, painel lateral e rodapé usam só estes valores.
    readonly property int gap: 8          // entre botões de uma fileira
    readonly property int pad: 16         // margem interna dos painéis
    readonly property int gutter: 20      // entre a lista/prévia e o painel lateral
    readonly property int block: 14       // do título (ou da legenda) até o conteúdo
    readonly property int footGap: 12     // do conteúdo até a linha do rodapé
    readonly property int footPad: 10     // da linha do rodapé até a base dos botões
    readonly property int textRise: 4     // texto do rodapé alinhado à base dos botões
    readonly property int panelWidth: 320 // largura do painel lateral

    // ---- motion ------------------------------------------------------------
    // The profile is the reduced-motion switch: minimal is instant, refined animates.
    property string profile: profileFile.text().trim()
    readonly property bool motion: Quickshell.env("RICE_GUI_MOTION") === "1" || (profile === "refined" && Quickshell.env("RICE_GUI_MOTION") !== "0")
    readonly property int tFast: motion ? 140 : 0
    readonly property int tMed: motion ? 240 : 0
    readonly property int ease: Easing.OutCubic
    // Ao andar na grade de WALLPAPERS, espera isto antes de pedir a prévia (o Matugen não roda
    // a cada tecla). Não é animação: vale mesmo sem movimento.
    readonly property int previewDelay: 300
    // A amostra anterior esmaecida enquanto a nova é calculada.
    readonly property real waitOpacity: 0.35
    // Espiar (espaço em WALLPAPERS): a faixa no topo, no tamanho da Waybar, e a legenda embaixo,
    // escura e clara sobre qualquer imagem.
    readonly property int peekBar: 28
    readonly property color peekShade: Qt.rgba(0, 0, 0, 0.55)
    readonly property color peekText: "#dddddd"

    // ---- palette -----------------------------------------------------------
    property var dark: ({})
    // The vivid terminal colors, so this window matches what the shell shows.
    property var terminal: ({})
    readonly property var term: dark.terminal ? dark.terminal.normal : ({})

    // Mistura duas cores (t = 0 só a primeira, 1 só a segunda).
    function mix(a, b, t) {
        return Qt.rgba(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, 1);
    }

    readonly property color bg: dark.mSurface || "#12100e"
    readonly property color fg: dark.mOnSurface || "#c9c1b6"
    readonly property color variant: dark.mOnSurfaceVariant || "#8f8a87"
    // Window opacity: 1 = solid. The separate LW windows set it to the terminal's (kitty
    // background_opacity 0.85), so the desktop shows through like in kitty.
    property real alpha: 1
    readonly property color base: Qt.alpha(bg, alpha)
    // Panels are a light veil over the window background: the same color when solid,
    // still see-through when the window is not.
    readonly property color panel: alpha < 1 ? Qt.alpha(fg, 0.025) : mix(bg, fg, 0.025)
    readonly property color raise: alpha < 1 ? Qt.alpha(fg, 0.05) : mix(bg, fg, 0.05)
    // Things laid over other content (game sheet, log drawer, a dragged card) stay solid
    // enough to read even in a see-through window.
    readonly property color sheet: Qt.alpha(mix(bg, fg, 0.025), Math.max(alpha, 0.97))
    readonly property color line: mix(bg, fg, 0.11)
    readonly property color line2: mix(bg, fg, 0.18)
    readonly property color dim: mix(bg, variant, 0.85)
    readonly property color faint: mix(bg, variant, 0.55)
    readonly property color accent: terminal.accent || dark.mPrimary || "#e8a46b"
    readonly property color accentA: Qt.alpha(accent, 0.09)
    // The light end of the accent (the prototype's --hot): bar tops, the seek head.
    readonly property color hot: mix(accent, Qt.color("#fff3e4"), 0.55)
    // Logo gradient: the accent fading into the wallpaper's tertiary tone.
    readonly property color logoTop: accent
    readonly property color logoBottom: mix(accent, Qt.color(dark.mTertiary || magenta), 0.75)
    readonly property color ok: terminal.green || term.green || "#b5d97a"
    readonly property color yel: terminal.yellow || term.yellow || "#e8c86b"
    readonly property color red: terminal.red || dark.mError || "#e86b6b"
    readonly property color blue: terminal.blue || term.blue || "#8ab4e8"
    readonly property color magenta: terminal.magenta || term.magenta || "#b8a6e8"
    readonly property color cyan: terminal.cyan || term.cyan || "#86eac8"

    // Older names, still used by screens that have not been redesigned yet.
    readonly property color surface: bg
    readonly property color surfaceAlt: raise
    readonly property color text: fg
    readonly property color muted: dim
    readonly property color outline: line2
    readonly property color onAccent: bg
    readonly property color rule: line
    readonly property color warn: yel
    readonly property color fail: red

    // ---- notificações (gui/notifications.qml) -------------------------------
    // Ficam junto da Waybar, então seguem a barra: a fonte dela (config/waybar/style.css), o fundo
    // do tooltip e contorno discreto (vermelho só no crítico e no ✗).
    readonly property string barFont: "DejaVu Sans Mono"
    readonly property color toastBg: Qt.rgba(15 / 255, 15 / 255, 15 / 255, 0.78)
    readonly property color toastLine: line2
    readonly property int toastTime: 5000     // expire_timeout -1 (o padrão do servidor)

    // Contorno das amostras de cor da prévia: visível em qualquer paleta, clara ou escura.
    readonly property color swatchLine: Qt.rgba(1, 1, 1, 0.07)

    // Cor de um status do doctor/log: OK verde, WARN amarelo, FAIL vermelho.
    function statusColor(status) {
        return status === "OK" ? ok : status === "WARN" ? yel : status === "FAIL" ? red : dim;
    }

    FileView {
        id: profileFile
        path: root.statePath + "/profile"
        blockLoading: true
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
    }

    FileView {
        path: root.palettePath
        watchChanges: true
        onFileChanged: reload()
        onLoaded: {
            try {
                const parsed = JSON.parse(text());
                if (parsed.dark)
                    root.dark = parsed.dark;
            } catch (error) {
                console.warn("Theme: keeping last palette:", error);
            }
        }
    }
}
