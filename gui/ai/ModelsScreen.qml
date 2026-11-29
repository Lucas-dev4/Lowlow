// ModelsScreen.qml — tela MODELOS de IA, como no protótipo (docs/prototipos/lw-ia.html): os modelos baixados no
// ollama, o que está na memória e quantos pedidos do lw cada um recebeu (USO). Só desenha "lw ai models";
// ⏎ é "lw ai load" (pela fila), u "lw ai unload", p "lw ai pull" (fluxo, com o % do ollama) e d d "lw ai rm".
// Embaixo, a pasta dos modelos (OLLAMA_MODELS do serviço ollama) e o espaço livre do disco dela.
import QtQuick
import Quickshell.Io
import qs
import qs.components

Item {
    id: root

    property Item keyTarget: null
    property var hook: null
    property var models: []
    property var store: null           // { path, origin, exists, free, total }
    property int sel: 0
    property string armed: ""          // d uma vez arma a remoção; d de novo no mesmo modelo apaga
    property string loading: ""
    readonly property var pulls: hook ? hook.pulls : ({})     // o download mora no gancho
    readonly property bool typing: name.activeFocus
    readonly property var current: models.length ? models[Math.min(sel, models.length - 1)] : null

    function load() { lister.call(["ai", "models", "--json"]); }
    function pick(i) { if (models.length) { sel = (i + models.length) % models.length; armed = ""; } }
    function human(b) { return !b ? "—" : b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : Math.round(b / 1e6) + " MB"; }
    function state(m) {
        if (root.pulls[m.name] !== undefined) return "baixando " + root.pulls[m.name] + "%";
        if (m.pulling !== null) return "baixando " + m.pulling + "%";
        if (root.loading === m.name) return "carregando…";
        return m.loaded ? "carregado" : "em disco";
    }
    function loadSel() {
        if (!current || current.loaded || loader.running) return;
        loading = current.name;
        loader.call(["ai", "load", current.name, "--json"]);
    }
    function unload() {
        if (!current || !current.loaded) { Status.say("[ WARN ] não está na memória", Theme.yel); return; }
        unloader.call(["ai", "unload", current.name, "--json"]);
    }
    function remove() {
        if (!current) return;
        if (armed !== current.name) { armed = current.name; Status.say("[ WARN ] d de novo apaga " + current.name + " do disco", Theme.yel); return; }
        armed = "";
        remover.call(["ai", "rm", current.name, "--json"]);
    }
    function handleKey(event) {
        switch (event.key) {
        case Qt.Key_J: case Qt.Key_Down: pick(sel + 1); return true;
        case Qt.Key_K: case Qt.Key_Up: pick(sel - 1); return true;
        case Qt.Key_Return: case Qt.Key_Enter: loadSel(); return true;
        case Qt.Key_U: unload(); return true;
        case Qt.Key_D: remove(); return true;
        case Qt.Key_P: name.forceActiveFocus(); return true;
        case Qt.Key_X: if (hook) hook.stopPull(); return true;
        }
        return false;
    }

    Component.onCompleted: load()
    function externalChange() { load(); }
    // O carregado muda sozinho (keep_alive) e outro processo pode estar baixando: relê.
    Timer { interval: 3000; repeat: true; running: root.visible; onTriggered: root.load() }

    RiceCommand {
        id: lister
        onSucceeded: data => { root.models = data.models; root.store = data.store || null; root.sel = Math.min(root.sel, Math.max(0, data.models.length - 1)); }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: loader
        onSucceeded: data => { root.loading = ""; Status.say("[ OK ] " + data.model + " carregado", Theme.ok); root.load(); if (root.hook) root.hook.refresh(); }
        onFailed: message => { root.loading = ""; Status.say("[ FAIL ] " + message, Theme.red); }
    }
    RiceCommand {
        id: unloader
        onSucceeded: data => { Status.say("[ OK ] " + data.model + " descarregado", Theme.ok); root.load(); if (root.hook) root.hook.refresh(); }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: remover
        onSucceeded: data => { Status.say("[ OK ] " + data.model + " apagado", Theme.ok); root.load(); }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    Connections {
        target: root.hook
        function onAnswered() { root.load(); }
    }

    RiceHeader {
        id: title
        title: "MODELOS"
        note: root.models.length + (root.models.length === 1 ? " instalado" : " instalados")
    }

    Row {
        id: bar
        anchors.top: title.bottom
        anchors.topMargin: 12
        width: parent.width
        spacing: 10
        RiceText { anchors.verticalCenter: parent.verticalCenter; text: "baixar:"; color: Theme.faint }
        Rectangle {
            width: 260; height: 24
            color: Theme.panel
            border.width: 1
            border.color: name.activeFocus ? Theme.accent : Theme.line
            TextInput {
                id: name
                anchors.fill: parent
                anchors.leftMargin: 8
                anchors.rightMargin: 8
                verticalAlignment: TextInput.AlignVCenter
                clip: true
                color: Theme.fg
                selectionColor: Theme.accent
                font.family: Theme.font
                font.pixelSize: Theme.fontSize
                Keys.onEscapePressed: { text = ""; root.keyTarget.forceActiveFocus(); }
                Keys.onReturnPressed: { if (root.hook) root.hook.pull(text); text = ""; root.keyTarget.forceActiveFocus(); }
            }
            RiceText { x: 8; anchors.verticalCenter: parent.verticalCenter; visible: !name.text && !name.activeFocus; text: "p · nome do ollama.com/library"; color: Theme.faint }
        }
        RiceText {
            anchors.verticalCenter: parent.verticalCenter
            text: "⏎ carregar · u descarregar · p baixar · x para o download · d d apagar"
            color: Theme.faint
            font.pixelSize: Theme.small
        }
    }

    Rectangle {
        id: table
        anchors.top: bar.bottom
        anchors.topMargin: 14
        anchors.bottom: storeLine.top
        anchors.bottomMargin: 8
        width: parent.width
        color: Theme.panel
        border.width: 1
        border.color: Theme.line
        clip: true

        readonly property real wide: (width - 28 - 24 - 90 - 80 - 70 - 130) / 2.6

        Row {
            id: head
            x: 14; y: 10
            RiceText { width: 24; text: "" }
            Repeater {
                model: [["MODELO", table.wide * 1.6], ["TAMANHO", 90], ["QUANT", 80], ["CTX", 70], ["USO", table.wide], ["ESTADO", 130]]
                RiceText { required property var modelData; width: modelData[1]; text: modelData[0]; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
            }
        }
        Column {
            anchors.top: head.bottom
            anchors.topMargin: 6
            x: 14
            width: parent.width - 28
            Repeater {
                model: root.models
                Rectangle {
                    id: mrow
                    required property var modelData
                    required property int index
                    readonly property bool on: root.sel === index
                    width: parent.width
                    height: 28
                    color: on ? Theme.accentA : "transparent"
                    Rectangle { width: 2; height: parent.height; color: Theme.accent; visible: mrow.on }
                    Row {
                        anchors.verticalCenter: parent.verticalCenter
                        RiceText { width: 24; leftPadding: 8; text: mrow.modelData.loaded ? "●" : ""; color: Theme.accent }
                        RiceText { width: table.wide * 1.6; elide: Text.ElideRight; text: mrow.modelData.name; color: mrow.on ? Theme.fg : Theme.dim }
                        RiceText { width: 90; text: root.human(mrow.modelData.size); color: Theme.dim }
                        RiceText { width: 80; text: mrow.modelData.quant || "—"; color: Theme.dim }
                        RiceText { width: 70; text: mrow.modelData.ctx ? Math.round(mrow.modelData.ctx / 1024) + "k" : "—"; color: Theme.dim }
                        Item {
                            width: table.wide; height: 16
                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - 60; height: 4
                                color: Theme.raise
                                Rectangle { height: parent.height; width: parent.width * mrow.modelData.share / 100; color: Theme.accent }
                            }
                            RiceText { anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; text: String(mrow.modelData.uses); color: Theme.faint; font.pixelSize: Theme.small }
                        }
                        Row {
                            spacing: 6
                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                width: 7; height: 7; radius: 4
                                color: root.state(mrow.modelData).indexOf("baixando") === 0 || root.loading === mrow.modelData.name ? Theme.yel : mrow.modelData.loaded ? Theme.ok : Theme.faint
                            }
                            RiceText { text: root.armed === mrow.modelData.name ? "d de novo apaga" : root.state(mrow.modelData); color: root.armed === mrow.modelData.name ? Theme.red : Theme.dim }
                        }
                    }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { root.sel = mrow.index; root.armed = ""; root.keyTarget.forceActiveFocus(); } }
                }
            }
            RiceText {
                visible: !root.models.length
                topPadding: 6
                text: "nenhum modelo baixado · p e um nome (ex.: llama3.2:3b, qwen2.5-coder:7b)"
                color: Theme.faint
            }
        }
    }

    // Onde os modelos moram e quanto cabe ainda.
    Item {
        id: storeLine
        anchors.bottom: cmdBox.top
        anchors.bottomMargin: 8
        width: parent.width
        height: storeText.implicitHeight
        RiceText {
            id: storeText
            width: parent.width - freeText.implicitWidth - 16
            elide: Text.ElideMiddle
            text: !root.store ? "pasta dos modelos: —" : "pasta dos modelos: " + root.store.path + (root.store.exists ? "" : " (não existe)") + "  · " + root.store.origin
            color: Theme.dim
            font.pixelSize: Theme.small
        }
        RiceText {
            id: freeText
            anchors.right: parent.right
            text: !root.store || root.store.free === null ? "livre: —"
                  : "livre: " + root.human(root.store.free) + " de " + root.human(root.store.total)
                    + " · modelos: " + root.human(root.models.reduce((n, m) => n + (m.size || 0), 0))
            color: root.store && root.store.free !== null && root.store.free < 10e9 ? Theme.yel : Theme.dim
            font.pixelSize: Theme.small
        }
    }

    // O comando de verdade do que está escolhido.
    Rectangle {
        id: cmdBox
        anchors.bottom: parent.bottom
        width: parent.width
        height: cmd.implicitHeight + 14
        color: "transparent"
        border.width: 1
        border.color: Theme.line2
        RiceText {
            id: cmd
            x: 10; y: 7
            width: parent.width - 20
            elide: Text.ElideRight
            font.pixelSize: Theme.small
            color: Theme.dim
            text: !root.current ? "$ ollama list" : root.current.pulling !== null ? "$ ollama pull " + root.current.name
                  : root.current.loaded ? "$ ollama stop " + root.current.name + "   # u descarrega e libera a memória"
                  : "$ ollama run " + root.current.name + " \"\"   # ⏎ carrega sem abrir chat"
        }
    }
}
