// SendScreen.qml — tela ENVIAR: arrastar qualquer arquivo e mandar para o destino escolhido, como no protótipo
// (docs/prototipos/lw-servidor.html). Só desenha o que "lw send list" manda e chama "lw send push" (fluxo, uma
// linha por andamento) e "lw send receive". Os destinos vêm de [send] destinations no config.toml.
import QtQuick
import Quickshell.Io
import qs
import qs.components

Item {
    id: root

    property Item keyTarget: null
    property int sel: 0
    property var info: ({ destinations: [], missing: [], receive: { dir: "", devices: [], recent: [] } })
    property var warnings: []
    property var xfers: []          // o que foi mandado nesta abertura: { file, name, size, dest, percent, speed, state, note }
    property string seen: ""        // o recebido mais novo da última leitura (para avisar o que chegou)
    property bool loaded: false

    readonly property var dests: info.destinations
    readonly property var current: dests[Math.min(sel, dests.length - 1)] || null
    readonly property bool busy: pusher.running
    readonly property var received: (info.receive.recent || []).map(r => ({ name: r.name, size: r.size, state: "recebido", percent: 100, dir: "↓" }))
    readonly property var rows: xfers.concat(received)
    readonly property int going: xfers.filter(x => x.state === "enviando" || x.state === "esperando").length

    function load() { reader.call(["send", "list", "--json"]); }
    function move(d) { if (dests.length) sel = (sel + d + dests.length) % dests.length; }
    function human(b) {
        if (b === null || b === undefined) return "pasta";
        return b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : b >= 1e6 ? (b / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1e3)) + " KB";
    }
    function kind(name) {
        const e = String(name).split(".").pop().toLowerCase();
        return ({ pdf: "PDF", zip: "ZIP", rar: "ZIP", "7z": "ZIP", gz: "ZIP", mp4: "VÍDEO", mkv: "VÍDEO", webm: "VÍDEO",
                  mp3: "ÁUDIO", flac: "ÁUDIO", ogg: "ÁUDIO", jpg: "IMG", jpeg: "IMG", png: "IMG", gif: "IMG", webp: "IMG",
                  iso: "ISO", exe: "EXE", txt: "TXT", md: "TXT", c: "CÓD", py: "CÓD", lua: "CÓD" })[e] || "ARQ";
    }

    // Manda os arquivos para o destino escolhido (um envio por vez; x para).
    function send(files) {
        files = files.filter(f => f !== "");
        if (!files.length) return;
        const d = current;
        if (busy) { Status.say("[ WARN ] espere o envio terminar (x para)", Theme.yel); return; }
        if (!d) { Status.say("[ WARN ] nenhum destino · ponha em [send] destinations no config.toml", Theme.yel); return; }
        if (!d.ready) { Status.say("[ WARN ] " + d.name + ": " + d.note, Theme.yel); return; }
        xfers = files.map(f => ({ file: f, name: f.split("/").pop(), size: null, dest: d.name, percent: 0, speed: "", state: "esperando", note: "" }))
                     .concat(xfers);
        pusher.command = Theme.lw.concat(["send", "push", d.id]).concat(files);
        pusher.running = true;
        Status.say("[ ↑ ] " + files.length + (files.length === 1 ? " arquivo → " : " arquivos → ") + d.name, Theme.accent);
    }
    function cancel() {
        if (!busy) return;
        pusher.running = false;
        xfers = xfers.map(x => x.state === "enviando" || x.state === "esperando" ? Object.assign({}, x, { state: "parado" }) : x);
        Status.say("[ WARN ] envio parado", Theme.yel);
    }
    // Atualiza a linha do arquivo com um evento do fluxo.
    function update(ev) {
        if (ev.finished) {
            Status.say(ev.failed ? "[ FAIL ] " + ev.failed + " de " + (ev.sent + ev.failed) + " não foram para " + ev.dest
                                 : "[ OK ] " + ev.sent + (ev.sent === 1 ? " arquivo em " : " arquivos em ") + ev.dest, ev.failed ? Theme.red : Theme.ok);
            return;
        }
        if (!ev.file) { if (ev.error) Status.say("[ FAIL ] " + ev.error, Theme.red); return; }
        const i = xfers.findIndex(x => x.file === ev.file && (x.state === "esperando" || x.state === "enviando"));
        if (i < 0) return;
        const x = Object.assign({}, xfers[i]);
        if (ev.size !== undefined) x.size = ev.size;
        if (ev.percent !== undefined) { x.percent = ev.percent; x.state = "enviando"; }
        if (ev.speed) x.speed = ev.speed;
        if (ev.done) { x.state = "pronto"; x.percent = 100; x.note = ev.note || ""; }
        if (ev.error) { x.state = "erro"; x.note = ev.error; }
        const copy = xfers.slice();
        copy[i] = x;
        xfers = copy;
    }

    function handleKey(event) {
        switch (event.key) {
        case Qt.Key_J: case Qt.Key_Down: move(1); return true;
        case Qt.Key_K: case Qt.Key_Up: move(-1); return true;
        case Qt.Key_Return: case Qt.Key_Enter: if (!picker.running) picker.running = true; return true;
        case Qt.Key_X: cancel(); return true;
        case Qt.Key_R: load(); return true;
        case Qt.Key_E: if (!receiver.running) receiver.call(["send", "receive", "--json"]); return true;
        }
        return false;
    }

    Component.onCompleted: load()
    function externalChange() { load(); }
    // O celular entra e sai do alcance e os recebidos chegam: relê a cada 5 s.
    Timer { interval: 5000; repeat: true; running: root.visible; onTriggered: root.load() }

    RiceCommand {
        id: reader
        onSucceeded: (data, warnings) => {
            const top = data.receive.recent.length ? data.receive.recent[0].name + data.receive.recent[0].at : "";
            if (root.loaded && top && top !== root.seen) Status.say("[ ↓ ] chegou " + data.receive.recent[0].name, Theme.ok);
            root.seen = top;
            root.loaded = true;
            root.info = data;
            root.warnings = warnings;
            root.sel = Math.min(root.sel, Math.max(0, data.destinations.length - 1));
        }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: receiver
        onSucceeded: data => {
            root.info = Object.assign({}, root.info, { receive: data.receive });
            Status.say("[ OK ] " + (data.changed.length ? data.changed.join(", ") + " → " + data.dir : "já recebia em " + data.dir) + " · " + data.note, Theme.ok);
        }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    // O envio: uma linha JSON por andamento (Theme.lw: o sinal de parar chega).
    Process {
        id: pusher
        stdout: SplitParser {
            onRead: line => { try { root.update(JSON.parse(line)); } catch (e) {} }
        }
        onExited: root.load()
    }
    // O seletor de arquivo do sistema (zenity): vários de uma vez.
    Process {
        id: picker
        command: ["zenity", "--file-selection", "--multiple", "--separator=\n", "--title=LW — enviar para " + (root.current ? root.current.name : "…")]
        stdout: StdioCollector { onStreamFinished: root.send(text.split("\n")) }
    }

    // Arrastar de qualquer lugar da tela.
    DropArea {
        id: drop
        anchors.fill: parent
        keys: ["text/uri-list"]
        onDropped: event => root.send(event.urls.map(u => decodeURIComponent(String(u).replace(/^file:\/\//, ""))))
    }

    RiceHeader {
        id: title
        title: "ENVIAR"
        note: root.busy ? root.going + " em andamento" : root.dests.length + (root.dests.length === 1 ? " destino" : " destinos")
        noteColor: root.busy ? Theme.yel : Theme.dim
        RiceText {
            text: "j/k destino · ⏎ escolher arquivos · x para · e receber aqui · r relê"
            color: Theme.faint
            font.pixelSize: Theme.small
        }
    }

    // ---- esquerda: soltar e as transferências
    Rectangle {
        id: dropBox
        anchors.top: title.bottom
        anchors.topMargin: 14
        anchors.left: parent.left
        anchors.right: right.left
        anchors.rightMargin: 12
        height: 160
        color: drop.containsDrag ? Theme.accentA : Theme.panel
        border.width: 1
        border.color: drop.containsDrag ? Theme.accent : Theme.line2
        Column {
            anchors.centerIn: parent
            spacing: 6
            RiceText { anchors.horizontalCenter: parent.horizontalCenter; text: "⇪"; color: Theme.accent; font.pixelSize: 26 }
            RiceText { anchors.horizontalCenter: parent.horizontalCenter; text: drop.containsDrag ? "solte para mandar para " + (root.current ? root.current.name : "…") : "arraste qualquer arquivo aqui"; color: Theme.fg }
            RiceText { anchors.horizontalCenter: parent.horizontalCenter; text: "ou ⏎ / clique pra escolher · foto, vídeo, zip, iso, pasta…"; color: Theme.faint; font.pixelSize: Theme.small }
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (!picker.running) picker.running = true }
    }

    Rectangle {
        anchors.top: dropBox.bottom
        anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: dropBox.right
        color: Theme.panel
        border.width: 1
        border.color: Theme.line
        clip: true

        Item {
            id: xferHead
            x: 14; y: 12
            width: parent.width - 28
            height: 18
            RiceText { text: "TRANSFERÊNCIAS"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
            RiceText { anchors.right: parent.right; text: root.going ? root.going + " em andamento" : ""; color: Theme.faint; font.pixelSize: Theme.small }
        }
        Flickable {
            anchors.top: xferHead.bottom
            anchors.topMargin: 6
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 12
            x: 14
            width: parent.width - 28
            contentHeight: xferList.height
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: xferList
                width: parent.width
                Repeater {
                    model: root.rows
                    Item {
                        id: xrow
                        required property var modelData
                        readonly property bool down: modelData.dir === "↓"
                        readonly property color tone: modelData.state === "erro" ? Theme.red : modelData.state === "pronto" || down ? Theme.ok : Theme.dim
                        width: xferList.width
                        height: modelData.note ? 42 : 28
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
                        RiceText { y: 6; width: 16; text: xrow.down ? "↓" : "↑"; color: xrow.down ? Theme.ok : Theme.accent }
                        Tag { x: 22; y: 4; label: root.kind(xrow.modelData.name); tint: Theme.dim }
                        RiceText {
                            x: 80; y: 6
                            width: parent.width - 80 - 250
                            elide: Text.ElideMiddle
                            text: xrow.modelData.name + "  " + root.human(xrow.modelData.size) + (xrow.down ? " em " + root.info.receive.dir.split("/").pop() : " → " + xrow.modelData.dest)
                            color: Theme.fg
                        }
                        Rectangle {
                            x: parent.width - 240; y: 11
                            width: 120; height: 6
                            color: Theme.raise
                            Rectangle { height: parent.height; width: parent.width * xrow.modelData.percent / 100; color: xrow.modelData.state === "erro" ? Theme.red : xrow.modelData.percent >= 100 ? Theme.ok : Theme.accent }
                        }
                        RiceText {
                            anchors.right: parent.right; y: 6
                            width: 110
                            horizontalAlignment: Text.AlignRight
                            text: xrow.modelData.state === "enviando" ? xrow.modelData.percent + "%" + (xrow.modelData.speed ? " · " + xrow.modelData.speed : "") : xrow.modelData.state
                            color: xrow.tone
                        }
                        RiceText {
                            visible: !!xrow.modelData.note
                            x: 80; y: 24
                            width: parent.width - 80
                            elide: Text.ElideRight
                            text: xrow.modelData.note || ""
                            color: xrow.modelData.state === "erro" ? Theme.red : Theme.faint
                            font.pixelSize: Theme.small
                        }
                    }
                }
                RiceText {
                    visible: !root.rows.length
                    topPadding: 4
                    text: "nada enviado nem recebido ainda"
                    color: Theme.faint
                }
            }
        }
    }

    // ---- direita: para onde, receber e o comando
    Rectangle {
        id: right
        anchors.top: dropBox.top
        anchors.bottom: parent.bottom
        anchors.right: parent.right
        width: 340
        color: Theme.panel
        border.width: 1
        border.color: Theme.line

        Column {
            id: side
            x: 14; y: 12
            width: parent.width - 28
            spacing: 2

            Item {
                width: parent.width; height: 20
                RiceText { text: "PARA ONDE"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                RiceText { anchors.right: parent.right; text: "j/k"; color: Theme.faint; font.pixelSize: Theme.small }
            }
            Repeater {
                model: root.dests
                Rectangle {
                    id: dline
                    required property var modelData
                    required property int index
                    readonly property bool on: root.sel === index
                    width: side.width
                    height: 40
                    color: on ? Theme.accentA : "transparent"
                    Rectangle { width: 2; height: parent.height; color: Theme.accent; visible: dline.on }
                    Rectangle { x: 10; y: 11; width: 7; height: 7; color: dline.modelData.ready ? Theme.ok : Theme.red }
                    RiceText { x: 24; y: 4; width: parent.width - 30; elide: Text.ElideRight; text: dline.modelData.name; color: dline.on ? Theme.fg : Theme.dim }
                    RiceText {
                        x: 24; y: 21; width: parent.width - 30; elide: Text.ElideRight
                        text: dline.modelData.ready ? dline.modelData.label + (dline.modelData.auto ? " · achado agora" : "") : dline.modelData.note
                        color: dline.modelData.ready ? Theme.faint : Theme.red
                        font.pixelSize: Theme.small
                    }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.sel = dline.index }
                }
            }
            RiceText {
                visible: !root.dests.length
                width: side.width
                wrapMode: Text.Wrap
                topPadding: 4
                color: Theme.faint
                text: root.loaded ? "nenhum destino. Ponha em ~/.config/lw/config.toml, em [send] destinations: \"Casa\" = \"pasta:/mnt/casa\"" : "lendo…"
            }
            // O que falta instalar e o que não deu para entender na config.
            Repeater {
                model: root.info.missing.filter(m => m.command !== "zenity" || !root.dests.length)
                RiceText {
                    required property var modelData
                    width: side.width; topPadding: 6
                    wrapMode: Text.Wrap
                    color: Theme.faint; font.pixelSize: Theme.small
                    text: "sem " + modelData.command + ": " + modelData.why + " · sudo pacman -S " + modelData.package
                }
            }
            Repeater {
                model: root.warnings
                RiceText {
                    required property var modelData
                    width: side.width; topPadding: 6
                    wrapMode: Text.Wrap
                    color: Theme.yel; font.pixelSize: Theme.small
                    text: "[ WARN ] " + modelData
                }
            }

            Item { width: 1; height: 14 }
            RiceText { text: "RECEBER"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5; bottomPadding: 4 }
            Item {
                width: side.width; height: 24
                RiceText { anchors.verticalCenter: parent.verticalCenter; text: "o celular manda para cá (e)"; color: Theme.dim }
                RiceText {
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    text: root.info.receive.ready ? "[ ligado ]" : "[ desligado ]"
                    font.bold: true
                    color: root.info.receive.ready ? Theme.ok : Theme.faint
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (!receiver.running) receiver.call(["send", "receive", "--json"]) }
            }
            RiceText {
                width: side.width
                wrapMode: Text.Wrap
                color: Theme.faint
                font.pixelSize: Theme.small
                text: !root.info.receive.kdeconnect ? "sem o KDE Connect · sudo pacman -S kdeconnect"
                      : !root.info.receive.devices.length ? "nenhum aparelho pareado; pareie pelo app do celular"
                      : "chega em " + root.info.receive.dir + " · " + root.info.receive.devices.map(d => d.name + (d.here ? "" : " (ainda não)")).join(", ")
            }
        }

        // O comando de verdade.
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: 12
            height: cmdText.implicitHeight + 14
            color: "transparent"
            border.width: 1
            border.color: Theme.line2
            RiceText {
                id: cmdText
                x: 10; y: 7
                width: parent.width - 20
                wrapMode: Text.WrapAnywhere
                font.pixelSize: Theme.small
                color: Theme.dim
                text: root.current ? "$ " + root.current.command : "—"
            }
        }
    }
}
