// MenusScreen.qml — a seção MENUS na janela do LW: as três partes do processo dos menus (lançador, painel
// rápido, notificações), quem é o servidor de notificações agora, os atalhos de hoje e o cartão SEM NOCTALIA:
// quem faz hoje cada função do Noctalia (docs/sem-noctalia.md). Só desenha o "lw menu status" e o
// "lw menu funcoes"; s/x ligam e param o processo e l/p/n abrem cada menu ("lw menu run|stop|launcher|panel|center").
// Não muda nada do Noctalia nem dos atalhos: cada linha só mostra o passo para você rodar.
import QtQuick
import qs
import qs.components

Item {
    id: root

    property Item keyTarget: null
    property var info: null
    property var funcs: null

    function load() { if (!reader.running) reader.call(["menu", "status", "--json"]); }
    function loadFuncs() { if (!funcReader.running) funcReader.call(["menu", "funcoes", "--json"]); }
    function tag(estado) { return estado === "ativo" ? "[ OK ]" : estado === "erro" || estado === "faltando" ? "[FAIL]" : "[ -- ]"; }
    function tagColor(estado) { return estado === "ativo" ? Theme.ok : estado === "erro" || estado === "faltando" ? Theme.red : Theme.dim; }
    function run(args, text) { if (!doer.running) { Status.say("[ … ] " + text, Theme.accent); doer.call(["menu"].concat(args).concat(["--json"])); } }

    function handleKey(event) {
        switch (event.key) {
        case Qt.Key_S: run(["run"], "ligando os menus"); return true;
        case Qt.Key_X: run(["stop"], "parando os menus"); return true;
        case Qt.Key_L: run(["launcher"], "lançador"); return true;
        case Qt.Key_P: run(["panel"], "painel rápido"); return true;
        case Qt.Key_N: run(["center"], "central de notificações"); return true;
        case Qt.Key_R: load(); loadFuncs(); return true;
        }
        return false;
    }

    Component.onCompleted: { load(); loadFuncs(); }
    function externalChange() { load(); loadFuncs(); }
    Timer { interval: 4000; repeat: true; running: root.visible; onTriggered: root.load() }
    Timer { interval: 15000; repeat: true; running: root.visible; onTriggered: root.loadFuncs() }

    RiceCommand {
        id: funcReader
        onSucceeded: data => root.funcs = data
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }

    RiceCommand {
        id: reader
        onSucceeded: data => root.info = data
        onFailed: message => Status.say("[ FAIL ] " + message, Theme.red)
    }
    RiceCommand {
        id: doer
        onSucceeded: (data, warnings) => {
            Status.say(warnings.length ? "[ WARN ] " + warnings[0] : "[ OK ] pronto", warnings.length ? Theme.yel : Theme.ok);
            root.load();
        }
        onFailed: message => { Status.say("[ FAIL ] " + message, Theme.red); root.load(); }
    }

    Flickable {
        anchors.fill: parent
        anchors.margins: 24
        contentHeight: page.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        Column {
            id: page
            width: parent.width
            spacing: 22

            Column {
                width: parent.width
                spacing: 6
                RiceText { text: "MENUS"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                RiceText {
                    width: parent.width
                    wrapMode: Text.Wrap
                    color: Theme.dim
                    text: "Lançador, painel rápido e notificações num processo à parte da janela (lw menu run). "
                        + "Nada aqui mexe no Noctalia nem nos atalhos: a troca é à mão, pelo modules/menus/README.md."
                }
            }

            Row {
                spacing: 12
                Repeater {
                    model: [["PROCESSO", !root.info ? "…" : root.info.running ? "no ar" : "parado", root.info && root.info.running],
                            ["LANÇADOR", !root.info ? "…" : root.info.parts.launcher ? "SUPER+Espaço" : "desligado", root.info && root.info.parts.launcher],
                            ["PAINEL", !root.info ? "…" : root.info.parts.panel ? "SUPER+CTRL+Espaço" : "desligado", root.info && root.info.parts.panel],
                            ["NOTIFICAÇÕES", !root.info ? "…" : !root.info.owner ? "ninguém serve" : root.info.ours ? "os menus" : root.info.owner.program,
                             root.info && root.info.ours]]
                    Rectangle {
                        required property var modelData
                        width: 200
                        height: 60
                        color: modelData[2] ? Theme.accentA : "transparent"
                        border.color: modelData[2] ? Theme.accent : Theme.line2
                        Column {
                            x: 12
                            anchors.verticalCenter: parent.verticalCenter
                            RiceText { text: modelData[0]; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                            RiceText { text: modelData[1]; color: modelData[2] ? Theme.accent : Theme.fg }
                        }
                    }
                }
            }

            Column {
                width: parent.width
                spacing: 6
                RiceText { text: "SEM NOCTALIA (docs/sem-noctalia.md, só leitura)"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                RiceText { visible: !root.funcs; text: "lendo…"; color: Theme.dim }
                RiceText {
                    visible: !!root.funcs
                    color: Theme.dim
                    text: !root.funcs ? "" : "Noctalia: " + (root.funcs.noctalia.running ? "no ar (pid " + root.funcs.noctalia.pid + ")"
                                                             : root.funcs.noctalia.installed ? "instalado, fechado" : "não instalado")
                }
                Repeater {
                    model: root.funcs ? root.funcs.items : []
                    Column {
                        required property var modelData
                        width: page.width
                        Item {
                            width: parent.width
                            height: name.implicitHeight
                            RiceText { text: root.tag(modelData.estado); color: root.tagColor(modelData.estado) }
                            RiceText {
                                id: name
                                x: 72
                                width: 300
                                elide: Text.ElideRight
                                text: modelData.funcao + (modelData.opcional ? " (opcional)" : "")
                                color: modelData.estado === "desligado" ? Theme.faint : Theme.fg
                            }
                            RiceText {
                                x: 382
                                width: parent.width - x
                                elide: Text.ElideRight
                                text: modelData.substituto + " · " + modelData.detalhe
                                color: modelData.estado === "erro" || modelData.estado === "faltando" ? Theme.red : Theme.dim
                            }
                        }
                        RiceText {
                            visible: modelData.passo !== ""
                            x: 382
                            width: parent.width - x
                            elide: Text.ElideRight
                            text: modelData.sessao + " · " + modelData.passo
                            color: Theme.faint
                            font.pixelSize: Theme.small
                        }
                    }
                }
                RiceText {
                    visible: !!root.funcs
                    topPadding: 6
                    text: !root.funcs ? "" : "o Noctalia pode sair: " + (root.funcs.pode_sair ? "sim" : "não (" + root.funcs.pendentes + " pendentes)")
                    color: root.funcs && root.funcs.pode_sair ? Theme.ok : Theme.yel
                }
                RiceText { visible: !!root.info; color: Theme.faint; font.pixelSize: Theme.small
                           text: "um servidor de notificações só: com outro no ar, os menus abrem sem o deles" }
            }

            Column {
                width: parent.width
                spacing: 6
                RiceText { text: "ATALHOS DE HOJE (~/.config/hypr, só leitura)"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                RiceText { visible: root.info && !root.info.binds.length; text: "nenhum SUPER+Espaço nos .lua"; color: Theme.dim }
                Repeater {
                    model: root.info ? root.info.binds : []
                    Column {
                        required property var modelData
                        width: page.width
                        RiceText { text: modelData.keys + "  " + modelData.file + ":" + modelData.line; color: modelData.ours ? Theme.ok : Theme.fg }
                        RiceText { width: parent.width; elide: Text.ElideRight; text: modelData.text; color: Theme.faint; font.pixelSize: Theme.small }
                    }
                }
            }
        }
    }
}
