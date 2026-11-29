import QtQuick
import Quickshell.Io
import qs
import qs.components

// AiModule.qml — o gancho de IA: lê "lw ai status" (o /api/ps do ollama e a fila do lw) e entrega às telas,
// o bloco MODELO da barra lateral e, sem o ollama, o como instalar ou subir no lugar das telas.
// A pergunta do CHAT ("lw ai ask") e o download de MODELOS ("lw ai pull") rodam aqui, e não na tela:
// trocar de tela não os interrompe. Fechar o LW, sim (Theme.lw, sem setsid: o pedido sai da fila).
LwModule {
    id: root

    property var status: ({ url: "", installed: false, running: false, version: null, error: null, model: null,
                             install: [], start: [], loaded: [], tasks: [], processes: [], last: null })
    property bool checked: false
    property Item screen: null

    readonly property var first: status.loaded.length ? status.loaded[0] : null
    readonly property var running: status.tasks.filter(t => t.state === "rodando" && t.kind !== "pull")
    readonly property string speed: running.length && running[0].tps ? Math.round(running[0].tps) + "" : status.last && status.last.tps ? Math.round(status.last.tps) + "" : "—"

    // ---- a conversa aberta no CHAT
    property string chatId: "new"
    property var messages: []          // { role, content, context, cut, model }
    property string live: ""           // a resposta chegando
    property string liveState: ""      // na fila | rodando
    property string code: ""           // o último bloco de código da resposta (o y copia)
    readonly property bool asking: asker.running
    signal answered()

    // ---- downloads de MODELOS
    property var pulls: ({})           // modelo → % (o do ollama)
    readonly property bool pulling: puller.running

    function openChat(id) {
        if (asking) return;
        chatId = id;
        code = "";
        live = "";
        if (id === "new") { messages = []; return; }
        chatReader.call(["ai", "chat", id, "--json"]);
    }
    function ask(text, attached, labels) {
        text = String(text).trim();
        if (!text) return;
        if (asking) { Status.say("[ WARN ] espere a resposta (x para)", Theme.yel); return; }
        messages = messages.concat([{ role: "user", content: text, context: labels }]);
        live = "";
        liveState = "na fila";
        code = "";
        let cmd = Theme.lw.concat(["ai", "ask", text, "--chat", chatId]);
        attached.forEach(a => { cmd = cmd.concat(["--attach", a]); });
        asker.command = cmd;
        asker.running = true;
    }
    function stopAsk() { if (asking) { asker.running = false; Status.say("[ WARN ] resposta interrompida", Theme.yel); } }
    function pull(model) {
        model = String(model).trim();
        if (!model) return;
        if (pulling) { Status.say("[ WARN ] um download por vez (espere " + puller.model + ")", Theme.yel); return; }
        puller.model = model;
        const p = Object.assign({}, pulls); p[model] = 0; pulls = p;
        puller.command = Theme.lw.concat(["ai", "pull", model]);
        puller.running = true;
        Status.say("[ ↓ ] baixando " + model, Theme.accent);
    }
    function stopPull() { if (pulling) puller.running = false; }

    function gb(b) { return b ? (b / 1e9).toFixed(1) + " GB" : "—"; }
    function refresh() { poll.call(["ai", "status", "--json"]); }

    summary: status.running ? (status.model || "nenhum modelo") : checked ? (status.installed ? "ollama parado" : "sem ollama") : "ollama"
    ready: checked && status.running
    context: status.running ? "ollama " + status.url.replace(/^https?:\/\//, "") : "ollama —"
    idleText: status.running ? "roda local, nada sai da máquina" : ""
    // "1 ocupada", "2 ocupadas": o número com a palavra no singular ou no plural.
    function count(n, one, many) { return n + " " + (n === 1 ? one : many); }
    hints: [["1-4", "telas"], ["j/k", "escolher"], ["⏎", "ação"], ["r", "relê"]]

    function screenLoaded(item) {
        screen = item;
        if (item.hook !== undefined) item.hook = root;
    }
    function exited() { screen = null; }
    function entered() { refresh(); }
    function key(event) {
        if (event.key !== Qt.Key_R) return false;
        refresh();
        return true;
    }
    function state() { return { aiReady: root.ready, aiTasks: root.status.tasks.length }; }
    // IPC dos prints e testes: "aiAsk" pergunta no CHAT; "aiPick" escolhe a linha N da tela aberta.
    function act(op, arg) {
        if (op === "aiAsk") { if (screen && screen.ask) screen.ask(arg); else ask(arg, [], []); return true; }
        if (op === "aiPick" && screen && screen.pick) { screen.pick(parseInt(arg)); return true; }
        return false;
    }

    // O status: rápido com a seção aberta (o tok/s e o "descarrega em" andam), devagar fora dela.
    Timer { interval: root.active ? 1500 : 10000; repeat: true; running: !root.parked; triggeredOnStart: true; onTriggered: root.refresh() }
    RiceCommand {
        id: chatReader
        onSucceeded: data => { root.messages = data.messages; root.live = ""; root.liveState = ""; }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    // A pergunta: uma linha JSON por pedaço; o x chega nela e a fila do lw a solta.
    Process {
        id: asker
        stdout: SplitParser {
            onRead: line => {
                let ev;
                try { ev = JSON.parse(line); } catch (e) { return; }
                if (ev.chat) root.chatId = ev.chat;
                if (ev.state) root.liveState = ev.state;
                if (ev.token) root.live += ev.token;
                if (ev.error) Status.say("[ FAIL ] " + ev.error, Theme.red);
                if (ev.done) {
                    root.code = ev.code || "";
                    Status.say("[ OK ] pronto" + (ev.seconds ? " · " + ev.seconds + " s" : "") + (ev.tps ? " · " + ev.tps + " tok/s" : ""), Theme.ok);
                }
            }
        }
        onExited: {
            if (root.live) root.messages = root.messages.concat([{ role: "assistant", content: root.live, model: root.status.model }]);
            root.live = "";
            root.liveState = "";
            root.answered();
            root.refresh();
        }
    }
    // O download: uma linha JSON por andamento.
    Process {
        id: puller
        property string model: ""
        stdout: SplitParser {
            onRead: line => {
                let ev;
                try { ev = JSON.parse(line); } catch (e) { return; }
                if (ev.percent !== undefined && ev.percent !== null) { const p = Object.assign({}, root.pulls); p[ev.model] = ev.percent; root.pulls = p; }
                if (ev.error) Status.say("[ FAIL ] " + ev.error, Theme.red);
                if (ev.done) Status.say("[ OK ] " + ev.model + " baixado", Theme.ok);
            }
        }
        onExited: { const p = Object.assign({}, root.pulls); delete p[model]; root.pulls = p; root.answered(); }
    }
    RiceCommand {
        id: poll
        onSucceeded: data => { root.status = data; root.checked = true; }
        onFailed: message => { root.checked = true; Status.say("[ FAIL ] " + message, Theme.red); }
    }

    // ---- barra lateral: o modelo ativo, como no protótipo (só o que o ollama dá)
    sidebar: Component {
        Column {
            spacing: 4
            RiceText { text: "MODELO"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5; bottomPadding: 2 }
            Repeater {
                model: [["ativo", root.first ? root.first.name : root.status.model ? root.status.model + " (em disco)" : "—"],
                        ["ctx", root.first && root.first.ctx ? Math.round(root.first.ctx / 1024) + "k" : "—"],
                        ["tok/s", root.speed],
                        ["IAs", root.status.running ? root.count(root.status.processes.filter(p => p.state === "ocupada").length, "ocupada", "ocupadas") + " · "
                                + root.count(root.status.processes.filter(p => p.state === "ociosa").length, "ociosa", "ociosas") : "—"]]
                Item {
                    required property var modelData
                    width: parent.width
                    height: label.implicitHeight
                    RiceText { id: label; text: modelData[0]; color: Theme.dim }
                    RiceText {
                        anchors.right: parent.right
                        width: parent.width - label.implicitWidth - 8
                        horizontalAlignment: Text.AlignRight
                        elide: Text.ElideLeft
                        text: modelData[1]
                        color: Theme.fg
                    }
                }
            }
            RiceText { text: "MEMÓRIA"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5; topPadding: 6 }
            // Quanto do modelo está na placa de vídeo (size_vram / size, como o PROCESSOR do ollama ps).
            Rectangle {
                width: parent.width; height: 4
                color: Theme.raise
                Rectangle { height: parent.height; width: parent.width * (root.first && root.first.gpu ? root.first.gpu : 0) / 100; color: Theme.accent }
            }
            Item {
                width: parent.width
                height: mem.implicitHeight
                RiceText {
                    id: mem
                    text: root.first ? root.gb(root.first.size) + " · " + (root.first.gpu === null ? "—" : root.first.gpu + "% GPU") : "nada carregado"
                    color: Theme.dim
                    font.pixelSize: Theme.small
                }
                RiceText {
                    anchors.right: parent.right
                    text: "ollama"
                    color: root.status.running ? Theme.ok : Theme.red
                    font.pixelSize: Theme.small
                }
            }
        }
    }

    // ---- sem o ollama: como instalar, ou como subir
    gate: Component {
        Column {
            spacing: 12
            width: 620
            RiceText {
                anchors.horizontalCenter: parent.horizontalCenter
                text: !root.checked ? "[ .. ] procurando o ollama" : root.status.installed ? "[ -- ] ollama parado" : "[ -- ] ollama não instalado"
                color: root.checked ? Theme.dim : Theme.accent
                font.pixelSize: 16
            }
            RiceText {
                visible: root.checked
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: root.status.installed ? "o ollama está instalado, mas não responde em " + root.status.url + ". Para subir:"
                                            : "a IA roda local pelo ollama. Instale um (o LW não instala nada sozinho):"
                color: Theme.faint
            }
            Rectangle {
                visible: root.checked
                anchors.horizontalCenter: parent.horizontalCenter
                width: cmds.implicitWidth + 28
                height: cmds.implicitHeight + 16
                color: "transparent"
                border.width: 1
                border.color: Theme.line2
                Column {
                    id: cmds
                    x: 14; y: 8
                    Repeater {
                        model: root.status.installed ? root.status.start : root.status.install
                        RiceText { required property string modelData; text: "$ " + modelData; color: Theme.fg }
                    }
                }
            }
            RiceText {
                visible: root.checked
                anchors.horizontalCenter: parent.horizontalCenter
                text: "depois: lw ai pull llama3.2:3b · o LW tenta de novo sozinho"
                color: Theme.faint
                font.pixelSize: Theme.small
            }
        }
    }
}
