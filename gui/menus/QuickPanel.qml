// QuickPanel.qml — o painel rápido (SUPER+CTRL+Espaço), como no protótipo docs/prototipos/lw-menus.html:
// seis botões (Wi-Fi, Bluetooth, não perturbe, luz noturna, microfone, modo jogo), volume, brilho, saída de
// áudio, o que toca no cliamp e energia. O estado é o "lw menu quick"; cada mudança, um "lw menu set".
// Reiniciar e desligar pedem segurar 1 s (o "lw menu power" ainda exige --yes, que só este botão manda).
import QtQuick
import qs
import qs.components

Item {
    id: root

    signal done(string message)
    signal close()

    property var info: null
    property int sel: 0
    property var waiting: null
    readonly property var toggles: info ? info.toggles : []

    width: 400
    implicitHeight: box.height

    function load() { if (!reader.running) reader.call(["menu", "quick", "--json"]); }
    // Uma mudança por vez; a última pedida no meio espera a vez (arrastar o volume manda muitas).
    function send(args) {
        if (setter.running) { waiting = args; return; }
        setter.call(["menu"].concat(args).concat(["--json"]));
    }
    function flip(i) {
        const t = toggles[i];
        if (!t) return;
        if (!t.ready) { done("[ WARN ] " + t.name + ": " + t.text); return; }
        const copy = toggles.slice();
        copy[i] = Object.assign({}, t, { on: !t.on });
        info = Object.assign({}, info, { toggles: copy });
        send(["set", t.id, t.on ? "off" : "on"]);
    }
    function nudge(d) {
        if (!info || !info.volume.ready) return;
        const v = Math.max(0, Math.min(100, info.volume.value + d));
        info = Object.assign({}, info, { volume: Object.assign({}, info.volume, { value: v }) });
        send(["set", "volume", String(v)]);
    }
    function nextSink() {
        const list = info ? info.sinks : [];
        if (list.length < 2) return;
        const i = list.findIndex(s => s.default);
        send(["set", "sink", list[(i + 1) % list.length].name]);
    }
    function key(event) {
        const n = toggles.length;
        if (!n) return event.key === Qt.Key_Escape ? (close(), true) : false;
        switch (event.key) {
        case Qt.Key_Right: case Qt.Key_L: sel = (sel + 1) % n; return true;
        case Qt.Key_Left: case Qt.Key_H: sel = (sel + n - 1) % n; return true;
        case Qt.Key_Down: case Qt.Key_J: sel = (sel + 3) % n; return true;
        case Qt.Key_Up: case Qt.Key_K: sel = (sel + n - 3) % n; return true;
        case Qt.Key_Space: case Qt.Key_Return: case Qt.Key_Enter: flip(sel); return true;
        case Qt.Key_Minus: nudge(-5); return true;
        case Qt.Key_Plus: case Qt.Key_Equal: nudge(5); return true;
        case Qt.Key_Escape: close(); return true;
        }
        return false;
    }

    RiceCommand {
        id: reader
        onSucceeded: data => root.info = data
        onFailed: message => root.done("[ FAIL ] " + message)
    }
    RiceCommand {
        id: setter
        onSucceeded: () => { if (root.waiting) { const a = root.waiting; root.waiting = null; root.send(a); } else root.load(); }
        onFailed: message => { root.done("[ FAIL ] " + message); root.waiting = null; root.load(); }
    }
    RiceCommand {
        id: powerer
        onSucceeded: () => root.close()
        onFailed: message => root.done("[ FAIL ] " + message)
    }
    // O tempo de música anda: relê com o painel aberto.
    Timer { interval: 2000; repeat: true; running: root.visible; onTriggered: root.load() }

    Rectangle {
        id: box
        width: parent.width
        height: column.height
        color: Theme.panel
        border.color: Theme.line2
        RiceText { text: "┌"; color: Theme.faint; font.pixelSize: Theme.small; x: 6; y: 4 }
        RiceText { text: "┐"; color: Theme.faint; font.pixelSize: Theme.small; anchors.right: parent.right; anchors.rightMargin: 6; y: 4 }

        Column {
            id: column
            width: parent.width

            Column {
                x: 14
                width: parent.width - 28
                topPadding: 14
                bottomPadding: 14
                spacing: 10

                Item {
                    width: parent.width
                    height: title.implicitHeight
                    RiceText { id: title; text: "PAINEL RÁPIDO"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                    RiceText { anchors.right: parent.right; color: Theme.faint; font.pixelSize: Theme.small
                               text: root.info ? root.info.user + " · " + root.info.uptime : "…" }
                }

                Grid {
                    columns: 3
                    spacing: 8
                    width: parent.width
                    Repeater {
                        model: root.toggles
                        Rectangle {
                            id: tile
                            required property var modelData
                            required property int index
                            width: (parent.width - 16) / 3
                            height: 44
                            color: modelData.on ? Theme.accentA : "transparent"
                            border.color: modelData.on ? Theme.accent : Theme.line2
                            opacity: modelData.ready ? 1 : 0.5
                            Rectangle {
                                visible: tile.index === root.sel
                                anchors.fill: parent
                                anchors.margins: -3
                                color: "transparent"
                                border.color: Theme.hot
                            }
                            Column {
                                x: 10
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - 20
                                RiceText { text: tile.modelData.name; color: Theme.fg; elide: Text.ElideRight; width: parent.width }
                                RiceText { text: tile.modelData.text; color: tile.modelData.on ? Theme.accent : Theme.faint
                                           font.pixelSize: Theme.small; elide: Text.ElideRight; width: parent.width }
                            }
                            MouseArea { anchors.fill: parent; onClicked: { root.sel = tile.index; root.flip(tile.index); } }
                        }
                    }
                }

                Slider { label: "volume"; part: "volume"; info: root.info ? root.info.volume : null; low: 0 }
                Slider { label: "brilho"; part: "brightness"; info: root.info ? root.info.brightness : null; low: 5 }

                Item {
                    width: parent.width
                    height: 20
                    readonly property var current: root.info ? root.info.sinks.find(s => s.default) : null
                    RiceText { text: "saída"; color: Theme.dim; width: 70 }
                    RiceText { x: 80; width: parent.width - 150; elide: Text.ElideRight; color: Theme.fg
                               text: parent.current ? parent.current.description : "—" }
                    Rectangle {
                        anchors.right: parent.right
                        visible: root.info && root.info.sinks.length > 1
                        width: swap.implicitWidth + 10
                        height: swap.implicitHeight
                        color: "transparent"
                        border.color: Theme.line2
                        RiceText { id: swap; anchors.centerIn: parent; text: "trocar"; color: Theme.dim; font.pixelSize: Theme.small }
                        MouseArea { anchors.fill: parent; onClicked: root.nextSink() }
                    }
                }

                Rectangle {
                    width: parent.width
                    height: 58
                    color: "transparent"
                    border.color: Theme.line
                    readonly property var p: root.info ? root.info.player : null
                    Column {
                        x: 10; y: 8
                        width: parent.width - 110
                        RiceText { width: parent.width; elide: Text.ElideRight; color: Theme.fg
                                   text: parent.parent.p && parent.parent.p.ready ? parent.parent.p.title : "nada tocando" }
                        RiceText { width: parent.width; elide: Text.ElideRight; color: Theme.faint; font.pixelSize: Theme.small
                                   text: "cliamp" + (parent.parent.p && parent.parent.p.artist ? " · " + parent.parent.p.artist : "") }
                    }
                    Row {
                        anchors { right: parent.right; rightMargin: 10; top: parent.top; topMargin: 10 }
                        spacing: 12
                        Repeater {
                            model: [["⏮", "prev"], [root.info && root.info.player.playing ? "⏸" : "▶", "toggle"], ["⏭", "next"]]
                            RiceText {
                                required property var modelData
                                text: modelData[0]
                                color: press.containsMouse ? Theme.accent : Theme.dim
                                MouseArea { id: press; anchors.fill: parent; hoverEnabled: true; onClicked: root.send(["media", parent.modelData[1]]) }
                            }
                        }
                    }
                    Rectangle {
                        x: 10; y: parent.height - 10
                        width: parent.width - 20
                        height: 3
                        color: Theme.raise
                        Rectangle { height: parent.height; color: Theme.accent
                                    width: parent.width * ((parent.parent.p && parent.parent.p.progress) || 0) / 100 }
                    }
                }

                Item {
                    width: parent.width
                    height: 18
                    RiceText { text: root.info ? root.info.battery : ""; color: Theme.dim; font.pixelSize: Theme.small }
                    RiceText { anchors.right: parent.right; text: root.info ? root.info.network : ""; color: Theme.dim; font.pixelSize: Theme.small }
                }

                Row {
                    spacing: 6
                    width: parent.width
                    Repeater {
                        model: [["bloquear", "lock", false], ["suspender", "suspend", false], ["reiniciar", "reboot", true], ["desligar", "poweroff", true]]
                        Rectangle {
                            id: button
                            required property var modelData
                            readonly property bool hold: modelData[2]
                            property real held: 0
                            width: (parent.width - 18) / 4
                            height: 28
                            clip: true
                            color: "transparent"
                            border.color: hold && mouse.containsMouse ? Theme.red : Theme.line2
                            Rectangle { width: parent.width * button.held; height: parent.height; color: Qt.alpha(Theme.red, 0.25) }
                            RiceText { anchors.centerIn: parent; text: button.modelData[0]; color: mouse.containsMouse ? Theme.fg : Theme.dim }
                            // Segurar 1 s: a barra enche; soltar antes desiste.
                            Timer {
                                id: fill
                                interval: 16
                                repeat: true
                                property real began: 0
                                onTriggered: {
                                    button.held = Math.min(1, (Date.now() - began) / 1000);
                                    if (button.held >= 1) { stop(); button.held = 0; root.power(button.modelData[1]); }
                                }
                            }
                            MouseArea {
                                id: mouse
                                anchors.fill: parent
                                hoverEnabled: true
                                onPressed: { if (!button.hold) { root.power(button.modelData[1]); return; } fill.began = Date.now(); fill.start(); }
                                onReleased: { fill.stop(); button.held = 0; }
                                onExited: { fill.stop(); button.held = 0; }
                            }
                        }
                    }
                }
                RiceText { width: parent.width; wrapMode: Text.Wrap; text: "reiniciar e desligar: segure 1 s (evita clique sem querer)"; color: Theme.faint; font.pixelSize: Theme.small }
            }

            Rectangle {
                width: parent.width
                height: 26
                color: "transparent"
                Rectangle { width: parent.width; height: 1; color: Theme.line }
                RiceText {
                    x: 14
                    anchors.verticalCenter: parent.verticalCenter
                    font.pixelSize: Theme.small
                    color: Theme.faint
                    text: "←→↑↓ mover   espaço ligar   -/+ volume   esc fechar"
                }
            }
        }
    }

    function power(op) { powerer.call(["menu", "power", op].concat(op === "reboot" || op === "poweroff" ? ["--yes"] : []).concat(["--json"])); }

    // Uma linha de volume ou brilho: arrastar manda o valor (a fila do send() junta os do meio).
    component Slider: Item {
        id: slider
        property string label
        property string part
        property var info
        property int low: 0
        property int shown: info ? info.value : 0
        onInfoChanged: if (!drag.pressed && info) shown = info.value
        visible: !!(info && info.ready)
        width: parent.width
        height: 20
        RiceText { text: slider.label; color: Theme.dim; width: 70; anchors.verticalCenter: parent.verticalCenter }
        Rectangle {
            id: track
            x: 80
            width: parent.width - 130
            height: 6
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.raise
            Rectangle { width: parent.width * slider.shown / 100; height: parent.height; color: Qt.alpha(Theme.accent, 0.5) }
            Rectangle { x: parent.width * slider.shown / 100 - 5; width: 10; height: 14; anchors.verticalCenter: parent.verticalCenter; color: Theme.accent }
            MouseArea {
                id: drag
                anchors.fill: parent
                anchors.margins: -6
                function pick(mx) {
                    slider.shown = Math.max(slider.low, Math.min(100, Math.round((mx - 6) / track.width * 100)));
                    root.send(["set", slider.part, String(slider.shown)]);
                }
                onPressed: mouse => pick(mouse.x)
                onPositionChanged: mouse => { if (pressed) pick(mouse.x); }
            }
        }
        RiceText { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: slider.shown + "%"; color: Theme.fg }
    }
}
