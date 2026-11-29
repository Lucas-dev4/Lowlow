// PromptsScreen.qml — tela PROMPTS de IA, como no protótipo (docs/prototipos/lw-ia.html): os prompts salvos, que
// viram comando (lw ai run ID, com a entrada pelo pipe). Só desenha "lw ai prompt list"; ⏎ testa com uma
// entrada digitada ("lw ai run ID TEXTO --lines", pela fila), e edita o template, a cria, d d apaga
// ("lw ai prompt save|remove", com backup do prompts.json).
import QtQuick
import Quickshell.Io
import qs
import qs.components

Item {
    id: root

    property Item keyTarget: null
    property var hook: null
    property var items: []
    property int sel: 0
    property string armed: ""
    property bool editing: false
    property string output: ""
    property string outState: ""
    readonly property bool typing: sample.activeFocus || newName.activeFocus || editor.activeFocus
    readonly property var current: items.length ? items[Math.min(sel, items.length - 1)] : null

    function load() { lister.call(["ai", "prompt", "list", "--json"]); }
    function pick(i) { if (items.length && !editing) { sel = (i + items.length) % items.length; armed = ""; output = ""; outState = ""; } }
    function slug(text) {
        return String(text).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40);
    }
    function test(text) {
        if (!current) return;
        if (runner.running) { Status.say("[ WARN ] espere o teste (x para)", Theme.yel); return; }
        output = "";
        outState = "na fila";
        runner.command = Theme.lw.concat(["ai", "run", current.id, String(text), "--lines"]);
        runner.running = true;
    }
    function edit() {
        if (!current) return;
        editing = true;
        editor.text = current.template;
        editor.forceActiveFocus();
    }
    function saveEdit() {
        editing = false;
        root.keyTarget.forceActiveFocus();
        if (current && editor.text !== current.template) saver.call(["ai", "prompt", "save", current.id, "--template", editor.text, "--json"]);
    }
    function create(name) {
        const id = slug(name);
        if (!id) return;
        saver.created = id;
        saver.call(["ai", "prompt", "save", id, "--name", String(name).trim(), "--template", "{{entrada}}", "--json"]);
    }
    function remove() {
        if (!current) return;
        if (armed !== current.id) { armed = current.id; Status.say("[ WARN ] d de novo apaga o prompt " + current.name, Theme.yel); return; }
        armed = "";
        remover.call(["ai", "prompt", "remove", current.id, "--json"]);
    }

    function handleKey(event) {
        switch (event.key) {
        case Qt.Key_J: case Qt.Key_Down: pick(sel + 1); return true;
        case Qt.Key_K: case Qt.Key_Up: pick(sel - 1); return true;
        case Qt.Key_Return: case Qt.Key_Enter: sample.forceActiveFocus(); return true;
        case Qt.Key_E: edit(); return true;
        case Qt.Key_A: newName.forceActiveFocus(); return true;
        case Qt.Key_D: remove(); return true;
        case Qt.Key_X: if (runner.running) runner.running = false; return true;
        }
        return false;
    }

    Component.onCompleted: load()
    function externalChange() { load(); }

    RiceCommand {
        id: lister
        onSucceeded: data => { root.items = data.prompts; root.sel = Math.min(root.sel, Math.max(0, data.prompts.length - 1)); }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: saver
        property string created: ""
        onSucceeded: data => {
            Status.say("[ OK ] prompt " + data.prompt.name + (data.created ? " criado" : " gravado") + " · " + data.prompt.command, Theme.ok);
            root.load();
            if (created) { const id = created; created = ""; afterCreate.id = id; afterCreate.restart(); }
        }
        onFailed: message => { created = ""; Status.say("[ FAIL ] " + message, Theme.red); }
    }
    // Prompt novo: escolhe ele e abre o template para editar, depois da lista relida.
    Timer {
        id: afterCreate
        property string id: ""
        interval: 400
        onTriggered: { const i = root.items.findIndex(p => p.id === id); if (i >= 0) { root.sel = i; root.edit(); } }
    }
    RiceCommand {
        id: remover
        onSucceeded: data => { Status.say("[ OK ] prompt apagado", Theme.ok); root.load(); }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    Process {
        id: runner
        stdout: SplitParser {
            onRead: line => {
                let ev;
                try { ev = JSON.parse(line); } catch (e) { return; }
                if (ev.state) root.outState = ev.state;
                if (ev.token) root.output += ev.token;
                if (ev.error) { root.outState = "erro"; root.output = ev.error; }
                if (ev.done) root.outState = "pronto" + (ev.tps ? " · " + ev.tps + " tok/s" : "");
            }
        }
        onExited: { if (root.outState === "rodando" || root.outState === "na fila") root.outState = "parado"; if (root.hook) root.hook.refresh(); }
    }

    RiceHeader {
        id: title
        title: "PROMPTS"
        note: root.items.length + (root.items.length === 1 ? " salvo" : " salvos")
    }

    Row {
        id: bar
        anchors.top: title.bottom
        anchors.topMargin: 12
        spacing: 10
        RiceText { anchors.verticalCenter: parent.verticalCenter; text: "prompts salvos viram comando: … | lw ai run ID"; color: Theme.faint }
        RiceText { anchors.verticalCenter: parent.verticalCenter; text: "⏎ testar · e editar · a novo · d d apagar · x para"; color: Theme.faint; font.pixelSize: Theme.small }
    }

    // ---- lista
    Rectangle {
        id: list
        anchors.top: bar.bottom
        anchors.topMargin: 14
        anchors.bottom: parent.bottom
        width: 330
        color: Theme.panel
        border.width: 1
        border.color: Theme.line
        clip: true
        Column {
            id: listCol
            x: 12; y: 12
            width: parent.width - 24
            spacing: 2
            Repeater {
                model: root.items
                Rectangle {
                    id: prow
                    required property var modelData
                    required property int index
                    readonly property bool on: root.sel === index
                    width: listCol.width
                    height: 26
                    color: on ? Theme.accentA : "transparent"
                    Rectangle { width: 2; height: parent.height; color: Theme.accent; visible: prow.on }
                    RiceText { x: 10; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 110; elide: Text.ElideRight
                               text: prow.modelData.name; color: prow.on ? Theme.fg : Theme.dim }
                    Tag { anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter; label: prow.modelData.id; tint: Theme.dim }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { root.pick(prow.index); root.keyTarget.forceActiveFocus(); } }
                }
            }
            Item { width: 1; height: 10 }
            Rectangle {
                width: listCol.width; height: 24
                color: "transparent"
                border.width: 1
                border.color: newName.activeFocus ? Theme.accent : Theme.line
                TextInput {
                    id: newName
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    verticalAlignment: TextInput.AlignVCenter
                    clip: true
                    color: Theme.fg
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSize
                    Keys.onEscapePressed: { text = ""; root.keyTarget.forceActiveFocus(); }
                    Keys.onReturnPressed: { root.create(text); text = ""; root.keyTarget.forceActiveFocus(); }
                }
                RiceText { x: 8; anchors.verticalCenter: parent.verticalCenter; visible: !newName.text && !newName.activeFocus; text: "a · nome do prompt novo"; color: Theme.faint }
            }
        }
    }

    // ---- o escolhido
    Rectangle {
        anchors.top: list.top
        anchors.bottom: parent.bottom
        anchors.left: list.right
        anchors.leftMargin: 14
        anchors.right: parent.right
        color: Theme.panel
        border.width: 1
        border.color: Theme.line
        clip: true

        Column {
            id: detail
            x: 14; y: 12
            width: parent.width - 28
            spacing: 4
            Item {
                width: parent.width; height: 20
                RiceText { text: root.current ? root.current.name.toUpperCase() : "—"; color: Theme.fg; font.bold: true }
                Tag { anchors.right: parent.right; label: root.current ? root.current.id : "—"; tint: Theme.accent }
            }
            RiceText { topPadding: 6; text: "MODELO" + (root.editing ? " · editando: Ctrl+S grava, Esc desiste" : ""); color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
            Rectangle {
                width: parent.width
                height: Math.max(48, (root.editing ? editor.contentHeight : tpl.implicitHeight) + 16)
                color: Theme.raise
                border.width: root.editing ? 1 : 0
                border.color: Theme.accent
                RiceText {
                    id: tpl
                    visible: !root.editing
                    x: 10; y: 8
                    width: parent.width - 20
                    wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    text: root.current ? root.current.template : ""
                    color: Theme.fg
                }
                TextEdit {
                    id: editor
                    visible: root.editing
                    x: 10; y: 8
                    width: parent.width - 20
                    wrapMode: TextEdit.Wrap
                    color: Theme.fg
                    selectionColor: Theme.accent
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSize
                    Keys.onPressed: event => {
                        if (event.key === Qt.Key_Escape) { root.editing = false; root.keyTarget.forceActiveFocus(); event.accepted = true; }
                        else if (event.key === Qt.Key_S && (event.modifiers & Qt.ControlModifier)) { root.saveEdit(); event.accepted = true; }
                    }
                }
            }
            RiceText { topPadding: 8; text: "ENTRADA"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
            RiceText {
                width: parent.width
                wrapMode: Text.Wrap
                text: root.current ? (root.current.input || "o que vier pelo pipe") + " · {{entrada}} no template" : ""
                color: Theme.dim
            }
            Rectangle {
                width: parent.width; height: 26
                color: "transparent"
                border.width: 1
                border.color: sample.activeFocus ? Theme.accent : Theme.line
                TextInput {
                    id: sample
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    verticalAlignment: TextInput.AlignVCenter
                    clip: true
                    color: Theme.fg
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSize
                    Keys.onEscapePressed: root.keyTarget.forceActiveFocus()
                    Keys.onReturnPressed: { root.test(text); root.keyTarget.forceActiveFocus(); }
                }
                RiceText { x: 8; anchors.verticalCenter: parent.verticalCenter; visible: !sample.text && !sample.activeFocus; text: "⏎ · uma entrada de teste"; color: Theme.faint }
            }
            Item {
                width: parent.width; height: 22
                RiceText { y: 8; text: "SAÍDA"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                RiceText { anchors.right: parent.right; y: 8; text: root.outState; color: root.outState === "erro" ? Theme.red : Theme.faint; font.pixelSize: Theme.small }
            }
            RiceText {
                width: parent.width
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.output || "—"
                color: root.outState === "erro" ? Theme.red : Theme.dim
            }
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: 12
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
                text: root.current ? "$ " + (root.current.example || root.current.command) : "—"
            }
        }
    }
}
