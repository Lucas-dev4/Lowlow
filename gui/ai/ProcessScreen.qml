// ProcessScreen.qml — tela PROCESSOS de IA, como no protótipo (docs/prototipos/lw-ia.html): um cartão por modelo
// na memória do ollama (/api/ps) e o que a fila do lw mandou para ele. O ollama não diz o que cada modelo está
// fazendo; as tarefas aparecem porque é o lw quem manda os pedidos. Depois dos modelos, um cartão por agente de IA
// rodando na máquina (Claude Code, Antigravity, Codex…, o "agents" do status, lido do /proc): pid, pasta, tempo,
// CPU, RAM e ocupado/parado pela CPU recente; o que ele faz por dentro não aparece, então não se mostra.
// Só desenha o "lw ai status" que o gancho lê; x é "lw ai cancel", u "lw ai unload", t "lw ai agent open"
// e e e (duas vezes no mesmo agente) "lw ai agent stop".
import QtQuick
import qs
import qs.components

Item {
    id: root

    property Item keyTarget: null
    property var hook: null
    property string filter: "all"
    property int sel: 0
    property string armed: ""          // e uma vez arma o encerrar; e de novo no mesmo agente (pid:início) encerra
    readonly property var all: hook ? hook.status.processes : []
    readonly property var shown: all.filter(p => filter === "all" || (filter === "busy" ? p.state === "ocupada" : p.state !== "ocupada"))
    readonly property var agentsAll: hook && hook.status.agents ? hook.status.agents : []
    readonly property var agentsShown: agentsAll.filter(a => filter === "all" || (filter === "busy" ? a.state === "ocupado" : a.state !== "ocupado"))
    readonly property var entries: shown.concat(agentsShown)
    readonly property var item: entries.length ? entries[Math.min(sel, entries.length - 1)] : null
    readonly property var current: item && !isAgent(item) ? item : null     // modelo do ollama
    readonly property var agent: item && isAgent(item) ? item : null
    readonly property var noModel: ({ model: "", loaded: null, tasks: [], state: "" })

    function isAgent(x) { return x.cwd !== undefined; }
    function pick(i) { if (entries.length) { sel = (i + entries.length) % entries.length; armed = ""; } }
    function since(s) {
        if (s === null || s === undefined) return "—";
        if (s < 60) return s + " s";
        if (s < 3600) return Math.floor(s / 60) + " min";
        if (s < 86400) return Math.floor(s / 3600) + " h " + String(Math.floor(s % 3600 / 60)).padStart(2, "0");
        return Math.floor(s / 86400) + " d " + Math.floor(s % 86400 / 3600) + " h";
    }
    function mb(b) { return !b ? "—" : b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : Math.round(b / 1e6) + " MB"; }
    function home(path) { return path ? path.replace(/^\/home\/[^\/]+/, "~") : "pasta ilegível"; }
    function agentKey(a) { return a.pid + ":" + a.start; }
    function terminal() {
        if (!agent) { Status.say("[ WARN ] escolha um agente", Theme.yel); return; }
        opener.call(["ai", "agent", "open", String(agent.pid), "--json"]);
    }
    function stopAgent() {
        if (!agent) { Status.say("[ WARN ] escolha um agente", Theme.yel); return; }
        if (armed !== agentKey(agent)) { armed = agentKey(agent); Status.say("[ WARN ] e de novo encerra " + agent.name + " (pid " + agent.pid + ")", Theme.yel); return; }
        armed = "";
        stopper.call(["ai", "agent", "stop", String(agent.pid), "--start", String(agent.start), "--json"]);
    }
    function gb(b) { return b ? (b / 1e9).toFixed(1) + " GB" : "—"; }
    // "1 ocupado", "2 ocupados": o número com a palavra no singular ou no plural.
    function count(n, one, many) { return n + " " + (n === 1 ? one : many); }
    function clock(s) {
        if (s === null || s === undefined) return "—";
        if (s > 86400 * 365) return "não descarrega";
        return s >= 3600 ? Math.floor(s / 3600) + " h " + Math.floor(s % 3600 / 60) + " min" : Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
    }
    function taskNote(t) {
        if (t.state === "na fila") return "na fila";
        if (t.kind === "load") return "carregando";
        return t.tps ? Math.round(t.tps) + " tok/s" : "rodando";
    }
    function cancel() {
        if (agent) { Status.say("[ WARN ] agente não tem tarefa do lw · e e encerra o processo", Theme.yel); return; }
        const t = current ? current.tasks[current.tasks.length - 1] : null;
        if (!t) { Status.say("[ WARN ] nada rodando nessa", Theme.yel); return; }
        canceller.call(["ai", "cancel", t.id, "--json"]);
    }
    function unload() {
        if (!current || !current.loaded) { Status.say("[ WARN ] esse modelo não está na memória", Theme.yel); return; }
        unloader.call(["ai", "unload", current.model, "--json"]);
    }

    function handleKey(event) {
        switch (event.key) {
        case Qt.Key_J: case Qt.Key_L: case Qt.Key_Down: case Qt.Key_Right: pick(sel + 1); return true;
        case Qt.Key_K: case Qt.Key_H: case Qt.Key_Up: case Qt.Key_Left: pick(sel - 1); return true;
        case Qt.Key_X: cancel(); return true;
        case Qt.Key_U: unload(); return true;
        case Qt.Key_T: terminal(); return true;
        case Qt.Key_E: stopAgent(); return true;
        case Qt.Key_F: filter = filter === "all" ? "busy" : filter === "busy" ? "idle" : "all"; sel = 0; armed = ""; return true;
        }
        return false;
    }

    RiceCommand {
        id: canceller
        onSucceeded: data => { Status.say("[ OK ] cancelada: " + data.title, Theme.ok); if (root.hook) root.hook.refresh(); }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: unloader
        onSucceeded: data => { Status.say("[ OK ] ollama stop " + data.model + " · memória livre", Theme.ok); if (root.hook) root.hook.refresh(); }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }

    RiceCommand {
        id: opener
        onSucceeded: data => Status.say("[ OK ] terminal em " + root.home(data.cwd), Theme.ok)
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: stopper
        onSucceeded: data => { Status.say("[ OK ] " + data.name + " (pid " + data.pid + ") recebeu SIGTERM", Theme.ok); if (root.hook) root.hook.refresh(); }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }

    RiceHeader {
        id: title
        title: "PROCESSOS"
        note: root.count(root.all.filter(p => p.state === "ocupada").length, "ocupada", "ocupadas")
              + " · " + root.count(root.all.filter(p => p.state !== "ocupada").length, "ociosa", "ociosas")
              + " · " + root.count(root.agentsAll.length, "agente", "agentes")
              + " (" + root.count(root.agentsAll.filter(a => a.state === "ocupado").length, "ocupado", "ocupados") + ")"
    }

    Row {
        id: bar
        anchors.top: title.bottom
        anchors.topMargin: 12
        spacing: 6
        Repeater {
            model: [["all", "TODAS"], ["busy", "OCUPADAS"], ["idle", "OCIOSAS / NA FILA"]]
            Chip {
                required property var modelData
                label: modelData[1]
                on: root.filter === modelData[0]
                onClicked: { root.filter = modelData[0]; root.sel = 0; root.keyTarget.forceActiveFocus(); }
            }
        }
        RiceText {
            anchors.verticalCenter: parent.verticalCenter
            leftPadding: 8
            text: "j/k escolher · f filtro · x cancelar a última tarefa · u descarregar · t terminal na pasta · e e encerrar agente"
            color: Theme.faint
            font.pixelSize: Theme.small
        }
    }

    // ---- cartões
    Flickable {
        id: cards
        anchors.top: bar.bottom
        anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: detail.left
        anchors.rightMargin: 14
        contentHeight: grid.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        Grid {
            id: grid
            width: parent.width
            columns: 2
            spacing: 14
            Repeater {
                model: root.entries
                Rectangle {
                    id: card
                    required property var modelData
                    required property int index
                    readonly property bool on: Math.min(root.sel, root.entries.length - 1) === index
                    readonly property bool agent: root.isAgent(modelData)
                    readonly property var m: agent ? root.noModel : modelData      // o modelo; num agente, vazio
                    width: (grid.width - 14) / 2
                    height: (agent ? agentCol.implicitHeight : cardCol.implicitHeight) + 24
                    color: on ? Theme.accentA : Theme.panel
                    border.width: 1
                    border.color: on ? Theme.accent : Theme.line
                    Column {
                        id: cardCol
                        visible: !card.agent
                        x: 12; y: 12
                        width: parent.width - 24
                        spacing: 4
                        Item {
                            width: parent.width; height: 18
                            RiceText { width: parent.width - 110; elide: Text.ElideRight; text: card.m.model; color: Theme.fg }
                            Row {
                                anchors.right: parent.right
                                spacing: 6
                                Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; radius: 4
                                            color: card.m.state === "ocupada" ? Theme.yel : card.m.loaded ? Theme.ok : Theme.faint }
                                RiceText {
                                    text: card.m.state === "ocupada" ? card.m.tasks.length + " tarefa" + (card.m.tasks.length > 1 ? "s" : "") : card.m.state
                                    color: Theme.dim
                                    font.pixelSize: Theme.small
                                }
                            }
                        }
                        RiceText {
                            text: "ollama · " + (card.m.loaded ? root.gb(card.m.loaded.size) + " na memória" : "fora da memória")
                            color: Theme.faint
                            font.pixelSize: Theme.small
                        }
                        Item { width: 1; height: 4 }
                        Repeater {
                            model: card.m.tasks
                            Item {
                                required property var modelData
                                width: cardCol.width; height: 18
                                RiceText { width: parent.width - 90; elide: Text.ElideRight; text: "› " + parent.modelData.title; color: Theme.dim }
                                RiceText { anchors.right: parent.right; text: root.taskNote(parent.modelData); color: parent.modelData.state === "na fila" ? Theme.faint : Theme.accent }
                            }
                        }
                        RiceText {
                            visible: !card.m.tasks.length
                            width: cardCol.width
                            elide: Text.ElideRight
                            text: !card.m.loaded ? "—" : card.m.loaded.expires_in > 86400 * 365 ? "carregada, sem tarefa · fica na memória"
                                  : "carregada, sem tarefa · descarrega em " + root.clock(card.m.loaded.expires_in)
                            color: Theme.faint
                        }
                    }
                    Column {
                        id: agentCol
                        visible: card.agent
                        x: 12; y: 12
                        width: parent.width - 24
                        spacing: 4
                        Item {
                            width: parent.width; height: 18
                            RiceText { width: parent.width - 110; elide: Text.ElideRight; text: card.agent ? card.modelData.name : ""; color: Theme.fg }
                            Row {
                                anchors.right: parent.right
                                spacing: 6
                                Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; radius: 4
                                            color: card.agent && card.modelData.state === "ocupado" ? Theme.yel : Theme.ok }
                                RiceText { text: card.agent ? card.modelData.state : ""; color: Theme.dim; font.pixelSize: Theme.small }
                            }
                        }
                        RiceText {
                            width: agentCol.width
                            elide: Text.ElideMiddle
                            text: card.agent ? "terminal · pid " + card.modelData.pid + " · " + root.home(card.modelData.cwd) : ""
                            color: Theme.faint
                            font.pixelSize: Theme.small
                        }
                        Item { width: 1; height: 4 }
                        RiceText {
                            width: agentCol.width
                            elide: Text.ElideRight
                            text: !card.agent ? "" : root.armed === root.agentKey(card.modelData) ? "e de novo encerra"
                                  : (card.modelData.cpu === null ? "—" : card.modelData.cpu + "% CPU") + " · " + root.mb(card.modelData.ram)
                                    + " · há " + root.since(card.modelData.age)
                            color: card.agent && root.armed === root.agentKey(card.modelData) ? Theme.red : Theme.dim
                        }
                    }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { root.sel = card.index; root.armed = ""; root.keyTarget.forceActiveFocus(); } }
                }
            }
        }
        RiceText {
            visible: !root.entries.length
            width: cards.width
            wrapMode: Text.Wrap
            text: root.all.length || root.agentsAll.length ? "nada nesse filtro" : "nenhum modelo na memória, nada na fila e nenhum agente de IA rodando. Uma pergunta no CHAT ou ⏎ em MODELOS carrega um."
            color: Theme.faint
        }
    }

    // ---- detalhe
    Rectangle {
        id: detail
        anchors.top: cards.top
        anchors.bottom: parent.bottom
        anchors.right: parent.right
        width: 360
        color: Theme.panel
        border.width: 1
        border.color: Theme.line

        Column {
            id: info
            x: 14; y: 12
            width: parent.width - 28
            spacing: 3
            Item {
                width: parent.width; height: 20
                RiceText { width: parent.width - 80; elide: Text.ElideRight; text: root.current ? root.current.model.toUpperCase() : root.agent ? root.agent.name.toUpperCase() : "—"; color: Theme.fg; font.bold: true }
                RiceText {
                    anchors.right: parent.right
                    text: root.current ? root.current.state : root.agent ? root.agent.state : ""
                    color: (root.current && root.current.state === "ocupada") || (root.agent && root.agent.state === "ocupado") ? Theme.yel : Theme.ok
                }
            }
            Repeater {
                model: !root.agent ? [] : [
                    ["origem", "terminal"],
                    ["processo", "pid " + root.agent.pid],
                    ["onde", root.home(root.agent.cwd)],
                    ["memória", root.mb(root.agent.ram) + " RAM"],
                    ["cpu", root.agent.cpu === null ? "—" : root.agent.cpu + "%"],
                    ["ativo há", root.since(root.agent.age)],
                    ["processos filhos", String(root.agent.children)]]
                Item {
                    required property var modelData
                    width: info.width; height: 18
                    RiceText { id: kvLabel; text: parent.modelData[0]; color: Theme.dim }
                    RiceText { anchors.right: parent.right; width: parent.width - kvLabel.implicitWidth - 10; horizontalAlignment: Text.AlignRight
                               elide: Text.ElideLeft; text: parent.modelData[1]; color: Theme.fg }
                }
            }
            Item { visible: !!root.agent; width: 1; height: 10 }
            RiceText {
                visible: !!root.agent
                width: info.width
                wrapMode: Text.Wrap
                text: root.agent ? "ocupado/parado é só a CPU recente dele e dos comandos que abriu; o que ele faz por dentro não aparece no /proc." : ""
                color: Theme.faint
                font.pixelSize: Theme.small
            }
            RiceText {
                visible: !!root.agent
                width: info.width
                wrapMode: Text.Wrap
                text: root.agent ? "t abre um terminal nessa pasta · e e encerra (SIGTERM)" : ""
                color: root.agent && root.armed === root.agentKey(root.agent) ? Theme.red : Theme.dim
                font.pixelSize: Theme.small
            }
            Repeater {
                model: !root.current ? [] : [
                    ["origem", "ollama"],
                    ["onde", root.hook ? root.hook.status.url.replace(/^https?:\/\//, "") : "—"],
                    ["memória", root.current.loaded ? root.gb(root.current.loaded.size) : "—"],
                    ["na placa de vídeo", root.current.loaded && root.current.loaded.gpu !== null ? root.gb(root.current.loaded.vram) + " · " + root.current.loaded.gpu + "%" : "—"],
                    ["ctx", root.current.loaded && root.current.loaded.ctx ? String(root.current.loaded.ctx) : "—"],
                    ["tamanho", root.current.loaded && root.current.loaded.params ? root.current.loaded.params + " · " + (root.current.loaded.quant || "") : "—"],
                    ["descarrega em", root.current.loaded ? root.clock(root.current.loaded.expires_in) : "—"]]
                Item {
                    required property var modelData
                    width: info.width; height: 18
                    RiceText { text: parent.modelData[0]; color: Theme.dim }
                    RiceText { anchors.right: parent.right; text: parent.modelData[1]; color: Theme.fg }
                }
            }
            Item { visible: !root.agent; width: 1; height: 10 }
            Item {
                visible: !root.agent
                width: parent.width; height: 18
                RiceText { text: "TAREFAS"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                RiceText { anchors.right: parent.right; text: root.current ? String(root.current.tasks.length) : ""; color: Theme.faint; font.pixelSize: Theme.small }
            }
            Repeater {
                model: root.current ? root.current.tasks : []
                Item {
                    required property var modelData
                    width: info.width; height: 34
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
                    RiceText { y: 2; width: parent.width - 90; elide: Text.ElideRight; text: parent.modelData.title; color: Theme.fg }
                    RiceText { anchors.right: parent.right; y: 2; text: parent.modelData.state; color: Theme.faint }
                    RiceText {
                        y: 17
                        text: "pid " + parent.modelData.pid + " · há " + parent.modelData.age + " s" + (parent.modelData.tokens ? " · " + parent.modelData.tokens + (parent.modelData.tokens > 1 ? " pedaços" : " pedaço") : "")
                        color: Theme.faint
                        font.pixelSize: Theme.small
                    }
                }
            }
            RiceText {
                visible: !!root.current && !root.current.tasks.length
                text: "nenhuma tarefa do lw"
                color: Theme.faint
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
                wrapMode: Text.Wrap
                font.pixelSize: Theme.small
                color: Theme.dim
                text: root.agent ? "$ ps -o pid,etime,%cpu,rss,cmd -p " + root.agent.pid + "   # " + root.agent.command
                      : "$ ollama ps   # só os modelos carregados; as tarefas o LW conhece porque é ele quem manda (fila própria: lw ai status)"
            }
        }
    }
}
