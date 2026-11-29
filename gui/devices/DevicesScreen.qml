// DevicesScreen.qml — tela DISPOSITIVOS: abas DISPOSITIVOS, BLUETOOTH e HARDWARE, como no protótipo.
// Só desenha o que "lw dev list", "lw bt list" e "lw hw info" mandam e chama "lw dev act", "lw dev mic",
// "lw bt do|scan" e "lw hw test". Volume e saída padrão ficam no Noctalia; a tela só diz qual é.
// Na aba HARDWARE, o uso e a temperatura vêm do "lw hw live" (a cada 2 s, só com a aba aberta), a saúde
// dos discos do "lw hw disks" (o registro do smartd, a cada minuto); "b" abre o btop ("lw hw btop").
import QtQuick
import Quickshell.Io
import qs
import qs.components

Item {
    id: root

    property Item keyTarget: null
    property int tab: 0
    property int sel: 0
    property int pick: 0            // botão de ação escolhido (h/l)
    property var devs: ({ devices: [], missing: [] })
    property var bt: ({ adapter: {}, devices: [] })
    property string btError: ""
    property var hw: ({ items: [] })
    property var result: null       // o último teste de HARDWARE (lw hw test)
    property var live: null         // uso e temperatura agora (lw hw live)
    property var disks: ({ disks: [], alerts: [], smartd: {} })   // saúde dos discos (lw hw disks)
    readonly property var alerts: (live ? live.alerts : []).concat(disks.alerts)
    property string busy: ""        // o que está rodando agora
    property real mic: 0            // nível do microfone (lw dev mic)
    property bool micOn: false
    property string sourceName: ""
    property string forget: ""      // MAC a esquecer: d duas vezes

    readonly property var tabs: [["dev", "DISPOSITIVOS"], ["bt", "BLUETOOTH"], ["hw", "HARDWARE"]]
    readonly property string tabId: tabs[tab][0]
    readonly property var rows: tabId === "dev" ? devs.devices : tabId === "bt" ? bt.devices : hw.items
    readonly property var current: rows[Math.min(sel, rows.length - 1)] || null
    readonly property var hints: [["[ ]", "aba"], ["j/k", "item"], ["h/l", "ação"], ["⏎", "faz"]]
    readonly property var kindColor: ({ "impressora": Theme.blue, "áudio": Theme.accent, "microfone": Theme.accent, "vídeo": Theme.magenta,
                                        "controle": Theme.ok, "armazenamento": Theme.yel })

    // Botões da linha escolhida, em cada aba.
    function actions() {
        const c = current;
        if (!c) return [];
        if (tabId === "dev") return c.actions;
        if (tabId === "hw") return (c.test && c.test.ready ? [{ id: "test", label: "TESTAR" }] : [])
                                   .concat(c.id === "disk" ? disks.disks.filter(d => d.worse).map(d => ({ id: "ack:" + d.name, label: "ACEITAR " + d.name })) : [])
                                   .concat([{ id: "btop", label: "BTOP (b)" }]);
        if (!c.paired) return [{ id: "pair", label: "PAREAR" }];
        return [{ id: c.connected ? "disconnect" : "connect", label: c.connected ? "DESCONECTAR" : "CONECTAR" },
                { id: c.trusted ? "untrust" : "trust", label: c.trusted ? "NÃO CONFIAR" : "CONFIAR" },
                { id: "remove", label: forget === c.mac ? "ESQUECER? d de novo" : "ESQUECER" }];
    }
    // O comando que a ação escolhida roda, para o quadro de baixo.
    function commandText() {
        const c = current;
        if (!c) return "";
        if (tabId === "dev") return c.command;
        if (tabId === "hw") {
            const a = actions()[Math.min(pick, actions().length - 1)];
            if (a && a.id === "btop") return "kitty --class lw-btop --title btop -e btop";
            if (a && a.id.indexOf("ack:") === 0) return "lw hw ack " + a.id.slice(4) + " --json";
            return c.test ? c.test.command : "";
        }
        const a = actions()[Math.min(pick, actions().length - 1)];
        return "bluetoothctl " + (a ? a.id : "info") + " " + c.mac;
    }

    // HARDWARE: o texto curto de agora de cada linha e se um alerta é dela.
    function liveText(id) {
        if (id === "disk") {
            const worst = disks.disks.map(d => d.worse ? "piorou" : d.health).find(h => h === "piorou" || h === "ruim" || h === "atenção");
            return worst || (disks.disks.some(d => d.health === "boa") ? "boa" : "");
        }
        if (!live) return "";
        const parts = id === "cpu" ? [live.cpu.usage, live.cpu.temp] : id === "gpu" && live.gpu ? [live.gpu.usage, live.gpu.temp]
                    : id === "ram" ? [live.ram.percent, null] : [null, null];
        return [parts[0] !== null ? parts[0].toFixed(0) + "%" : "", parts[1] !== null ? parts[1].toFixed(0) + "°" : ""].filter(x => x).join(" · ");
    }
    function alertOf(a, id) {
        return id === "cpu" ? a.id === "temp:CPU" : id === "gpu" ? a.id === "temp:GPU"
             : id === "disk" ? a.id.indexOf("temp:CPU") < 0 && a.id.indexOf("temp:GPU") < 0 : false;
    }

    function goTab(n) {
        tab = (n + tabs.length) % tabs.length;
        sel = 0; pick = 0; result = null; forget = "";
        stopMic();
        load();
    }
    function move(d) {
        if (!rows.length) return;
        sel = (sel + d + rows.length) % rows.length;
        pick = 0; forget = "";
        if (tabId === "hw") result = null;
        stopMic();
    }
    function load() {
        if (tabId === "dev") devReader.call(["dev", "list", "--json"]);
        else if (tabId === "bt") btReader.call(["bt", "list", "--json"]);
        else { hwReader.call(["hw", "info", "--json"]); liveReader.call(["hw", "live", "--json"]); diskReader.call(["hw", "disks", "--json"]); }
    }
    function openBtop() { btopper.call(["hw", "btop", "--json"]); }
    // Roda a ação de índice i da linha escolhida.
    function run(i) {
        const a = actions()[i];
        const c = current;
        if (!a || !c || busy) return;
        pick = i;
        if (tabId === "dev") {
            if (a.id === "mic") { startMic(c.id.slice(7)); return; }
            busy = c.name + ": " + a.label.toLowerCase();
            doer.call(["dev", "act", c.id, a.id, "--json"]);
        } else if (tabId === "bt") {
            if (a.id === "remove" && forget !== c.mac) { forget = c.mac; return; }
            forget = "";
            busy = a.label.toLowerCase() + " " + c.name;
            btDoer.call(["bt", "do", a.id, c.mac, "--json"]);
        } else if (a.id === "btop") {
            openBtop();
        } else if (a.id.indexOf("ack:") === 0) {
            busy = "aceitando " + a.id.slice(4);
            acker.call(["hw", "ack", a.id.slice(4), "--json"]);
        } else {
            busy = "testando " + c.name;
            result = null;
            tester.call(["hw", "test", c.id, "--json"]);
        }
    }
    function startMic(name) { mic = 0; sourceName = name; micOn = true; }
    function stopMic() { micOn = false; mic = 0; }
    function power() {
        if (busy || !bt.adapter.found) return;
        busy = bt.adapter.powered ? "desligando o bluetooth" : "ligando o bluetooth";
        btDoer.call(["bt", "do", bt.adapter.powered ? "power-off" : "power-on", "--json"]);
    }
    function scan() {
        if (busy) return;
        if (!bt.adapter.powered) { Status.say("[ WARN ] bluetooth desligado (b liga)", Theme.yel); return; }
        busy = "procurando aparelhos (10 s)";
        btDoer.call(["bt", "scan", "--json"]);
    }

    function handleKey(event) {
        if (event.text === "]") { goTab(tab + 1); return true; }
        if (event.text === "[") { goTab(tab - 1); return true; }
        switch (event.key) {
        case Qt.Key_J: case Qt.Key_Down: move(1); return true;
        case Qt.Key_K: case Qt.Key_Up: move(-1); return true;
        case Qt.Key_H: case Qt.Key_Left: { const n = actions().length; if (n) pick = (pick - 1 + n) % n; return true; }
        case Qt.Key_L: case Qt.Key_Right: { const n = actions().length; if (n) pick = (pick + 1) % n; return true; }
        case Qt.Key_Return: case Qt.Key_Enter: run(Math.min(pick, actions().length - 1)); return true;
        case Qt.Key_R: load(); return true;
        }
        if (tabId === "bt") {
            if (event.text === "s") { scan(); return true; }
            if (event.text === "b") { power(); return true; }
            if (event.text === "t") { const i = actions().findIndex(a => a.id === "trust" || a.id === "untrust"); if (i >= 0) run(i); return true; }
            if (event.text === "d") { const i = actions().findIndex(a => a.id === "remove"); if (i >= 0) run(i); return true; }
        }
        if (tabId === "hw" && event.text === "b") { openBtop(); return true; }
        if (event.key === Qt.Key_Escape && micOn) { stopMic(); return true; }
        return false;
    }

    // Ao abrir, lê as três abas (o bloco HARDWARE da barra lateral mostra um pouco de cada).
    Component.onCompleted: {
        devReader.call(["dev", "list", "--json"]);
        btReader.call(["bt", "list", "--json"]);
        hwReader.call(["hw", "info", "--json"]);
        liveReader.call(["hw", "live", "--json"]);
        diskReader.call(["hw", "disks", "--json"]);
    }
    function externalChange() { load(); }
    // Pendrive e controle entram e saem; o Bluetooth muda pelo Noctalia: relê a cada 5 s.
    Timer { interval: 5000; repeat: true; running: root.visible && root.tabId !== "hw" && !root.busy; onTriggered: root.load() }
    // HARDWARE: uso e temperatura a cada 2 s; o smartd grava a cada 30 min, então os discos a cada minuto bastam.
    Timer { interval: 2000; repeat: true; running: root.visible && root.tabId === "hw"; onTriggered: liveReader.call(["hw", "live", "--json"]) }
    Timer { interval: 60000; repeat: true; running: root.visible && root.tabId === "hw" && !root.busy; onTriggered: diskReader.call(["hw", "disks", "--json"]) }

    RiceCommand {
        id: devReader
        onSucceeded: data => { root.devs = data; root.sel = Math.min(root.sel, Math.max(0, data.devices.length - 1)); }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: btReader
        onSucceeded: data => { root.bt = data; root.btError = ""; root.sel = Math.min(root.sel, Math.max(0, data.devices.length - 1)); }
        onFailed: message => { root.btError = message; root.bt = ({ adapter: {}, devices: [] }); }
    }
    RiceCommand {
        id: hwReader
        onSucceeded: data => root.hw = data
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: liveReader
        onSucceeded: data => root.live = data
        onFailed: message => root.live = null
    }
    RiceCommand {
        id: diskReader
        onSucceeded: data => root.disks = data
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: btopper
        onSucceeded: data => Status.say("[ OK ] " + data.done, Theme.ok)
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: acker
        onSucceeded: data => { root.busy = ""; Status.say("[ OK ] " + data.done, Theme.ok); diskReader.call(["hw", "disks", "--json"]); }
        onFailed: message => { root.busy = ""; Status.say("[ FAIL ] " + message, Theme.red); }
    }
    RiceCommand {
        id: doer
        onSucceeded: data => { root.busy = ""; Status.say("[ OK ] " + data.done, Theme.ok); devReader.call(["dev", "list", "--json"]); }
        onFailed: message => { root.busy = ""; Status.say("[ FAIL ] " + message, Theme.red); }
    }
    RiceCommand {
        id: btDoer
        onSucceeded: data => { const what = root.busy; root.busy = ""; root.bt = data; Status.say("[ OK ] " + what, Theme.ok); }
        onFailed: message => { root.busy = ""; Status.say("[ FAIL ] " + message, Theme.red); btReader.call(["bt", "list", "--json"]); }
    }
    RiceCommand {
        id: tester
        onSucceeded: data => {
            root.busy = "";
            root.result = data;
            Status.say("[ OK ] " + data.id + ": " + data.value + " " + data.unit, Theme.ok);
            hwReader.call(["hw", "info", "--json"]);
        }
        onFailed: message => { root.busy = ""; Status.say("[ FAIL ] " + message, Theme.red); }
    }
    // O nível do microfone: uma linha JSON a cada 0,1 s por 5 s (Theme.lw: o sinal de parar chega).
    Process {
        running: root.micOn
        command: Theme.lw.concat(["dev", "mic", root.sourceName])
        stdout: SplitParser {
            onRead: line => {
                try {
                    const ev = JSON.parse(line);
                    if (ev.level !== undefined) root.mic = ev.level;
                    else if (ev.done) root.micOn = false;
                    else if (ev.error) { root.micOn = false; Status.say("[ FAIL ] " + ev.error, Theme.red); }
                } catch (e) {}
            }
        }
        onExited: root.micOn = false
    }

    RiceHeader {
        id: title
        title: "DISPOSITIVOS"
        note: root.busy ? root.busy + "…" : root.tabId === "dev" ? root.devs.devices.length + (root.devs.devices.length === 1 ? " dispositivo" : " dispositivos")
              : root.tabId === "bt" ? (root.bt.adapter.powered ? "bluetooth on" : "bluetooth off") : "teste rápido"
        noteColor: root.busy ? Theme.yel : Theme.dim
    }

    Row {
        id: chips
        anchors.top: title.bottom
        anchors.topMargin: 12
        spacing: 6
        Repeater {
            model: root.tabs
            Chip {
                required property var modelData
                required property int index
                label: modelData[1]
                on: root.tab === index
                onClicked: root.goTab(index)
            }
        }
    }
    RiceText {
        anchors.right: parent.right
        anchors.verticalCenter: chips.verticalCenter
        text: root.tabId === "bt" ? "[ ] aba · j/k · ⏎ · s procurar · b liga · t confia · d esquece"
              : root.tabId === "hw" ? "[ ] aba · j/k · h/l ação · ⏎ faz · b btop · r relê" : "[ ] aba · j/k · h/l ação · ⏎ faz · r relê"
        color: Theme.faint
        font.pixelSize: Theme.small
    }

    // ---- esquerda: a lista
    Rectangle {
        id: left
        anchors.top: chips.bottom
        anchors.topMargin: 12
        anchors.bottom: parent.bottom
        width: 380
        color: Theme.panel
        border.width: 1
        border.color: Theme.line
        clip: true

        Flickable {
            anchors.fill: parent
            anchors.margins: 12
            contentHeight: list.height
            boundsBehavior: Flickable.StopAtBounds

            Column {
                id: list
                width: parent.width
                spacing: 2

                // BLUETOOTH: o adaptador.
                Rectangle {
                    visible: root.tabId === "bt"
                    width: list.width
                    height: 28
                    color: "transparent"
                    RiceText { x: 8; anchors.verticalCenter: parent.verticalCenter; text: "bluetooth " + (root.bt.adapter.name ? "· " + root.bt.adapter.name + " " : "") + "(b)"; color: Theme.dim }
                    RiceText {
                        anchors.right: parent.right; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
                        text: root.bt.adapter.powered ? "[ ligado ]" : "[ desligado ]"
                        font.bold: true
                        color: root.bt.adapter.powered ? Theme.ok : Theme.faint
                    }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.power() }
                }
                RiceText {
                    visible: root.tabId === "bt"
                    topPadding: 6; bottomPadding: 4
                    text: "APARELHOS · s procura os de perto"
                    color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5
                }

                Repeater {
                    model: root.rows
                    Rectangle {
                        id: line
                        required property var modelData
                        required property int index
                        readonly property bool on: root.sel === index
                        width: list.width
                        height: 28
                        color: on ? Theme.accentA : "transparent"
                        Rectangle { width: 2; height: parent.height; color: Theme.accent; visible: line.on }
                        // ponto de estado
                        Rectangle {
                            visible: root.tabId !== "hw"
                            x: 10; anchors.verticalCenter: parent.verticalCenter
                            width: 7; height: 7
                            color: root.tabId === "dev" ? (line.modelData.ok ? Theme.ok : Theme.red)
                                   : line.modelData.connected ? Theme.ok : line.modelData.paired ? Theme.faint : Theme.blue
                        }
                        RiceText {
                            x: root.tabId === "hw" ? 10 : 24
                            width: root.tabId === "hw" ? 54 : parent.width - x - tag.width - 14
                            anchors.verticalCenter: parent.verticalCenter
                            text: line.modelData.name
                            color: root.tabId === "hw" ? Theme.accent : line.on ? Theme.fg : Theme.dim
                            elide: Text.ElideRight
                        }
                        RiceText {
                            visible: root.tabId === "hw"
                            x: 70; width: parent.width - 76 - (now.visible ? now.implicitWidth + 10 : 0)
                            anchors.verticalCenter: parent.verticalCenter
                            text: line.modelData.model || ""
                            color: line.on ? Theme.fg : Theme.dim
                            elide: Text.ElideRight
                        }
                        // HARDWARE: o valor de agora (uso · temperatura; nos discos, a pior saúde).
                        RiceText {
                            id: now
                            readonly property string value: root.tabId === "hw" ? root.liveText(line.modelData.id) : ""
                            visible: value !== ""
                            anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                            text: value
                            color: root.alerts.some(a => root.alertOf(a, line.modelData.id)) ? Theme.red : Theme.dim
                            font.pixelSize: Theme.small
                        }
                        Tag {
                            id: tag
                            visible: root.tabId !== "hw"
                            anchors.right: parent.right; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
                            label: root.tabId === "dev" ? line.modelData.kind
                                   : line.modelData.connected ? (line.modelData.battery !== null ? "▮ " + line.modelData.battery + "%" : "conectado")
                                   : line.modelData.paired ? "pareado" : "novo"
                            tint: root.tabId === "dev" ? (root.kindColor[line.modelData.kind] || Theme.dim) : Theme.dim
                        }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { root.sel = line.index; root.pick = 0; root.forget = ""; } }
                    }
                }

                RiceText {
                    visible: !root.rows.length
                    x: 8; topPadding: 4
                    width: list.width - 16
                    wrapMode: Text.Wrap
                    color: Theme.faint
                    text: root.tabId === "bt" ? (root.btError || (root.bt.adapter.powered ? "nenhum aparelho; s procura" : "bluetooth desligado"))
                          : root.tabId === "dev" ? "nenhum dispositivo encontrado" : "lendo o hardware…"
                }

                // HARDWARE: os alertas (temperatura acima do limite, saúde do disco que piorou, disco cheio).
                Repeater {
                    model: root.tabId === "hw" ? root.alerts : []
                    RiceText {
                        required property var modelData
                        x: 8; topPadding: 6
                        width: list.width - 16
                        wrapMode: Text.Wrap
                        color: modelData.level === "ruim" ? Theme.red : Theme.yel
                        text: "[ ! ] " + modelData.text
                    }
                }

                // DISPOSITIVOS: o que falta instalar para ver o resto.
                Repeater {
                    model: root.tabId === "dev" ? root.devs.missing : []
                    RiceText {
                        required property var modelData
                        x: 8; topPadding: 6
                        width: list.width - 16
                        wrapMode: Text.Wrap
                        color: Theme.faint
                        font.pixelSize: Theme.small
                        text: "sem " + modelData.command + ": " + modelData.why + " não aparece · sudo pacman -S " + modelData.package
                    }
                }
            }
        }
    }

    // ---- direita: o escolhido
    Rectangle {
        id: right
        anchors.top: left.top
        anchors.bottom: parent.bottom
        anchors.left: left.right
        anchors.leftMargin: 12
        anchors.right: parent.right
        color: Theme.panel
        border.width: 1
        border.color: Theme.line

        Column {
            id: detail
            x: 14; y: 12
            width: parent.width - 28
            spacing: 4

            Item {
                width: parent.width
                height: name.implicitHeight + 6
                RiceText {
                    id: name
                    width: parent.width - stateText.implicitWidth - 12
                    text: !root.current ? "—" : root.tabId === "hw" ? root.current.name + " · " + root.current.model : root.current.name.toUpperCase()
                    color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5
                    elide: Text.ElideRight
                }
                RiceText {
                    id: stateText
                    anchors.right: parent.right
                    text: !root.current ? "" : root.tabId === "dev" ? root.current.state
                          : root.tabId === "bt" ? (root.current.connected ? "conectado" : root.current.paired ? "pareado" : "não pareado")
                          : (root.current.test && root.current.test.ready ? "⏎ testar" : "")
                    color: Theme.faint; font.pixelSize: Theme.small
                }
            }

            // As linhas chave · valor.
            Repeater {
                model: !root.current ? []
                       : root.tabId === "dev" ? [["conexão", root.current.bus]].concat(root.current.info)
                       : root.tabId === "bt" ? [["endereço", root.current.mac], ["tipo", root.current.kind]]
                                               .concat(root.current.battery !== null ? [["bateria", root.current.battery + "%"]] : [])
                                               .concat([["confiável", root.current.trusted ? "sim (conecta sozinho)" : "não"]])
                       : root.current.info
                Item {
                    required property var modelData
                    width: detail.width
                    height: 20
                    RiceText { text: modelData[0]; color: Theme.dim }
                    RiceText { anchors.right: parent.right; width: parent.width - 180; horizontalAlignment: Text.AlignRight; elide: Text.ElideLeft; text: String(modelData[1]); color: Theme.fg }
                }
            }

            // HARDWARE: AO VIVO (CPU, GPU, RAM).
            Column {
                id: liveBlock
                readonly property string which: root.tabId === "hw" && root.current && root.live ? root.current.id : ""
                readonly property var value: which === "cpu" ? root.live.cpu.usage : which === "gpu" ? (root.live.gpu ? root.live.gpu.usage : null)
                                             : which === "ram" ? root.live.ram.percent : null
                readonly property var temp: which === "cpu" ? root.live.cpu.temp : which === "gpu" && root.live.gpu ? root.live.gpu.temp : null
                visible: which === "cpu" || which === "gpu" || which === "ram"
                width: parent.width
                topPadding: 10
                spacing: 4
                RiceText { text: "AO VIVO · a cada 2 s"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                RiceText {
                    text: (liveBlock.value !== null ? liveBlock.value.toFixed(0) + "% em uso" : liveBlock.which === "gpu" && root.live && root.live.gpu ? root.live.gpu.note || "sem leitura de uso" : "—")
                          + (liveBlock.which === "ram" && root.live ? " · " + root.live.ram.used + " de " + root.live.ram.total + " GiB" : "")
                          + (liveBlock.temp !== null ? " · " + liveBlock.temp.toFixed(0) + " °C" : "")
                    color: root.alerts.some(a => root.alertOf(a, liveBlock.which)) ? Theme.red : Theme.accent
                    font.pixelSize: 18
                }
                Rectangle {
                    visible: liveBlock.value !== null
                    width: parent.width; height: 6
                    color: Theme.raise
                    Rectangle { height: parent.height; width: parent.width * Math.min(1, (liveBlock.value || 0) / 100); color: Theme.accent
                        Behavior on width { NumberAnimation { duration: Theme.tMed } } }
                }
                // CPU: uma barrinha por núcleo.
                Row {
                    visible: liveBlock.which === "cpu"
                    spacing: 2
                    topPadding: 4
                    Repeater {
                        model: liveBlock.which === "cpu" ? root.live.cpu.cores : []
                        Rectangle {
                            required property var modelData
                            width: Math.max(4, Math.min(18, (liveBlock.width - 2 * root.live.cpu.cores.length) / Math.max(1, root.live.cpu.cores.length)))
                            height: 22
                            color: Theme.raise
                            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: parent.height * Math.min(1, (modelData || 0) / 100); color: Theme.line2 }
                        }
                    }
                }
                RiceText {
                    visible: liveBlock.which === "ram" && !!root.live && !!root.live.swap.total
                    text: root.live && root.live.swap.total ? "swap: " + root.live.swap.used + " de " + root.live.swap.total + " GiB" : ""
                    color: Theme.dim
                }
                RiceText {
                    visible: liveBlock.which !== "ram"
                    text: liveBlock.which === "cpu" && root.live.cpu.limit ? "limite " + root.live.cpu.limit + " °C ([devices] cpu_temp_limit)"
                          : liveBlock.which === "gpu" && root.live.gpu && root.live.gpu.limit ? "limite " + root.live.gpu.limit + " °C ([devices] gpu_temp_limit)" : ""
                    color: Theme.faint; font.pixelSize: Theme.small
                }
            }

            // HARDWARE › DISCO: cada disco com saúde, temperatura, desgaste e espaço (o registro do smartd).
            Column {
                visible: root.tabId === "hw" && !!root.current && root.current.id === "disk"
                width: parent.width
                topPadding: 10
                spacing: 4
                RiceText { text: "SAÚDE DOS DISCOS · do smartd"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                Repeater {
                    model: root.disks.disks
                    Column {
                        id: drive
                        required property var modelData
                        width: parent.width
                        spacing: 2
                        Item {
                            width: parent.width
                            height: driveName.implicitHeight
                            RiceText { id: driveName; width: parent.width - health.width - 8; elide: Text.ElideRight
                                       text: drive.modelData.name + " · " + drive.modelData.kind + " · " + drive.modelData.model; color: Theme.fg }
                            Tag {
                                id: health
                                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                                label: drive.modelData.health + (drive.modelData.worse ? " · piorou" : "") + (drive.modelData.stale ? " · antigo" : "")
                                tint: drive.modelData.health === "boa" && !drive.modelData.worse ? Theme.ok : drive.modelData.health === "sem dados" ? Theme.dim
                                      : drive.modelData.health === "ruim" ? Theme.red : Theme.yel
                            }
                        }
                        RiceText {
                            width: parent.width; wrapMode: Text.Wrap; color: Theme.dim
                            text: [drive.modelData.temp !== null ? drive.modelData.temp.toFixed(0) + " °C" : "",
                                   drive.modelData.wear !== null ? "desgaste " + drive.modelData.wear + "%" : "",
                                   drive.modelData.spare !== null ? "reserva " + drive.modelData.spare + "%" : "",
                                   drive.modelData.hours !== null ? drive.modelData.hours + " h ligado" : "",
                                   drive.modelData.updated ? "lido " + new Date(drive.modelData.updated * 1000).toLocaleTimeString(Qt.locale(), "HH:mm") : ""]
                                  .filter(x => x).join(" · ") || "sem temperatura nem SMART"
                        }
                        RiceText {
                            visible: drive.modelData.reasons.length > 0
                            width: parent.width; wrapMode: Text.Wrap; color: Theme.yel; font.pixelSize: Theme.small
                            text: drive.modelData.reasons.join(" · ")
                        }
                        Repeater {
                            model: drive.modelData.space
                            Item {
                                required property var modelData
                                width: drive.width
                                height: 18
                                RiceText { width: 140; elide: Text.ElideLeft; text: modelData.mount; color: Theme.dim; font.pixelSize: Theme.small }
                                Rectangle {
                                    x: 146; width: parent.width - 146 - 220; height: 5
                                    anchors.verticalCenter: parent.verticalCenter
                                    color: Theme.raise
                                    Rectangle { height: parent.height; width: parent.width * (modelData.percent || 0) / 100
                                                color: modelData.percent >= 95 ? Theme.red : modelData.percent >= 85 ? Theme.yel : Theme.line2 }
                                }
                                RiceText { anchors.right: parent.right; text: modelData.free + " livres de " + modelData.size; color: Theme.fg; font.pixelSize: Theme.small }
                            }
                        }
                    }
                }
                RiceText {
                    visible: !!root.disks.smartd && !!root.disks.smartd.note
                    width: parent.width; wrapMode: Text.Wrap; color: Theme.faint; font.pixelSize: Theme.small
                    text: root.disks.smartd ? root.disks.smartd.note || "" : ""
                }
            }

            // Os botões.
            Flow {
                width: parent.width
                spacing: 8
                topPadding: 12
                Repeater {
                    model: root.actions()
                    AccentButton {
                        required property var modelData
                        required property int index
                        label: modelData.label + (index === Math.min(root.pick, root.actions().length - 1) ? " ⏎" : "")
                        ghost: index !== Math.min(root.pick, root.actions().length - 1)
                        enabledState: !root.busy
                        onClicked: root.run(index)
                    }
                }
            }
            RiceText {
                visible: text !== ""
                width: parent.width
                topPadding: 8
                wrapMode: Text.Wrap
                color: Theme.faint
                font.pixelSize: Theme.small
                text: !root.current ? "" : root.tabId === "dev" ? root.current.note
                      : root.tabId === "bt" ? (!root.current.paired ? "aparelho que pede PIN ou confirmação: pareie pelo Bluetooth do Noctalia" : "")
                      : (root.current.test && !root.current.test.ready ? root.current.test.note : "")
            }
        }

        // DISPOSITIVOS: o nível do microfone.
        Column {
            visible: root.tabId === "dev" && (root.micOn || root.mic > 0)
            anchors.top: detail.bottom
            anchors.topMargin: 16
            x: 14
            width: parent.width - 28
            spacing: 6
            RiceText { text: root.micOn ? "FALE ALGO · NÍVEL DO MIC (5 s, Esc para)" : "NÍVEL DO MIC"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
            Rectangle {
                width: parent.width; height: 12
                color: Theme.raise
                Rectangle { height: parent.height; width: parent.width * root.mic; color: root.mic > 0.9 ? Theme.red : Theme.accent
                    Behavior on width { NumberAnimation { duration: 90 } } }
            }
        }

        // HARDWARE: o resultado e o histórico.
        Column {
            id: test
            visible: root.tabId === "hw" && !!root.current && !!root.current.test
            anchors.top: detail.bottom
            anchors.topMargin: 16
            x: 14
            width: parent.width - 28
            spacing: 6
            readonly property var t: root.current && root.current.test ? root.current.test : ({ recent: [] })
            readonly property var fresh: root.result && root.current && root.result.id === root.current.id ? root.result : null
            // O agora (se acabou de rodar) e os anteriores, com a barra relativa ao maior.
            readonly property var bars: (fresh ? [["agora", fresh.value]] : [])
                                        .concat((fresh ? fresh.recent.slice(0, -1) : t.recent).slice().reverse()
                                                .map(r => [new Date(r.at * 1000).toLocaleDateString(Qt.locale(), "dd/MM") + " " + new Date(r.at * 1000).toLocaleTimeString(Qt.locale(), "HH:mm"), r.value]))
            readonly property real peak: Math.max.apply(null, bars.map(b => b[1]).concat([1]))
            RiceText { text: "TESTE RÁPIDO"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
            RiceText {
                visible: !!test.fresh || root.busy !== ""
                text: root.busy ? (root.current && root.current.id === "gpu" ? "rodando… (o vkmark leva perto de 1 min)" : "rodando… (uns 5 s)") : test.fresh ? test.fresh.value.toLocaleString(Qt.locale("pt_BR"), "f", test.fresh.value % 1 ? 1 : 0) + " " + test.fresh.unit : ""
                color: Theme.accent
                font.pixelSize: root.busy ? Theme.fontSize : 22
            }
            RiceText {
                visible: !!test.fresh && test.fresh.previous !== null
                text: test.fresh && test.fresh.previous ? "antes: " + test.fresh.previous.value + " · melhor: " + test.fresh.best : ""
                color: Theme.dim
            }
            RiceText {
                visible: !test.fresh && !root.busy && !test.bars.length
                width: parent.width; wrapMode: Text.Wrap
                text: "nenhum resultado ainda. O teste compara com os teus anteriores (fica em ~/.local/share/lw/hardware.json)."
                color: Theme.faint
            }
            Repeater {
                model: test.bars
                Item {
                    required property var modelData
                    required property int index
                    width: test.width
                    height: 20
                    RiceText { width: 150; text: modelData[0]; color: index === 0 && test.fresh ? Theme.fg : Theme.dim }
                    Rectangle {
                        x: 160; width: parent.width - 160 - 90; height: 6
                        anchors.verticalCenter: parent.verticalCenter
                        color: Theme.raise
                        Rectangle { height: parent.height; width: parent.width * modelData[1] / test.peak; color: index === 0 && test.fresh ? Theme.accent : Theme.line2 }
                    }
                    RiceText { anchors.right: parent.right; text: modelData[1]; color: Theme.fg }
                }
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
                text: root.commandText() ? "$ " + root.commandText() : "—"
            }
        }
    }
}
