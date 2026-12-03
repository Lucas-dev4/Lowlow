// WallpaperScreen.qml — tela Wallpapers (SISTEMA): grade de miniaturas, busca, favoritos e aplicar
// (lw wallpaper apply → gera a paleta nova). As miniaturas são criadas em segundo plano.
// O painel à direita mostra a paleta e as cores do terminal que a imagem selecionada daria
// (lw wallpaper preview); todas as cores vêm do JSON, a tela não calcula nenhuma.
// Segurar espaço espia: a imagem ocupa a janela inteira, com uma faixa no topo nas cores da
// prévia; soltar volta. Espiar não aplica nada nem chama o lw.
import QtQuick
import Quickshell.Io
import qs
import qs.components

// LW // WALLPAPERS — 4-corner cursor, ACTIVE/★ tags, favorites kept on disk.
Item {
    id: root

    property Item keyTarget: null
    property var images: []
    property var thumbs: ({})
    property int thumbsDone: 0
    property int thumbsTotal: 0
    property string current: ""
    property bool favOnly: false
    property var favorites: []
    // Entrance stagger only for the first fill, not for delegates created while scrolling.
    property bool entering: true
    // Prévia da imagem selecionada (o data de lw wallpaper preview): a última que chegou fica
    // na tela, esmaecida, até a nova chegar.
    property var preview: null
    property string previewError: ""
    // O caminho cuja prévia está sendo pedida agora.
    property string previewAsked: ""
    // Espaço seguro: a imagem selecionada cobre a janela (lido também pelo state do IPC).
    property bool peeking: false
    // A faixa só usa a prévia que é desta imagem e está pronta (com o destaque já escolhido).
    readonly property bool peekColors: peeking && preview !== null && !previewBusy && !chooser.running
                                       && previewAsked === selectedPath
    // Sair da janela (Ctrl+J, outro foco) com o espaço preso não deixa a espiada presa.
    readonly property bool windowActive: Window.active
    onWindowActiveChanged: if (!windowActive) peeking = false

    readonly property var hints: [["←↑↓→", "mover e prever"], ["⏎", "aplicar"], ["␣", "espiar"], ["f", "favoritar"], ["F", "filtrar"], ["/", "buscar"]]
    readonly property int columns: 4
    readonly property int gap: 14

    readonly property var shown: {
        const needle = search.text.toLowerCase();
        return images.filter(image => image.name.toLowerCase().includes(needle)
                             && (!favOnly || favorites.indexOf(image.path) >= 0));
    }
    readonly property var selected: shown[grid.currentIndex] || null
    readonly property string selectedPath: selected ? selected.path : ""
    // Esperando os 300 ms ou o cálculo da prévia.
    readonly property bool previewBusy: previewWait.running || previewer.running

    onSelectedPathChanged: schedulePreview()

    // Nome sem extensão.
    function stem(name) { return name.replace(/\.[^.]+$/, ""); }
    // Bytes → "2.4M".
    function megabytes(bytes) { return bytes ? (bytes / 1048576).toFixed(1) + "M" : "?"; }
    // "1920x1080" ou "?".
    function resolution(image) { return image && image.size ? image.size[0] + "x" + image.size[1] : "?"; }

    // Pede a prévia da seleção daqui a Theme.previewDelay; andar de novo na grade recomeça a espera.
    function schedulePreview() {
        if (selectedPath)
            previewWait.restart();
        else
            previewWait.stop();
    }

    // Pede a prévia da seleção. Se a anterior ainda roda, ela é interrompida, e a resposta dela
    // (ou a falha) chama esta função de novo.
    function requestPreview() {
        if (!selectedPath || previewWait.running)
            return;
        if (previewer.running) {
            previewer.running = false;
            return;
        }
        previewAsked = selectedPath;
        previewer.call(["wallpaper", "preview", previewAsked, "--json"]);
    }

    // Guarda o destaque escolhido para a imagem da prévia ("auto" ou o tom em graus) e pede a prévia de novo.
    function chooseAccent(hue) {
        if (!preview || chooser.running)
            return;
        chooser.call(["wallpaper", "accent", preview.wallpaper, "--hue", String(hue), "--json"]);
    }

    // Texto colorido em HTML (para a mini Waybar e o mini terminal).
    function span(color, text) { return "<font color='" + color + "'>" + text + "</font>"; }

    // Aplica o wallpaper selecionado.
    function apply() {
        if (!selected || applier.running)
            return;
        Status.start("applying");
        applier.call(["wallpaper", "apply", selected.path, "--json"]);
    }

    // Marca/desmarca como favorito.
    function toggleFavorite() {
        if (!selected)
            return;
        const path = selected.path, name = stem(selected.name);
        const next = favorites.slice();
        const at = next.indexOf(path);
        if (at >= 0) next.splice(at, 1); else next.push(path);
        favorites = next;
        favFile.setText(JSON.stringify(next, null, 2) + "\n");
        Status.say(at >= 0 ? "[ - ] " + name + " saiu dos favoritos" : "[ ★ ] " + name + " nos favoritos", Theme.accent);
    }

    // Teclas da tela.
    function handleKey(event) {
        if (event.key === Qt.Key_Space) {
            if (!event.isAutoRepeat && selected)
                peeking = true;
            return true;
        }
        // Outra tecla com a espiada aberta: fecha e segue normal.
        peeking = false;
        if (event.text === "F") { favOnly = !favOnly; grid.currentIndex = 0; return true; }
        if (event.text === "f") { toggleFavorite(); return true; }
        switch (event.key) {
        case Qt.Key_Left: grid.moveCurrentIndexLeft(); return true;
        case Qt.Key_Right: grid.moveCurrentIndexRight(); return true;
        case Qt.Key_Up: grid.moveCurrentIndexUp(); return true;
        case Qt.Key_Down: grid.moveCurrentIndexDown(); return true;
        case Qt.Key_Return: case Qt.Key_Enter: apply(); return true;
        case Qt.Key_Slash: search.focusInput(); return true;
        }
        return false;
    }

    // Soltar o espaço volta.
    function handleKeyRelease(event) {
        if (event.key !== Qt.Key_Space || !peeking)
            return false;
        peeking = false;
        return true;
    }

    Component.onCompleted: lister.call(["wallpaper", "list", "--json"])
    Timer { running: true; interval: 900; onTriggered: root.entering = false }

    // A wallpaper changed elsewhere (Waypaper, TUI) also republishes the palette.
    Connections {
        target: Theme
        function onDarkChanged() { lister.call(["wallpaper", "list", "--json"]); root.schedulePreview(); }
    }

    FileView {
        id: favFile
        path: Theme.guiStatePath + "/favorites.json"
        printErrors: false
        atomicWrites: true
        onLoaded: {
            try { root.favorites = JSON.parse(text()); } catch (error) { root.favorites = []; }
        }
    }

    RiceCommand {
        id: lister
        onSucceeded: data => {
            const first = root.images.length === 0;
            root.images = data.images;
            root.current = data.current || "";
            if (first) {
                grid.currentIndex = Math.max(0, root.shown.findIndex(image => image.active));
                grid.positionViewAtIndex(grid.currentIndex, GridView.Center);
                root.thumbsTotal = data.images.filter(image => !image.thumb).length;
                if (root.thumbsTotal > 0)
                    maker.running = true;
            }
        }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }

    Timer {
        id: previewWait
        interval: Theme.previewDelay
        onTriggered: root.requestPreview()
    }

    RiceCommand {
        id: previewer
        // Sem o fork: a prévia anterior tem de parar quando a seleção muda.
        program: Theme.lw
        onSucceeded: data => {
            if (root.previewAsked !== root.selectedPath) {
                Qt.callLater(root.requestPreview);
                return;
            }
            root.preview = data;
            root.previewError = "";
        }
        onFailed: message => {
            if (root.previewAsked !== root.selectedPath) {
                Qt.callLater(root.requestPreview);
                return;
            }
            root.preview = null;
            root.previewError = message;
        }
    }

    RiceCommand {
        id: chooser
        onSucceeded: data => {
            Status.say("[ OK ] destaque " + (data.choice === null ? "auto" : data.choice + "°") + " guardado; vale ao aplicar", Theme.ok);
            root.requestPreview();
        }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }

    RiceCommand {
        id: applier
        onSucceeded: (data, warnings) => {
            Status.stop();
            root.current = data.effective || root.current;
            if (warnings.length > 0)
                Status.say("[ WARN ] " + warnings.join("; "), Theme.yel);
            else
                Status.say("[ OK ] " + root.stem(data.effective.split("/").pop()) + " aplicado", Theme.ok);
        }
        onFailed: message => { Status.stop(); Status.say("[ FAIL ] " + message, Theme.red); }
    }

    Process {
        id: maker
        command: Theme.rice.concat(["wallpaper", "thumbs"])
        stdout: SplitParser {
            onRead: line => {
                const item = JSON.parse(line);
                root.thumbsDone++;
                if (!item.thumb)
                    return;
                const next = Object.assign({}, root.thumbs);
                next[item.path] = item.thumb;
                root.thumbs = next;
            }
        }
    }

    RiceHeader {
        id: title
        width: parent.width - search.width - 14
        title: "WALLPAPERS"
        note: root.shown.length + "/" + root.images.length + (maker.running ? "  prévias " + root.thumbsDone + "/" + root.thumbsTotal : "")
    }

    SearchBox {
        id: search
        anchors.right: parent.right
        anchors.verticalCenter: title.verticalCenter
        keyTarget: root.keyTarget
        onTextChanged: grid.currentIndex = 0
    }

    Row {
        id: filters
        anchors.top: title.bottom
        anchors.topMargin: Theme.block
        spacing: 6
        Chip { label: "TODOS"; on: !root.favOnly; onClicked: { root.favOnly = false; grid.currentIndex = 0; } }
        Chip { label: "★ FAVORITOS"; on: root.favOnly; onClicked: { root.favOnly = true; grid.currentIndex = 0; } }
    }
    RiceText {
        anchors.right: side.left
        anchors.rightMargin: Theme.gutter
        anchors.verticalCenter: filters.verticalCenter
        // Some quando a grade fica estreita demais para ela e os filtros.
        visible: x > filters.x + filters.width + Theme.gap
        text: "f favoritar · F filtrar"
        color: Theme.faint
        font.pixelSize: Theme.small
    }

    GridView {
        id: grid
        anchors.top: filters.bottom
        anchors.topMargin: 6
        anchors.bottom: info.top
        anchors.bottomMargin: Theme.footGap
        anchors.left: parent.left
        anchors.leftMargin: -root.gap / 2
        anchors.right: side.left
        anchors.rightMargin: Theme.gutter - root.gap / 2
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        topMargin: 14
        bottomMargin: 14
        cellWidth: Math.floor(width / root.columns)
        cellHeight: Math.round((cellWidth - root.gap) * 10 / 16) + root.gap
        cacheBuffer: 600
        highlightMoveDuration: Theme.tMed
        model: root.shown

        delegate: Item {
            id: cell

            required property var modelData
            required property int index
            readonly property string thumb: root.thumbs[modelData.path] || modelData.thumb || ""
            readonly property bool selected: GridView.isCurrentItem
            readonly property bool lit: selected || mouse.containsMouse
            readonly property bool active: modelData.path === root.current
            readonly property bool favorite: root.favorites.indexOf(modelData.path) >= 0

            width: grid.cellWidth
            height: grid.cellHeight

            // Staggered entrance: 24 ms apart, 8 px rise.
            opacity: 0
            transform: Translate { id: rise; y: Theme.motion && root.entering ? 8 : 0 }
            Component.onCompleted: {
                if (Theme.motion && root.entering) {
                    entrance.start();
                } else {
                    opacity = 1;
                    rise.y = 0;
                }
            }
            SequentialAnimation {
                id: entrance
                PauseAnimation { duration: cell.index * 24 }
                ParallelAnimation {
                    NumberAnimation { target: cell; property: "opacity"; to: 1; duration: Theme.tMed; easing.type: Theme.ease }
                    NumberAnimation { target: rise; property: "y"; to: 0; duration: Theme.tMed; easing.type: Theme.ease }
                }
            }

            Item {
                id: frame
                anchors.fill: parent
                anchors.margins: root.gap / 2

                Rectangle {
                    anchors.fill: parent
                    color: Theme.raise
                    border.width: 1
                    border.color: Theme.line
                    clip: true

                    Image {
                        id: preview
                        anchors.fill: parent
                        anchors.margins: 1
                        source: cell.thumb ? "file://" + cell.thumb : ""
                        fillMode: Image.PreserveAspectCrop
                        asynchronous: true
                        scale: mouse.containsMouse ? 1.04 : 1
                        Behavior on scale { NumberAnimation { duration: Theme.tMed; easing.type: Theme.ease } }
                    }
                    // Out of focus at ~75% brightness.
                    Rectangle {
                        anchors.fill: parent
                        color: "black"
                        opacity: cell.lit ? 0 : 0.26
                        Behavior on opacity { NumberAnimation { duration: Theme.tFast } }
                    }

                    RiceText {
                        anchors.centerIn: parent
                        visible: preview.status !== Image.Ready
                        text: maker.running ? "[ ... ]" : "[ sem prévia ]"
                        color: Theme.dim
                    }

                    // Sliding caption: name and resolution.
                    Rectangle {
                        width: parent.width
                        height: caption.height + 21
                        y: parent.height - height + (cell.lit ? 0 : 6)
                        opacity: cell.lit ? 1 : 0
                        gradient: Gradient {
                            GradientStop { position: 0; color: "transparent" }
                            GradientStop { position: 1; color: Qt.alpha(Theme.bg, 0.9) }
                        }
                        Behavior on y { NumberAnimation { duration: Theme.tFast; easing.type: Theme.ease } }
                        Behavior on opacity { NumberAnimation { duration: Theme.tFast } }
                        Item {
                            id: caption
                            x: 8
                            width: parent.width - 16
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: 5
                            height: capName.implicitHeight
                            RiceText {
                                id: capName
                                width: parent.width - capRes.width - 8
                                elide: Text.ElideRight
                                text: root.stem(cell.modelData.name)
                                font.pixelSize: 11
                            }
                            RiceText {
                                id: capRes
                                anchors.right: parent.right
                                text: root.resolution(cell.modelData)
                                color: Theme.dim
                                font.pixelSize: 11
                            }
                        }
                    }
                }

                // Tags: ● ACTIVE and ★.
                Row {
                    x: 6
                    y: 6
                    spacing: 4
                    Tag { visible: cell.active; label: "● ATIVO"; tint: Theme.ok }
                    Tag { visible: cell.favorite; label: "★"; tint: Theme.accent }
                }

                // Cursor: four accent corners, not a full border.
                Item {
                    anchors.fill: parent
                    anchors.margins: -6
                    opacity: cell.selected ? 1 : 0
                    scale: cell.selected ? 1 : 1.06
                    Behavior on opacity { NumberAnimation { duration: Theme.tFast; easing.type: Theme.ease } }
                    Behavior on scale { NumberAnimation { duration: Theme.tMed; easing.type: Theme.ease } }
                    Repeater {
                        model: [[0, 0], [1, 0], [0, 1], [1, 1]]
                        Item {
                            required property var modelData
                            x: modelData[0] ? parent.width - 14 : 0
                            y: modelData[1] ? parent.height - 14 : 0
                            width: 14
                            height: 14
                            Rectangle { width: 14; height: 2; y: parent.modelData[1] ? 12 : 0; color: Theme.accent }
                            Rectangle { width: 2; height: 14; x: parent.modelData[0] ? 12 : 0; color: Theme.accent }
                        }
                    }
                }
            }

            MouseArea {
                id: mouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                    grid.currentIndex = cell.index;
                    root.keyTarget.forceActiveFocus();
                }
                onDoubleClicked: root.apply()
            }
        }

        RiceText {
            anchors.centerIn: parent
            visible: root.shown.length === 0 && root.images.length > 0
            horizontalAlignment: Text.AlignHCenter
            text: "¯\\_(ツ)_/¯\n\nnada encontrado"
            color: Theme.faint
        }
    }

    // Fade at the top and bottom of the scroll area.
    Rectangle {
        anchors.top: grid.top
        anchors.left: grid.left
        anchors.right: grid.right
        height: 22
        gradient: Gradient {
            GradientStop { position: 0; color: Theme.base }
            GradientStop { position: 1; color: Qt.alpha(Theme.bg, 0) }
        }
    }
    Rectangle {
        anchors.bottom: grid.bottom
        anchors.left: grid.left
        anchors.right: grid.right
        height: 22
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.alpha(Theme.bg, 0) }
            GradientStop { position: 1; color: Theme.base }
        }
    }

    // ================= PRÉVIA =================
    // A imagem, a paleta que vai sair e as cores do terminal, como no protótipo
    // (docs/prototipos/lw-wallpaper-desenho.html). Cores só do JSON da prévia.
    Rectangle {
        id: side
        anchors.top: grid.top
        anchors.topMargin: grid.topMargin
        anchors.bottom: info.top
        anchors.bottomMargin: Theme.footGap
        anchors.right: parent.right
        width: Theme.panelWidth
        color: Theme.panel
        border.width: 1
        border.color: Theme.line

        readonly property var p: root.preview
        readonly property var c: p ? p.colors : ({})
        readonly property var t: p ? p.terminal : ({})
        readonly property string thumb: root.selected ? (root.thumbs[root.selected.path] || root.selected.thumb || "") : ""

        Flickable {
            anchors.fill: parent
            anchors.margins: 1
            clip: true
            contentHeight: sideColumn.height + 2 * Theme.pad
            boundsBehavior: Flickable.StopAtBounds

            Column {
                id: sideColumn
                x: Theme.pad - 1
                y: Theme.pad - 1
                width: side.width - 2 * Theme.pad
                spacing: 6

                RiceText { text: "PRÉVIA"; color: Theme.faint; font.pixelSize: 10; font.letterSpacing: 1.5 }
                Rectangle {
                    width: parent.width
                    height: Math.round(width * 10 / 16)
                    color: Theme.raise
                    border.width: 1
                    border.color: Theme.line2
                    clip: true
                    Image {
                        anchors.fill: parent
                        anchors.margins: 1
                        source: side.thumb ? "file://" + side.thumb : ""
                        fillMode: Image.PreserveAspectCrop
                        asynchronous: true
                    }
                }
                Item {
                    width: parent.width
                    height: sideName.implicitHeight
                    RiceText {
                        id: sideName
                        width: parent.width - sideRes.width - 8
                        elide: Text.ElideRight
                        text: root.selected ? root.stem(root.selected.name) : ""
                        font.bold: true
                    }
                    RiceText {
                        id: sideRes
                        anchors.right: parent.right
                        text: root.selected ? root.selected.name.split(".").pop().toLowerCase() + " · " + root.resolution(root.selected) : ""
                        color: Theme.dim
                        font.pixelSize: Theme.small
                    }
                }

                Item { width: 1; height: 8 }
                Item {
                    width: parent.width
                    height: paletteLabel.implicitHeight
                    RiceText { id: paletteLabel; text: "PALETA QUE VAI SAIR"; color: Theme.faint; font.pixelSize: 10; font.letterSpacing: 1.5 }
                    RiceText {
                        anchors.right: parent.right
                        visible: root.previewBusy
                        text: "calculando…"
                        color: Theme.yel
                        font.pixelSize: 10
                    }
                }

                // As amostras: a anterior fica esmaecida enquanto a nova é calculada.
                Column {
                    width: parent.width
                    spacing: 6
                    visible: side.p !== null
                    opacity: root.previewBusy ? Theme.waitOpacity : 1
                    Behavior on opacity { NumberAnimation { duration: Theme.tMed } }

                    Row {
                        spacing: 3
                        Repeater {
                            model: side.p ? side.p.swatches : []
                            Rectangle {
                                required property var modelData
                                width: (sideColumn.width - 6 * 3) / 7
                                height: width
                                color: modelData.color
                                border.width: 1
                                border.color: Theme.swatchLine
                            }
                        }
                    }
                    RiceText {
                        width: parent.width
                        textFormat: Text.StyledText
                        font.pixelSize: Theme.small
                        color: Theme.dim
                        text: !side.p ? "" : side.p.same ? "é a paleta que já está na tela"
                              : "destaque " + (side.p.accent.current ? "<b>" + root.span(side.p.accent.current, side.p.accent.current) + "</b>" : "—")
                                + " → <b>" + root.span(side.p.accent.new, side.p.accent.new) + "</b>"
                    }

                    // Destaque: auto (o tom mais presente) ou um dos candidatos da imagem; fica guardado por wallpaper.
                    Item { width: 1; height: 4 }
                    RiceText { text: "DESTAQUE"; color: Theme.faint; font.pixelSize: 10; font.letterSpacing: 1.5 }
                    Flow {
                        width: parent.width
                        spacing: 6
                        opacity: chooser.running ? Theme.waitOpacity : 1
                        Chip {
                            label: "auto"
                            on: side.p !== null && side.p.accent_choice === null
                            onClicked: if (!on) root.chooseAccent("auto")
                        }
                        Repeater {
                            model: side.p ? side.p.accents : []
                            Row {
                                required property var modelData
                                spacing: 3
                                Rectangle {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 10
                                    height: 10
                                    color: parent.modelData.color
                                    border.width: 1
                                    border.color: Theme.swatchLine
                                }
                                Chip {
                                    label: parent.modelData.hue + "° " + parent.modelData.kind
                                    on: side.p.accent_choice === parent.modelData.hue
                                    onClicked: if (!on) root.chooseAccent(parent.modelData.hue)
                                }
                            }
                        }
                    }

                    Item { width: 1; height: 8 }
                    RiceText { text: "CORES DO TERMINAL"; color: Theme.faint; font.pixelSize: 10; font.letterSpacing: 1.5 }
                    Row {
                        spacing: 3
                        Repeater {
                            model: ["red", "green", "yellow", "blue", "magenta", "cyan", "accent"]
                            Rectangle {
                                required property string modelData
                                width: (sideColumn.width - 6 * 3) / 7
                                height: 12
                                color: side.t[modelData] || "transparent"
                            }
                        }
                    }

                    // Mini Waybar e mini terminal pintados com as cores da prévia.
                    Rectangle {
                        width: parent.width
                        height: shot.height + 2
                        color: "transparent"
                        border.width: 1
                        border.color: Theme.swatchLine
                        Column {
                            id: shot
                            x: 1
                            y: 1
                            width: parent.width - 2
                            Rectangle {
                                width: parent.width
                                height: miniBar.implicitHeight + 8
                                color: side.c.background || Theme.bg
                                RiceText {
                                    id: miniBar
                                    x: 9
                                    anchors.verticalCenter: parent.verticalCenter
                                    textFormat: Text.StyledText
                                    font.pixelSize: 10
                                    color: side.c.muted || Theme.dim
                                    text: "<b>" + root.span(side.t.accent, "2") + "</b> 3 4"
                                }
                                RiceText {
                                    anchors.centerIn: parent
                                    textFormat: Text.StyledText
                                    font.pixelSize: 10
                                    text: root.span(side.t.accent, "16:40")
                                }
                                RiceText {
                                    anchors.right: parent.right
                                    anchors.rightMargin: 9
                                    anchors.verticalCenter: parent.verticalCenter
                                    textFormat: Text.StyledText
                                    font.pixelSize: 10
                                    text: root.span(side.t.green, "CPU") + " " + root.span(side.t.yellow, "RAM") + " " + root.span(side.t.cyan, "VOL")
                                }
                            }
                            Rectangle {
                                width: parent.width
                                height: miniTerm.implicitHeight + 16
                                color: side.c.background || Theme.bg
                                RiceText {
                                    id: miniTerm
                                    x: 10
                                    y: 8
                                    width: parent.width - 20
                                    textFormat: Text.StyledText
                                    font.pixelSize: Theme.small
                                    lineHeight: 1.3
                                    color: side.c.foreground || Theme.fg
                                    readonly property var t: side.t
                                    text: root.span(t.green, "eu") + "@lowlow " + root.span(t.accent, "~/rice") + " " + root.span(t.magenta, "(main)") + " ❯ ls<br>"
                                          + root.span(t.blue, "extras/&nbsp;&nbsp;gui/") + "&nbsp;&nbsp;README.md&nbsp;&nbsp;" + root.span(t.green, "instalar.sh") + "<br>"
                                          + "❯ lw doctor<br>"
                                          + root.span(t.cyan, "[ OK ]") + " matugen&nbsp;&nbsp;&nbsp;" + root.span(t.yellow, "[WARN]") + " cava<br>"
                                          + root.span(t.red, "[FAIL]") + " ytdl: não encontrado<br>"
                                          + "❯ " + root.span(side.c.foreground || Theme.fg, "█")
                                }
                            }
                        }
                    }
                }

                RiceText {
                    width: parent.width
                    visible: side.p === null
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.small
                    color: root.previewError ? Theme.red : Theme.faint
                    text: root.previewError ? "[ FAIL ] " + root.previewError : root.previewBusy ? "" : "selecione uma imagem"
                }
            }
        }
    }

    // name │ resolution │ format │ size                APPLY ⏎
    Item {
        id: info
        anchors.bottom: parent.bottom
        width: parent.width
        height: applyButton.height + Theme.footPad

        Rectangle { width: parent.width; height: 1; color: Theme.line }

        RiceText {
            anchors.verticalCenter: applyButton.verticalCenter
            width: parent.width - applyButton.width - 14
            elide: Text.ElideMiddle
            textFormat: Text.StyledText
            readonly property string sep: " <font color='" + Theme.faint + "'>│</font> "
            text: !root.selected ? "" :
                  "<b><font color='" + Theme.fg + "'>" + root.stem(root.selected.name) + "</font></b>" + sep
                  + root.resolution(root.selected) + sep
                  + root.selected.name.split(".").pop().toLowerCase() + sep
                  + root.megabytes(root.selected.bytes)
            color: Theme.dim
        }

        AccentButton {
            id: applyButton
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            label: applier.running ? "APLICANDO" : "APLICAR ⏎"
            enabledState: !applier.running && root.selected !== null
            onClicked: root.apply()
        }
    }

    // ================= ESPIAR =================
    // Por cima da janela inteira (barra lateral e rodapé incluídos), como no peekOn() do protótipo.
    Item {
        id: peek
        parent: root.Window.contentItem || root
        anchors.fill: parent
        z: 100
        visible: root.peeking

        readonly property var t: root.peekColors ? root.preview.terminal : ({})
        readonly property var c: root.peekColors ? root.preview.colors : ({})
        readonly property color accent: peek.t.accent || Theme.accent

        // Engole os cliques: nada embaixo reage enquanto espia.
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true }
        Rectangle { anchors.fill: parent; color: Theme.bg }
        // A miniatura segura o lugar enquanto a imagem inteira carrega.
        Image {
            anchors.fill: parent
            source: root.peeking && side.thumb ? "file://" + side.thumb : ""
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
        }
        Image {
            anchors.fill: parent
            source: root.peeking && root.selected ? "file://" + root.selected.path : ""
            sourceSize.width: peek.width
            sourceSize.height: peek.height
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
        }

        // A faixa no topo, nas cores da prévia: workspaces, relógio e CPU/RAM/VOL.
        Rectangle {
            width: parent.width
            height: Theme.peekBar
            visible: root.peekColors
            color: peek.c.background || Theme.bg
            RiceText {
                x: 14
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.StyledText
                color: peek.c.muted || Theme.dim
                text: "1&nbsp;&nbsp;<b>" + root.span(peek.t.accent, "2") + "</b>&nbsp;&nbsp;3&nbsp;&nbsp;4"
            }
            RiceText {
                anchors.centerIn: parent
                textFormat: Text.StyledText
                text: root.span(peek.t.accent, "16:40")
            }
            RiceText {
                anchors.right: parent.right
                anchors.rightMargin: 14
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.StyledText
                text: root.span(peek.t.green, "CPU 12%") + "&nbsp;&nbsp;&nbsp;" + root.span(peek.t.yellow, "RAM 41%")
                      + "&nbsp;&nbsp;&nbsp;" + root.span(peek.t.cyan, "VOL 60%")
            }
        }

        // ␣ espiando NOME · solte para voltar
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 22
            width: peekLabel.implicitWidth + 24
            height: peekLabel.implicitHeight + 10
            color: Theme.peekShade
            RiceText {
                id: peekLabel
                anchors.centerIn: parent
                textFormat: Text.StyledText
                font.pixelSize: Theme.small
                color: Theme.peekText
                text: "<b>" + root.span(peek.accent, "␣") + "</b> espiando <b>"
                      + root.span(peek.accent, root.selected ? root.stem(root.selected.name) : "") + "</b> · solte para voltar"
            }
        }
    }
}
