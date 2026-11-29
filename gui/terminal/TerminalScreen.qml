// TerminalScreen.qml — tela TERMINAL: abas do kitty, cores, prompt, fastfetch e saudação, e as do Hyprland.
// Só desenha o que o "lw term state" manda e chama "lw term set|save|undo" e "lw greet add|remove".
import QtQuick
import Quickshell.Io
import qs
import qs.components

Item {
    id: root

    property Item keyTarget: null
    property var info: ({})
    property int tab: 0
    property int sel: 0
    // Valores já pedidos e ainda sem resposta (a barra anda sem esperar o Python).
    property var shown: ({})
    property var queued: null
    // MODELOS: tipo escolhido e o arquivo do zenity.
    property int kind: 0
    property string picked: ""

    readonly property var tabs: info.tabs || []
    readonly property var current: tabs[tab] || ({ id: "", controls: [] })
    readonly property var preview: info.preview || ({})
    // Abas em que a lista é uma escolha só: andar com j/k já escolhe.
    readonly property bool listTab: ["colors", "prompt"].indexOf(current.id) >= 0
    readonly property var greetControl: current.id === "greet" ? current.controls[0] : null
    readonly property var rows: !current.controls.length ? []
                              : current.id === "colors" || current.id === "prompt" ? current.controls[0].opts
                              : current.id === "greet" ? current.controls[0].opts.concat(["__when"]) : current.controls
    readonly property var hints: [["[ ]", "aba"], ["j/k", "item"], ["h/l", "valor"], ["w", "gravar"], ["u", "desfazer"]]

    // O valor de uma chave, contando o que já foi pedido.
    function value(control) { return !control ? undefined : shown[control.key] !== undefined ? shown[control.key] : control.value; }
    // Texto do valor de uma barra.
    function format(control, v) {
        const digits = control.step < 1 ? (control.step < 0.1 ? 2 : 1) : 0;
        return Number(v).toFixed(digits) + (control.unit || "");
    }
    // O controle de uma chave em qualquer aba.
    function find(key) {
        for (const t of tabs)
            for (const c of t.controls)
                if (c.key === key) return c;
        return null;
    }

    // Pede uma mudança ao vivo (a próxima espera a anterior).
    function send(key, v) {
        const next = Object.assign({}, shown);
        next[key] = v;
        shown = next;
        if (setter.running) { queued = [key, v]; return; }
        setter.call(["term", "set", key, String(v), "--json"]);
    }
    // Um passo numa barra, numa lista de opções ou num on/off.
    function step(control, d) {
        const v = value(control);
        if (control.kind === "range")
            send(control.key, Math.min(control.max, Math.max(control.min, Math.round((v + d * control.step) * 1000) / 1000)));
        else if (control.kind === "toggle")
            send(control.key, !v);
        else {
            const i = control.opts.indexOf(v);
            send(control.key, control.opts[(i + d + control.opts.length) % control.opts.length]);
        }
    }
    // Troca de aba.
    function goTab(n) {
        if (!tabs.length) return;
        tab = (n + tabs.length) % tabs.length;
        sel = 0;
        settle();
    }
    // Anda na lista da aba; nas de escolha única, já escolhe.
    function move(d) {
        if (!rows.length) return;
        sel = (sel + d + rows.length) % rows.length;
        if (listTab)
            send(current.controls[0].key, rows[sel]);
        else if (current.id === "greet" && rows[sel] !== "__when")
            send("greet.mode", rows[sel]);
    }
    function save() { if (!saver.running) saver.call(["term", "save", "--json"]); }
    function undo() { if (!saver.running) saver.call(["term", "undo", "--json"]); }
    // MODELOS: põe o que está nos campos.
    function addModel() {
        const k = (info.kinds || [])[kind];
        if (!k) return;
        const v = ["cmd", "dir"].indexOf(k.id) >= 0 ? modelValue.text.trim() : picked;
        if (!v) { Status.say("[ WARN ] " + (k.id === "cmd" ? "escreva o comando" : k.id === "dir" ? "escreva a pasta" : "escolha um arquivo"), Theme.yel); return; }
        modeler.call(["greet", "add", "--kind", k.id, "--name", modelName.text.trim(), v, "--json"]);
    }
    // MODELOS: tira o modelo da linha escolhida.
    function removeModel() {
        const id = rows[sel] || "";
        if (current.id === "greet" && id.indexOf("modelo:") === 0)
            modeler.call(["greet", "remove", id.slice(7), "--json"]);
    }

    function handleKey(event) {
        if (event.text === "]") { goTab(tab + 1); return true; }
        if (event.text === "[") { goTab(tab - 1); return true; }
        switch (event.key) {
        case Qt.Key_J: case Qt.Key_Down: move(1); return true;
        case Qt.Key_K: case Qt.Key_Up: move(-1); return true;
        case Qt.Key_H: case Qt.Key_Left: case Qt.Key_L: case Qt.Key_Right: {
            const d = event.key === Qt.Key_H || event.key === Qt.Key_Left ? -1 : 1;
            if (current.id === "greet") { if (rows[sel] === "__when") step(current.controls[1], d); }
            else if (listTab) move(d);
            else if (current.controls[sel]) step(current.controls[sel], d);
            return true;
        }
        case Qt.Key_Space: case Qt.Key_Return: case Qt.Key_Enter:
            if (!listTab && current.id !== "greet" && current.controls[sel]) { step(current.controls[sel], 1); return true; }
            return false;
        case Qt.Key_F: if (current.id === "greet") { step(current.controls[1], 1); return true; } return false;
        case Qt.Key_X: if (current.id === "greet") { removeModel(); return true; } return false;
        case Qt.Key_W: save(); return true;
        case Qt.Key_U: undo(); return true;
        }
        return false;
    }

    Component.onCompleted: reader.call(["term", "state", "--json"])
    function externalChange() { reader.call(["term", "state", "--json"]); }
    // Ao chegar, a linha escolhida é a do valor atual.
    function settle() {
        if (listTab) sel = Math.max(0, rows.indexOf(current.controls[0].value));
        else if (current.id === "greet") sel = Math.max(0, rows.indexOf(current.controls[0].value));
    }

    RiceCommand {
        id: reader
        onSucceeded: data => { root.info = data; root.settle(); }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: setter
        onSucceeded: (data, warnings) => {
            root.info = data;
            if (root.queued) {
                const q = root.queued;
                root.queued = null;
                setter.call(["term", "set", q[0], String(q[1]), "--json"]);
            } else
                root.shown = ({});
            if (warnings.length) Status.say("[ INFO ] " + warnings[0], Theme.dim);
        }
        onFailed: message => { root.shown = ({}); root.queued = null; Status.say("[ FAIL ] " + message, Theme.red); }
    }
    RiceCommand {
        id: saver
        onSucceeded: (data, warnings) => {
            root.info = data;
            root.shown = ({});
            root.settle();
            const what = data.undone !== undefined ? (data.undone ? "[ OK ] desfeito: " + data.undone : "[ INFO ] nada para desfazer")
                                                   : "[ OK ] gravado em ~/.config/lw/terminal (backup feito)";
            Status.say(warnings.length && data.undone === undefined ? "[ INFO ] " + warnings[0] : what, warnings.length ? Theme.dim : Theme.ok);
        }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: modeler
        onSucceeded: data => {
            root.picked = "";
            modelValue.text = "";
            modelName.text = "";
            Status.say(data.model ? "[ OK ] modelo " + data.model.name + " salvo (entra no sorteio também)" : "[ OK ] modelo " + data.removed.name + " removido");
            reader.call(["term", "state", "--json"]);
        }
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    // O seletor de arquivo do sistema (zenity), para imagem, texto e script.
    Process {
        id: chooser
        command: ["zenity", "--file-selection", "--title=LW — arquivo do modelo"]
        stdout: StdioCollector { onStreamFinished: { const p = text.trim(); if (p) { root.picked = p; if (!modelName.text) modelName.text = p.split("/").pop().replace(/\.[^.]+$/, ""); } } }
    }

    RiceHeader {
        id: title
        title: "TERMINAL"
        note: (info.live || []).length ? (info.live.length + (info.live.length === 1 ? " mudança ao vivo" : " mudanças ao vivo")) : "sem mudanças"
        noteColor: (info.live || []).length ? Theme.accent : Theme.dim
    }

    // As abas: as do terminal, o separador e as do Hyprland.
    Row {
        id: chips
        anchors.top: title.bottom
        anchors.topMargin: 12
        spacing: 6
        Repeater {
            model: root.tabs
            Row {
                required property var modelData
                required property int index
                spacing: 6
                RiceText {
                    visible: modelData.hyprland && !root.tabs[index - 1].hyprland
                    anchors.verticalCenter: parent.verticalCenter
                    text: "│ hyprland"
                    color: Theme.faint
                }
                Chip {
                    label: modelData.name
                    on: root.tab === index
                    onClicked: root.goTab(index)
                }
            }
        }
    }
    RiceText {
        anchors.right: parent.right
        anchors.verticalCenter: chips.verticalCenter
        text: "[ ] aba · j/k · h/l · w gravar"
        color: Theme.faint
        font.pixelSize: Theme.small
    }

    // ---- esquerda: os controles da aba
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
            contentHeight: column.height
            boundsBehavior: Flickable.StopAtBounds

            Column {
                id: column
                width: parent.width
                spacing: 4

                // KITTY, FASTFETCH, ANIMAÇÕES, JANELAS, INPUT: uma linha por controle.
                Repeater {
                    model: root.listTab || root.current.id === "greet" ? [] : root.current.controls
                    Rectangle {
                        id: line
                        required property var modelData
                        required property int index
                        readonly property bool on: root.sel === index
                        readonly property var v: root.value(modelData)
                        width: column.width
                        height: Math.max(30, opts.height + 8)
                        color: on ? Theme.accentA : "transparent"
                        Rectangle { width: 2; height: parent.height; color: Theme.accent; visible: line.on }
                        RiceText {
                            x: 10
                            width: 120
                            anchors.verticalCenter: parent.verticalCenter
                            text: line.modelData.name
                            color: line.modelData.changed ? Theme.accent : line.on ? Theme.fg : Theme.dim
                            elide: Text.ElideRight
                        }
                        // barra
                        Item {
                            visible: line.modelData.kind === "range"
                            x: 134
                            width: parent.width - 134 - 64
                            height: parent.height
                            Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 2; color: Theme.line2 }
                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                height: 2
                                color: Theme.accent
                                width: line.modelData.kind === "range" ? parent.width * (line.v - line.modelData.min) / (line.modelData.max - line.modelData.min) : 0
                            }
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: mouse => {
                                    const c = line.modelData;
                                    root.sel = line.index;
                                    root.send(c.key, Math.round((c.min + (c.max - c.min) * mouse.x / width) / c.step) * c.step);
                                }
                            }
                        }
                        RiceText {
                            visible: line.modelData.kind === "range"
                            anchors.right: parent.right
                            anchors.rightMargin: 6
                            anchors.verticalCenter: parent.verticalCenter
                            text: line.modelData.kind === "range" ? root.format(line.modelData, line.v) : ""
                            color: Theme.fg
                        }
                        // on/off
                        RiceText {
                            visible: line.modelData.kind === "toggle"
                            anchors.right: parent.right
                            anchors.rightMargin: 6
                            anchors.verticalCenter: parent.verticalCenter
                            text: line.v ? "[ sim ]" : "[ não ]"
                            font.bold: true
                            color: line.v ? Theme.accent : Theme.dim
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { root.sel = line.index; root.step(line.modelData, 1); } }
                        }
                        // opções
                        Flow {
                            id: opts
                            visible: line.modelData.kind === "opts"
                            x: 134
                            width: parent.width - 140
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 4
                            Repeater {
                                model: line.modelData.kind === "opts" ? line.modelData.opts : []
                                Chip {
                                    required property string modelData
                                    label: modelData.length > 14 ? modelData.slice(0, 13) + "…" : modelData
                                    on: line.v === modelData
                                    onClicked: { root.sel = line.index; root.send(line.modelData.key, modelData); }
                                }
                            }
                        }
                    }
                }

                // CORES, PROMPT e SAUDAÇÃO: uma linha por escolha.
                Repeater {
                    model: root.listTab || root.current.id === "greet" ? root.rows.filter(r => r !== "__when") : []
                    Rectangle {
                        id: choice
                        required property string modelData
                        required property int index
                        readonly property var control: root.current.id === "greet" ? root.greetControl : root.current.controls[0]
                        readonly property bool chosen: root.value(control) === modelData
                        readonly property var greet: (root.info.greets || []).find(g => g.id === modelData) || null
                        width: column.width
                        height: 26
                        color: root.sel === index ? Theme.accentA : "transparent"
                        Rectangle { width: 2; height: parent.height; color: Theme.accent; visible: root.sel === choice.index }
                        RiceText {
                            x: 10
                            anchors.verticalCenter: parent.verticalCenter
                            text: (choice.chosen ? "● " : "  ") + (choice.greet ? (choice.greet.model ? "★ " : "") + choice.greet.name
                                  : root.current.id === "prompt" ? root.info.prompts[choice.modelData] : choice.modelData)
                                  + (choice.modelData === "wallpaper" ? "  (adaptativo)" : "")
                            color: choice.chosen ? Theme.accent : Theme.fg
                        }
                        RiceText {
                            visible: choice.greet !== null
                            anchors.right: parent.right
                            anchors.rightMargin: 6
                            anchors.verticalCenter: parent.verticalCenter
                            text: choice.greet ? choice.greet.note : ""
                            color: Theme.faint
                            font.pixelSize: Theme.small
                        }
                        Row {
                            visible: root.current.id === "colors"
                            anchors.right: parent.right
                            anchors.rightMargin: 6
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 2
                            Repeater {
                                model: root.current.id === "colors" ? ((root.info.schemes || {})[choice.modelData] || []).slice(1, 7) : []
                                Rectangle { required property string modelData; width: 9; height: 9; color: modelData }
                            }
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: { root.sel = choice.index; root.send(choice.control.key, choice.modelData); }
                        }
                    }
                }

                // CORES: as 16 cores do esquema escolhido.
                Grid {
                    visible: root.current.id === "colors"
                    columns: 8
                    spacing: 3
                    topPadding: 10
                    Repeater {
                        model: root.current.id === "colors" ? (root.preview.colors || []) : []
                        Rectangle {
                            required property string modelData
                            required property int index
                            width: (column.width - 21) / 8
                            height: 22
                            color: modelData
                            RiceText { x: 3; anchors.bottom: parent.bottom; text: parent.index; font.pixelSize: 9; color: parent.index === 0 || parent.index === 8 ? "#888888" : "#00000088" }
                        }
                    }
                }

                // SAUDAÇÃO: quando, e os MODELOS.
                Column {
                    visible: root.current.id === "greet"
                    width: column.width
                    spacing: 8
                    topPadding: 10
                    Rectangle {
                        width: parent.width
                        height: 28
                        color: root.rows[root.sel] === "__when" ? Theme.accentA : "transparent"
                        Rectangle { width: 2; height: parent.height; color: Theme.accent; visible: root.rows[root.sel] === "__when" }
                        RiceText { x: 10; anchors.verticalCenter: parent.verticalCenter; text: "QUANDO (f)"; color: Theme.faint; font.pixelSize: Theme.small }
                        Row {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 4
                            Repeater {
                                model: [["sempre", "todo terminal"], ["dia", "1º do dia"]]
                                Chip {
                                    required property var modelData
                                    label: modelData[1]
                                    on: root.current.id === "greet" && root.value(root.current.controls[1]) === modelData[0]
                                    onClicked: root.send("greet.when", modelData[0])
                                }
                            }
                        }
                    }
                    RiceText { text: "MODELOS · coloque o teu  (x tira o escolhido)"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                    Flow {
                        width: parent.width
                        spacing: 4
                        Repeater {
                            model: root.info.kinds || []
                            Chip {
                                required property var modelData
                                required property int index
                                label: modelData.name
                                on: root.kind === index
                                onClicked: { root.kind = index; root.picked = ""; }
                            }
                        }
                    }
                    readonly property var kindInfo: (root.info.kinds || [])[root.kind] || ({ id: "cmd", help: "" })
                    RiceInput {
                        id: modelValue
                        visible: ["cmd", "dir"].indexOf(parent.kindInfo.id) >= 0
                        width: parent.width
                        placeholder: parent.kindInfo.id === "dir" ? "ex: ~/Imagens/gifs" : "ex: fortune -s | lolcat"
                    }
                    Row {
                        visible: !modelValue.visible
                        spacing: 8
                        AccentButton { label: "ESCOLHER ARQUIVO"; ghost: true; onClicked: chooser.running = true }
                        RiceText { anchors.verticalCenter: parent.verticalCenter; text: root.picked ? root.picked.split("/").pop() : "nenhum"; color: Theme.dim }
                    }
                    Row {
                        width: parent.width
                        spacing: 6
                        RiceInput { id: modelName; width: parent.width - saveModel.width - 6; placeholder: "nome (ex: meu gif)"; onFinished: root.addModel() }
                        AccentButton { id: saveModel; label: "SALVAR"; onClicked: root.addModel() }
                    }
                    RiceText { width: parent.width; wrapMode: Text.Wrap; text: parent.kindInfo.help + ". Arquivo: o LW copia para ~/.config/lw/greet/."; color: Theme.faint; font.pixelSize: Theme.small }
                }
            }
        }
    }

    // ---- direita: a prévia e os comandos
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

        RiceText {
            id: previewTitle
            x: 12; y: 10
            text: root.current.id === "anim" ? "CURVA E PRÉVIA" : root.current.id === "windows" ? "PRÉVIA DO LAYOUT" : root.current.id === "input" ? "TECLADO E TOUCHPAD" : "PRÉVIA · sobre o wallpaper"
            color: Theme.faint
            font.pixelSize: Theme.small
            font.letterSpacing: 1.5
        }

        Rectangle {
            id: stage
            anchors.top: previewTitle.bottom
            anchors.topMargin: 8
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 12
            anchors.bottom: cmds.top
            anchors.bottomMargin: 10
            color: Theme.raise
            border.width: 1
            border.color: Theme.line
            clip: true

            Image {
                anchors.fill: parent
                anchors.margins: 1
                source: Status.wallpaper ? "file://" + Status.wallpaper : ""
                sourceSize.width: 900
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                opacity: root.current.id === "anim" ? 0.35 : 1
            }

            // O kitty de mentira (abas do terminal).
            Rectangle {
                id: kit
                visible: !root.current.hyprland
                anchors.fill: parent
                anchors.margins: 26
                color: Qt.alpha(root.preview.background || Theme.bg, root.preview.opacity || 1)
                border.width: 1
                border.color: Theme.accent
                clip: true
                Column {
                    x: root.preview.padding || 0
                    y: root.preview.padding || 0
                    width: parent.width - 2 * x
                    spacing: 0
                    Image {
                        visible: (root.preview.image || "") !== ""
                        source: root.preview.image ? "file://" + root.preview.image : ""
                        height: visible ? Math.min(150, implicitHeight) : 0
                        fillMode: Image.PreserveAspectFit
                    }
                    Repeater {
                        model: (root.preview.greet || []).concat((root.preview.greet || []).length ? [[]] : []).concat(root.preview.body || [])
                        Text {
                            required property var modelData
                            required property int index
                            readonly property bool last: index === (root.preview.greet || []).length + ((root.preview.greet || []).length ? 1 : 0) + (root.preview.body || []).length - 1
                            textFormat: Text.StyledText
                            font.family: root.preview.font || Theme.font
                            font.pixelSize: Math.round((root.preview.size || 11) * 1.1)
                            lineHeightMode: Text.ProportionalHeight
                            lineHeight: (root.preview.line || 100) / 100
                            color: root.preview.foreground || Theme.fg
                            text: (modelData.length ? modelData.map(p => "<font color='" + p[1] + "'>" + p[0].replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/ /g, "&nbsp;") + "</font>").join("") : "&nbsp;")
                                  + (last ? "<font color='" + root.preview.accent + "'>" + ({ block: "█", beam: "▏", underline: "▁" })[root.preview.cursor || "block"] + "</font>" : "")
                        }
                    }
                }
            }

            // ANIMAÇÕES: a curva e uma janela que entra e sai com ela.
            Item {
                visible: root.current.id === "anim"
                anchors.fill: parent
                anchors.margins: 16
                Canvas {
                    id: curve
                    width: Math.min(parent.height, 220)
                    height: width
                    readonly property var pts: root.preview.curve || [0, 0, 1, 1]
                    onPtsChanged: requestPaint()
                    onPaint: {
                        const g = getContext("2d"), s = width - 20, o = 10, y = v => o + s - v * s * 0.8 - s * 0.1;
                        g.reset();
                        g.strokeStyle = Theme.line2; g.lineWidth = 1; g.strokeRect(o, o, s, s);
                        g.strokeStyle = Theme.accent; g.lineWidth = 2; g.beginPath();
                        g.moveTo(o, y(0)); g.bezierCurveTo(o + pts[0] * s, y(pts[1]), o + pts[2] * s, y(pts[3]), o + s, y(1)); g.stroke();
                    }
                }
                Rectangle {
                    id: demo
                    property bool inside: true
                    x: curve.width + 30 + (parent.width - curve.width - 30) * 0.2
                    y: parent.height * 0.2
                    width: (parent.width - curve.width - 30) * 0.6
                    height: parent.height * 0.6
                    color: Qt.alpha(Theme.bg, 0.9)
                    border.width: 1
                    border.color: Theme.accent
                    readonly property var anim: root.current.id === "anim" ? root.current.controls : []
                    readonly property string style: anim.length ? root.value(anim[2]) : "popin 98%"
                    readonly property int ms: anim.length ? root.value(anim[1]) * 100 : 150
                    opacity: inside || style === "slide" ? 1 : 0
                    scale: inside || style !== "popin 98%" ? 1 : 0.6
                    transform: Translate { x: demo.inside || demo.style !== "slide" ? 0 : demo.width * 1.4 }
                    Behavior on opacity { NumberAnimation { duration: demo.ms; easing.type: Easing.BezierSpline; easing.bezierCurve: (root.preview.curve || [0, 0, 1, 1]).concat([1, 1]) } }
                    Behavior on scale { NumberAnimation { duration: demo.ms; easing.type: Easing.BezierSpline; easing.bezierCurve: (root.preview.curve || [0, 0, 1, 1]).concat([1, 1]) } }
                    RiceText { x: 8; y: 6; text: "kitty\n❯ _"; color: Theme.dim }
                    Timer { running: root.current.id === "anim"; repeat: true; interval: demo.ms + 700; onTriggered: demo.inside = !demo.inside }
                }
            }

            // JANELAS: três janelas com os gaps, a borda e o arredondamento.
            Item {
                id: lay
                visible: root.current.id === "windows"
                anchors.fill: parent
                readonly property var c: root.current.id === "windows" ? root.current.controls : []
                readonly property real gin: c.length ? root.value(c[0]) : 5
                readonly property real gout: c.length ? root.value(c[1]) : 20
                readonly property real bs: c.length ? root.value(c[2]) : 1
                readonly property real rnd: c.length ? root.value(c[3]) : 0
                readonly property bool dim: c.length ? root.value(c[4]) : false
                readonly property real half: (width - 2 * gout - gin) / 2
                readonly property real halfH: (height - 2 * gout - gin) / 2
                Repeater {
                    model: [[0, 0, 1, 2, "nvim"], [1, 0, 1, 1, "kitty"], [1, 1, 1, 1, "cliamp"]]
                    Rectangle {
                        required property var modelData
                        required property int index
                        x: lay.gout + modelData[0] * (lay.half + lay.gin)
                        y: lay.gout + modelData[1] * (lay.halfH + lay.gin)
                        width: lay.half
                        height: modelData[3] === 2 ? lay.height - 2 * lay.gout : lay.halfH
                        radius: lay.rnd
                        color: Qt.alpha(Theme.bg, 0.88)
                        border.width: lay.bs
                        border.color: index === 0 ? Theme.accent : Theme.line2
                        opacity: lay.dim && index !== 0 ? 0.55 : 1
                        Behavior on x { NumberAnimation { duration: Theme.tFast } }
                        Behavior on width { NumberAnimation { duration: Theme.tFast } }
                        RiceText { x: 8; y: 6; text: parent.modelData[4]; color: Theme.dim }
                    }
                }
            }

            // INPUT: o que cada valor quer dizer.
            Column {
                visible: root.current.id === "input"
                x: 16; y: 16
                width: parent.width - 32
                spacing: 6
                RiceText { width: parent.width; wrapMode: Text.Wrap; color: Theme.fg
                    text: root.current.id === "input" ? "Segurando uma tecla: espera " + root.value(root.current.controls[1]) + " ms e repete " + root.value(root.current.controls[0]) + " vezes por segundo." : "" }
                RiceText { width: parent.width; wrapMode: Text.Wrap; color: Theme.dim
                    text: root.current.id === "input" ? "Mouse e touchpad: sensibilidade " + root.value(root.current.controls[2]) + " (de -1 a 1); rolagem " + (root.value(root.current.controls[3]) ? "natural (como no celular)." : "comum.") : "" }
                RiceText { width: parent.width; wrapMode: Text.Wrap; color: Theme.dim
                    text: root.current.id === "input" ? "Teclado: " + root.value(root.current.controls[4]) + ". Teste num campo de texto qualquer: a mudança já vale." : "" }
            }
        }

        // Os comandos que as mudanças ao vivo rodaram.
        Rectangle {
            id: cmds
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: 12
            height: Math.min(130, cmdText.implicitHeight + 14)
            color: Theme.raise
            clip: true
            RiceText {
                id: cmdText
                x: 8; y: 7
                width: parent.width - 16
                wrapMode: Text.WrapAnywhere
                font.pixelSize: Theme.small
                color: (root.info.commands || []).length ? Theme.fg : Theme.faint
                text: (root.info.commands || []).length ? root.info.commands.map(c => (c[0] === "#" ? "" : "$ ") + c).join("\n") : "mexa em algo: os comandos aparecem aqui"
            }
        }
    }
}
