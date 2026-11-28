// ChatScreen.qml — tela CHAT de IA, como no protótipo (docs/prototipos/lw-ia.html): a conversa com o modelo,
// os contextos para anexar (saída do último comando do kitty, hyprctl configerrors, um arquivo) e as conversas
// salvas. Só desenha: a pergunta vai por "lw ai ask" (fluxo, passa pela fila do lw), as conversas vêm de
// "lw ai chats" e "lw ai chat ID", e o y copia o bloco de código que o Python separou.
import QtQuick
import Quickshell.Io
import qs
import qs.components

Item {
    id: root

    property Item keyTarget: null
    property var hook: null
    property var chats: []
    property var contexts: []
    property var attached: []          // ids: "kitty", "hypr", "file:/caminho"
    property var previews: ({})        // id → { label, text } de "lw ai context"
    property int sel: 0
    property string pending: ""
    readonly property bool typing: input.activeFocus
    // A conversa mora no gancho (a pergunta continua se a tela trocar).
    readonly property string chatId: hook ? hook.chatId : "new"
    readonly property var messages: hook ? hook.messages : []
    readonly property string live: hook ? hook.live : ""
    readonly property string liveState: hook ? hook.liveState : ""
    readonly property bool busy: hook ? hook.asking : false
    readonly property string model: hook ? hook.status.model || "" : ""

    function load() { lister.call(["ai", "chats", "--json"]); }
    function open(id) { if (hook) hook.openChat(id); }
    function pick(i) { if (chats.length) { sel = (i + chats.length) % chats.length; open(chats[sel].id); } }
    function fresh() { if (hook && !busy) { open("new"); Status.say("[ OK ] nova conversa", Theme.ok); } }
    function ask(text) {
        if (hook) hook.ask(text, attached, attached.map(a => previews[a] ? previews[a].label : a.replace(/^file:/, "")));
    }
    function stop() { if (hook) hook.stopAsk(); }
    // Liga ou desliga um contexto; ao ligar, lê o texto para mostrar no CONTEXTO ANEXADO.
    function toggle(id) {
        if (id === "file") { if (!picker.running) picker.running = true; return; }
        if (attached.indexOf(id) >= 0) { attached = attached.filter(a => a !== id); return; }
        attached = attached.concat([id]);
        fetch(id);
    }
    function fetch(id) {
        if (previewer.running) { pending = id; return; }
        previewer.which = id;
        previewer.call(["ai", "context", id, "--json"]);
    }
    function nextContext() {
        const free = contexts.filter(c => c.ready && c.id !== "file" && attached.indexOf(c.id) < 0);
        if (free.length) toggle(free[0].id);
        else if (attached.length) attached = [];
    }
    function copy() {
        const code = hook ? hook.code : "";
        if (!code) { Status.say("[ WARN ] a resposta não tem bloco de código", Theme.yel); return; }
        copier.command = ["wl-copy", code];
        copier.running = true;
        Status.say("[ OK ] comando copiado", Theme.ok);
    }
    // Texto em pedaços: o que está entre ``` vira bloco de código.
    function pieces(text) {
        return String(text).split("```").map((p, i) => ({ code: i % 2 === 1, text: i % 2 === 1 ? p.replace(/^[^\n]*\n/, "").replace(/\n$/, "") : p.trim() }))
                           .filter(p => p.text !== "");
    }

    function handleKey(event) {
        switch (event.key) {
        case Qt.Key_Slash: case Qt.Key_I: input.forceActiveFocus(); return true;
        case Qt.Key_C: nextContext(); return true;
        case Qt.Key_A: toggle("file"); return true;
        case Qt.Key_N: fresh(); return true;
        case Qt.Key_Y: copy(); return true;
        case Qt.Key_X: stop(); return true;
        case Qt.Key_J: case Qt.Key_Down: pick(sel + 1); return true;
        case Qt.Key_K: case Qt.Key_Up: pick(sel - 1); return true;
        }
        return false;
    }

    Component.onCompleted: load()
    function externalChange() { load(); }

    RiceCommand {
        id: lister
        onSucceeded: data => { root.chats = data.chats; root.contexts = data.contexts; }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: previewer
        property string which: ""
        onSucceeded: data => {
            const p = Object.assign({}, root.previews);
            p[which] = data;
            root.previews = p;
            if (root.pending) { const n = root.pending; root.pending = ""; root.fetch(n); }
        }
        onFailed: message => {
            root.attached = root.attached.filter(a => a !== which);
            Status.say("[ WARN ] " + message, Theme.yel);
            if (root.pending) { const n = root.pending; root.pending = ""; root.fetch(n); }
        }
    }
    Connections {
        target: root.hook
        function onAnswered() { root.load(); }
    }
    Process {
        id: picker
        command: ["zenity", "--file-selection", "--title=LW — anexar à pergunta"]
        stdout: StdioCollector {
            onStreamFinished: {
                const f = text.trim();
                if (!f) return;
                root.attached = root.attached.concat(["file:" + f]);
                root.fetch("file:" + f);
            }
        }
    }
    Process { id: copier }

    RiceHeader {
        id: title
        title: "CHAT"
        note: root.busy ? root.liveState : root.model || "sem modelo"
        noteColor: root.busy ? Theme.yel : Theme.dim
    }

    // ---- contextos
    Row {
        id: bar
        anchors.top: title.bottom
        anchors.topMargin: 12
        width: parent.width
        spacing: 6
        RiceText { text: "contexto:"; color: Theme.faint; anchors.verticalCenter: parent.verticalCenter }
        Repeater {
            model: root.contexts
            Chip {
                required property var modelData
                label: "+ " + modelData.label
                on: modelData.id === "file" ? root.attached.some(a => a.indexOf("file:") === 0) : root.attached.indexOf(modelData.id) >= 0
                opacity: modelData.ready ? 1 : 0.45
                onClicked: { if (modelData.ready) root.toggle(modelData.id); else Status.say("[ WARN ] " + modelData.note, Theme.yel); root.keyTarget.forceActiveFocus(); }
            }
        }
        RiceText {
            anchors.verticalCenter: parent.verticalCenter
            leftPadding: 8
            text: "c contexto · a arquivo · n nova · / perguntar · y copia · x para"
            color: Theme.faint
            font.pixelSize: Theme.small
        }
    }

    // ---- a conversa
    Rectangle {
        id: talk
        anchors.top: bar.bottom
        anchors.topMargin: 12
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: side.left
        anchors.rightMargin: 14
        color: Theme.panel
        border.width: 1
        border.color: Theme.line
        clip: true

        Flickable {
            id: flick
            x: 14
            anchors.top: parent.top
            anchors.topMargin: 12
            width: parent.width - 28
            anchors.bottom: ask.top
            anchors.bottomMargin: 8
            contentHeight: column.height
            boundsBehavior: Flickable.StopAtBounds
            onContentHeightChanged: if (contentHeight > height) contentY = contentHeight - height
            Column {
                id: column
                width: parent.width
                spacing: 14
                Repeater {
                    model: root.messages.concat(root.busy ? [{ role: "assistant", content: root.live, model: root.model, live: true }] : [])
                    Column {
                        id: msg
                        required property var modelData
                        readonly property bool mine: modelData.role === "user"
                        width: column.width
                        spacing: 4
                        RiceText {
                            text: msg.mine ? "VOCÊ" : String(msg.modelData.model || root.model).toUpperCase()
                            color: msg.mine ? Theme.accent : Theme.blue
                            font.pixelSize: Theme.small
                            font.letterSpacing: 1.5
                        }
                        RiceText {
                            visible: msg.mine && !!msg.modelData.context && msg.modelData.context.length > 0
                            text: "+ " + (msg.modelData.context || []).join(" · ")
                            color: Theme.faint
                            font.pixelSize: Theme.small
                        }
                        Repeater {
                            model: root.pieces(msg.modelData.content)
                            Rectangle {
                                required property var modelData
                                width: column.width
                                height: body.implicitHeight + (modelData.code ? 12 : 0)
                                color: modelData.code ? Theme.raise : "transparent"
                                Rectangle { visible: parent.modelData.code; width: 2; height: parent.height; color: Theme.accent }
                                RiceText {
                                    id: body
                                    x: parent.modelData.code ? 10 : 0
                                    y: parent.modelData.code ? 6 : 0
                                    width: parent.width - x * 2
                                    wrapMode: Text.Wrap
                                    textFormat: Text.PlainText
                                    text: parent.modelData.text
                                    color: Theme.fg
                                }
                            }
                        }
                        RiceText {
                            visible: !!msg.modelData.live
                            text: root.liveState === "na fila" ? "na fila do lw…" : "█"
                            color: root.liveState === "na fila" ? Theme.faint : Theme.accent
                        }
                        RiceText {
                            visible: !!msg.modelData.cut
                            text: "(interrompida)"
                            color: Theme.faint
                            font.pixelSize: Theme.small
                        }
                    }
                }
                RiceText {
                    visible: !root.messages.length && !root.busy
                    width: column.width
                    wrapMode: Text.Wrap
                    text: root.model ? "pergunte algo (/ ou i, ⏎ envia). Anexe o erro com c antes, se for sobre ele."
                                     : "nenhum modelo instalado · baixe um em MODELOS (p) ou: lw ai pull llama3.2:3b"
                    color: Theme.faint
                }
            }
        }

        Item {
            id: ask
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 10
            x: 14
            width: parent.width - 28
            height: 30
            Rectangle { width: parent.width; height: 1; color: Theme.line }
            RiceText { id: prompt; y: 9; text: "❯"; color: Theme.accent }
            TextInput {
                id: input
                anchors.left: prompt.right
                anchors.leftMargin: 8
                anchors.right: parent.right
                y: 9
                clip: true
                color: Theme.fg
                selectionColor: Theme.accent
                selectedTextColor: Theme.bg
                font.family: Theme.font
                font.pixelSize: Theme.fontSize
                Keys.onEscapePressed: root.keyTarget.forceActiveFocus()
                Keys.onReturnPressed: { root.ask(text); text = ""; }
                Keys.onEnterPressed: { root.ask(text); text = ""; }
            }
            RiceText {
                anchors.left: input.left
                y: 9
                visible: input.text === "" && !input.activeFocus
                text: "pergunte algo (⏎)"
                color: Theme.faint
            }
            MouseArea { anchors.fill: parent; z: -1; onClicked: input.forceActiveFocus() }
        }
    }

    // ---- direita: contexto anexado, conversas
    Column {
        id: side
        anchors.top: talk.top
        anchors.right: parent.right
        width: 250
        spacing: 14

        Rectangle {
            width: parent.width
            height: ctxCol.implicitHeight + 24
            color: Theme.panel
            border.width: 1
            border.color: Theme.line
            Column {
                id: ctxCol
                x: 12; y: 12
                width: parent.width - 24
                spacing: 6
                Item {
                    width: parent.width; height: 16
                    RiceText { text: "CONTEXTO ANEXADO"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                    RiceText { anchors.right: parent.right; text: String(root.attached.length); color: Theme.faint; font.pixelSize: Theme.small }
                }
                Repeater {
                    model: root.attached
                    Column {
                        required property string modelData
                        readonly property var info: root.previews[modelData] || null
                        width: ctxCol.width
                        RiceText { width: parent.width; elide: Text.ElideMiddle; text: parent.info ? parent.info.label : parent.modelData; color: Theme.accent; font.pixelSize: Theme.small }
                        RiceText {
                            width: parent.width
                            maximumLineCount: 3
                            elide: Text.ElideRight
                            wrapMode: Text.WrapAnywhere
                            textFormat: Text.PlainText
                            text: parent.info ? parent.info.text.split("\n").slice(-3).join("\n") : "lendo…"
                            color: Theme.dim
                            font.pixelSize: Theme.small
                        }
                    }
                }
                RiceText { visible: !root.attached.length; text: "nada"; color: Theme.faint; font.pixelSize: Theme.small }
            }
        }

        Rectangle {
            width: parent.width
            height: Math.min(260, convCol.implicitHeight + 24)
            color: Theme.panel
            border.width: 1
            border.color: Theme.line
            clip: true
            Column {
                id: convCol
                x: 12; y: 12
                width: parent.width - 24
                spacing: 2
                Item {
                    width: parent.width; height: 18
                    RiceText { text: "CONVERSAS"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                    RiceText { anchors.right: parent.right; text: "j/k"; color: Theme.faint; font.pixelSize: Theme.small }
                }
                Repeater {
                    model: root.chats
                    Rectangle {
                        id: crow
                        required property var modelData
                        required property int index
                        readonly property bool on: root.chatId === modelData.id
                        width: convCol.width
                        height: 22
                        color: on ? Theme.accentA : "transparent"
                        Rectangle { width: 2; height: parent.height; color: Theme.accent; visible: crow.on }
                        RiceText { x: 8; y: 3; width: parent.width - 60; elide: Text.ElideRight; text: crow.modelData.title || "(sem título)"; color: crow.on ? Theme.fg : Theme.dim }
                        RiceText { anchors.right: parent.right; y: 3; text: crow.modelData.ago; color: Theme.faint; font.pixelSize: Theme.small }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { root.sel = crow.index; root.open(crow.modelData.id); } }
                    }
                }
                RiceText { visible: !root.chats.length; text: "nenhuma ainda"; color: Theme.faint; font.pixelSize: Theme.small }
            }
        }

        Rectangle {
            width: parent.width
            height: note.implicitHeight + 20
            color: Theme.panel
            border.width: 1
            border.color: Theme.line
            RiceText {
                id: note
                x: 12; y: 10
                width: parent.width - 24
                wrapMode: Text.Wrap
                text: "roda local, nada sai da máquina. Cada pergunta entra na fila do lw (PROCESSOS). y copia o bloco de código da resposta."
                color: Theme.faint
                font.pixelSize: Theme.small
            }
        }
    }
}
