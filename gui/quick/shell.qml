// quick/shell.qml — a troca rápida por cor (Super+W → lw wallpaper quick), sem abrir o LW.
//
// Referência: o menu "TROCA RÁPIDA · por cor" de docs/prototipos/lw-wallpaper-desenho.html (Tab).
// Uma camada overlay no monitor com foco, com o teclado só para ela:
//   ↑↓ (k/j)  grupo de cor (só os não vazios, com a contagem)
//   ←→ (h/l)  wallpaper do grupo; a imagem cobre a tela enquanto anda, sem aplicar nada
//   ⏎         lw wallpaper apply (o desenho e as cores novas); fecha quando o desenho cobre a tela
//   Esc       fecha sem mudar nada
//
// Não decide nada: os grupos, os tons e a cor de cada grupo vêm do `lw wallpaper groups --json`.
// Esta camada é um processo qs à parte e o Quickshell não importa o gui/Theme.qml de fora da pasta
// (testado: "module qs is not installed"), então lê a mesma paleta (RiceMinimal.json) como ele faz;
// o destaque vivo vem do próprio groups. Aqui no topo só ficam tamanhos e tempos.
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland

ShellRoot {
    id: shell

    // ---- tamanhos (px) --------------------------------------------------------------
    readonly property string font: "JetBrainsMono Nerd Font Mono"   // o mesmo do Theme.font
    readonly property int fontSize: 13
    readonly property int small: 11
    readonly property int thumbW: 192
    readonly property int thumbH: 120
    readonly property int thumbGap: 16
    readonly property int chipGap: 8
    readonly property int dot: 12
    readonly property int bottomPad: 26
    readonly property int scrimHeight: 360
    // ---- tempos (ms) ----------------------------------------------------------------
    readonly property int fadeMs: 160
    readonly property int bigDelay: 120      // espera parar de andar antes de abrir a imagem grande
    readonly property int readyPoll: 100     // olha o arquivo de pronto do desenho
    readonly property int applyLimit: 10000  // nunca fica na tela mais que isto depois do ⏎

    // ---- paleta (a mesma leitura do Theme.qml) -------------------------------------
    readonly property string palettePath: Quickshell.env("RICE_GUI_PALETTE")
        || Quickshell.env("HOME") + "/.config/noctalia/palettes/RiceMinimal.json"
    property var dark: ({})
    property string vivid: ""   // o destaque vivo do terminal, do groups (o mesmo do Theme.accent)
    readonly property color bg: dark.mSurface || "#12100e"
    readonly property color fg: dark.mOnSurface || "#c9c1b6"
    readonly property color variant: dark.mOnSurfaceVariant || "#8f8a87"
    readonly property color accent: vivid || dark.mPrimary || "#e8a46b"
    readonly property color dim: mix(bg, variant, 0.85)
    readonly property color line2: mix(bg, fg, 0.18)
    readonly property color red: dark.mError || "#e86b6b"
    function mix(a, b, t) {
        return Qt.rgba(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, 1);
    }

    FileView {
        path: shell.palettePath
        watchChanges: true
        onFileChanged: reload()
        onLoaded: {
            try {
                const parsed = JSON.parse(text());
                if (parsed.dark)
                    shell.dark = parsed.dark;
            } catch (error) {
                console.warn("quick: paleta ilegível:", error);
            }
        }
    }

    // ---- estado ---------------------------------------------------------------------
    readonly property var rice: ["/usr/bin/python3", Quickshell.shellDir + "/../../extras/rice.py"]
    property var groups: []
    property var images: []
    property int gi: 0           // grupo selecionado (índice em groups)
    property int qi: 0           // wallpaper selecionado no grupo
    property bool loading: true
    property bool applying: false
    property string message: ""  // erro do groups ou do apply
    readonly property var list: groups.length ? images.filter(i => i.group === groups[gi].id) : []
    readonly property var item: list.length ? list[Math.min(qi, list.length - 1)] : null

    // Caminho → URL de arquivo, com cada parte codificada (nomes com "#", "?" ou espaço).
    function url(path) { return path ? "file://" + path.split("/").map(encodeURIComponent).join("/") : ""; }

    function pickGroup(index, prefer) {
        gi = (index + groups.length) % groups.length;
        const found = list.findIndex(i => i.path === prefer);
        qi = Math.max(0, found);
    }
    function move(step) {
        if (list.length) qi = (qi + step + list.length) % list.length;
    }
    function apply() {
        if (!item || applying || loading) return;
        applying = true;
        message = "";
        // O reveal escreve "1" quando cobre a tela; um "1" de uma troca anterior não pode fechar esta.
        ready.setText("0\n");
        applyProc.command = ["setsid", "--fork", "--wait"].concat(rice, ["wallpaper", "apply", item.path, "--json"]);
        applyProc.running = true;
        readyTimer.start();
        limit.start();
    }

    // Lê um envelope {ok, data, warnings} ou {ok: false, error}; devolve data ou null (com a mensagem).
    function envelope(text) {
        try {
            const parsed = JSON.parse(text);
            if (parsed.ok) return parsed.data;
            message = parsed.error ? parsed.error.message : "erro desconhecido";
        } catch (error) {
            message = "lw saiu sem JSON";
        }
        return null;
    }

    Process {
        running: true
        command: shell.rice.concat(["wallpaper", "groups", "--json"])
        stdout: StdioCollector {
            onStreamFinished: {
                const data = shell.envelope(text);
                shell.loading = false;
                if (!data) return;
                shell.vivid = data.accent || "";
                shell.images = data.images;
                shell.groups = data.groups;
                const current = data.images.find(i => i.active);
                const start = current ? data.groups.findIndex(g => g.id === current.group) : 0;
                shell.pickGroup(Math.max(0, start), current ? current.path : "");
            }
        }
    }

    Process {
        id: applyProc
        stdout: StdioCollector {
            onStreamFinished: {
                if (shell.envelope(text) !== null) {
                    Qt.quit();   // sem desenho (reveal-off, a mesma imagem): já terminou
                } else {
                    shell.applying = false;
                    readyTimer.stop();
                    limit.stop();
                }
            }
        }
    }

    FileView {
        id: ready
        path: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/rice-reveal.ready"
        printErrors: false
        onLoaded: if (shell.applying && text().trim() === "1") Qt.quit()
    }
    Timer { id: readyTimer; interval: shell.readyPoll; repeat: true; onTriggered: ready.reload() }
    Timer { id: limit; interval: shell.applyLimit; onTriggered: Qt.quit() }

    IpcHandler {
        target: "quick"
        function close(): void { if (!shell.applying) Qt.quit(); }
    }

    PanelWindow {
        id: win
        screen: Quickshell.screens.find(s => Hyprland.focusedMonitor && s.name === Hyprland.focusedMonitor.name) || Quickshell.screens[0]
        anchors { top: true; bottom: true; left: true; right: true }
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "lw-quick"
        WlrLayershell.keyboardFocus: shell.applying ? WlrKeyboardFocus.None : WlrKeyboardFocus.Exclusive
        // Transparente até os grupos chegarem: por baixo já está o wallpaper de agora.
        color: "transparent"

        // A miniatura cobre a tela na hora; a imagem grande entra por cima quando termina de ler.
        Image {
            anchors.fill: parent
            source: shell.item ? shell.url(shell.item.thumb) : ""
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
        }
        Image {
            id: big
            anchors.fill: parent
            // Nunca no tamanho original (há imagens de 30 MB): o JPEG já é lido reduzido.
            sourceSize.width: win.width
            sourceSize.height: win.height
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            cache: false
            opacity: status === Image.Ready ? 1 : 0
        }
        // Só abre a imagem grande quando para de andar: segurar → não enfileira leituras.
        Timer {
            id: bigTimer
            interval: shell.bigDelay
            onTriggered: big.source = shell.item ? shell.url(shell.item.path) : ""
        }
        Connections {
            target: shell
            function onItemChanged() { big.source = ""; bigTimer.restart(); }
        }

        Item {
            id: panel
            anchors.fill: parent
            focus: true
            opacity: shell.applying ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: shell.fadeMs } }

            Keys.onPressed: event => {
                const k = event.key;
                if (k === Qt.Key_Escape) Qt.quit();
                else if (shell.applying || !shell.groups.length) return;
                else if (k === Qt.Key_Left || k === Qt.Key_H) shell.move(-1);
                else if (k === Qt.Key_Right || k === Qt.Key_L) shell.move(1);
                else if (k === Qt.Key_Up || k === Qt.Key_K) shell.pickGroup(shell.gi - 1, "");
                else if (k === Qt.Key_Down || k === Qt.Key_J) shell.pickGroup(shell.gi + 1, "");
                else if (k === Qt.Key_Return || k === Qt.Key_Enter) shell.apply();
                else return;
                event.accepted = true;
            }

            Rectangle {
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: shell.scrimHeight
                gradient: Gradient {
                    GradientStop { position: 0; color: "transparent" }
                    GradientStop { position: 0.35; color: Qt.alpha(shell.bg, 0.8) }
                    GradientStop { position: 1; color: Qt.alpha(shell.bg, 0.92) }
                }
            }

            Column {
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; bottomMargin: shell.bottomPad }
                spacing: 14

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    textFormat: Text.StyledText
                    font { family: shell.font; pixelSize: shell.small + 1 }
                    color: shell.dim
                    text: "<b><font color='" + shell.accent + "'>TROCA RÁPIDA</font></b> · por cor dominante · "
                        + (shell.loading ? "lendo cores…" : "↑↓ cor · ←→ wallpaper · ⏎ aplicar · esc fechar")
                }

                // Os grupos não vazios, com a contagem.
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: shell.chipGap
                    Repeater {
                        model: shell.groups
                        Rectangle {
                            required property var modelData
                            required property int index
                            readonly property bool on: index === shell.gi
                            width: chip.implicitWidth + 20
                            height: chip.implicitHeight + 8
                            color: Qt.alpha(shell.bg, 0.5)
                            border.width: on ? 2 : 1
                            border.color: on ? modelData.color : shell.line2
                            Row {
                                id: chip
                                anchors.centerIn: parent
                                spacing: 7
                                Rectangle { width: shell.dot; height: shell.dot; radius: shell.dot / 2; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                                Text { text: modelData.name; color: on ? shell.fg : shell.dim; font { family: shell.font; pixelSize: shell.small + 1 } }
                                Text { text: modelData.count; color: shell.dim; opacity: .7; font { family: shell.font; pixelSize: shell.small + 1 } }
                            }
                            MouseArea { anchors.fill: parent; onClicked: shell.pickGroup(index, "") }
                        }
                    }
                }

                // As miniaturas do grupo, com a selecionada no centro.
                ListView {
                    id: strip
                    width: parent.width
                    height: shell.thumbH + 12
                    orientation: ListView.Horizontal
                    spacing: shell.thumbGap
                    model: shell.list
                    currentIndex: shell.qi
                    interactive: false
                    highlightRangeMode: ListView.StrictlyEnforceRange
                    preferredHighlightBegin: (width - shell.thumbW) / 2
                    preferredHighlightEnd: (width + shell.thumbW) / 2
                    highlightMoveDuration: shell.fadeMs
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        readonly property bool on: index === shell.qi
                        y: 6
                        width: shell.thumbW
                        height: shell.thumbH
                        color: shell.bg
                        border.width: on ? 2 : 1
                        border.color: on ? shell.accent : shell.line2
                        opacity: on ? 1 : .7
                        Image {
                            anchors { fill: parent; margins: parent.border.width }
                            source: shell.url(modelData.thumb)
                            sourceSize { width: shell.thumbW; height: shell.thumbH }
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: shell.qi = index
                            onDoubleClicked: { shell.qi = index; shell.apply(); }
                        }
                    }
                }

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(implicitWidth, parent.width - 80)
                    elide: Text.ElideMiddle
                    font { family: shell.font; pixelSize: shell.small }
                    color: shell.message ? shell.red : shell.dim
                    text: shell.message ? "[ FAIL ] " + shell.message
                        : shell.item ? shell.item.name + " · " + shell.item.source + " " + shell.item.hue + "°"
                            + (shell.item.active ? " · na tela" : "") : ""
                }
            }
        }
    }
}
