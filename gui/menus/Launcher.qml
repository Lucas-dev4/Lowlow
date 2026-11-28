// Launcher.qml — o lançador (SUPER+Espaço), como no protótipo docs/prototipos/lw-menus.html: um campo,
// os resultados por grupo e a prévia do selecionado. Prefixos: > comandos do lw, = conta, / arquivo,
// ! web. Quem busca e quem abre é o "lw menu search" e o "lw menu open"; aqui só se desenha.
import QtQuick
import qs
import qs.components

Item {
    id: root

    signal done(string message)
    signal close()

    property string query: ""
    property string asked: ""
    property var result: ({ mode: "APPS", items: [] })
    property int sel: 0
    readonly property var items: result.items || []
    readonly property var picked: items[Math.min(sel, items.length - 1)] || null

    width: 720
    implicitHeight: box.height

    function reset() { input.text = ""; query = ""; sel = 0; search(); input.forceActiveFocus(); }
    function write(text) { input.text = text; }
    function search() { if (!finder.running) { asked = query; finder.call(["menu", "search", query, "--json"]); } }
    function move(d) { if (items.length) sel = (sel + d + items.length) % items.length; }
    // ⏎ abre; ctrl+⏎ abre no editor; alt+⏎ mostra a pasta (só para arquivo).
    function go(how) {
        if (!picked || !picked.id || opener.running) return;
        opener.call(["menu", "open", picked.id, "--how", how || "default", "--json"]);
    }
    function key(event) {
        if (event.key === Qt.Key_Down || (event.key === Qt.Key_J && event.modifiers & Qt.ControlModifier)) { move(1); return true; }
        if (event.key === Qt.Key_Up || (event.key === Qt.Key_K && event.modifiers & Qt.ControlModifier)) { move(-1); return true; }
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            go(event.modifiers & Qt.ControlModifier ? "editor" : event.modifiers & Qt.AltModifier ? "folder" : "default");
            return true;
        }
        if (event.key === Qt.Key_Escape) { close(); return true; }
        return false;
    }

    // Uma busca por vez; o que se digitou no meio vai na próxima.
    Timer { id: settle; interval: 40; onTriggered: root.search() }
    onQueryChanged: settle.restart()

    RiceCommand {
        id: finder
        onSucceeded: data => {
            root.result = data;
            root.sel = 0;
            if (root.query !== root.asked) root.search();
        }
        onFailed: message => { root.result = { mode: "APPS", items: [] }; root.done("[ FAIL ] " + message); }
    }
    RiceCommand {
        id: opener
        onSucceeded: data => { root.close(); root.done(data.copied ? "copiado: " + data.copied : "abrindo " + data.opened); }
        onFailed: message => root.done("[ FAIL ] " + message)
    }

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

            Item {
                width: parent.width
                height: 50
                RiceText { id: prompt; text: "❯"; color: Theme.accent; font.bold: true; x: 16; anchors.verticalCenter: parent.verticalCenter }
                TextInput {
                    id: input
                    anchors { left: prompt.right; leftMargin: 10; right: mode.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                    color: Theme.fg
                    font.family: Theme.font
                    font.pixelSize: 15
                    selectionColor: Theme.accent
                    clip: true
                    focus: true
                    onTextChanged: root.query = text
                    Keys.onPressed: event => { if (root.key(event)) event.accepted = true; }
                    RiceText {
                        visible: !input.text
                        text: "buscar apps, arquivos, comandos…"
                        color: Theme.faint
                        font.pixelSize: 15
                    }
                }
                Rectangle {
                    id: mode
                    anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                    width: modeText.implicitWidth + 12
                    height: modeText.implicitHeight
                    color: Theme.accent
                    RiceText { id: modeText; anchors.centerIn: parent; text: root.result.mode || "APPS"; color: Theme.bg; font.pixelSize: Theme.small }
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
            }

            Row {
                width: parent.width
                height: 330

                ListView {
                    id: list
                    width: parent.width - 230
                    height: parent.height
                    clip: true
                    model: root.items
                    currentIndex: root.sel
                    topMargin: 6
                    bottomMargin: 6
                    boundsBehavior: Flickable.StopAtBounds
                    onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
                    delegate: Column {
                        id: row
                        required property var modelData
                        required property int index
                        readonly property bool head: index === 0 || root.items[index - 1].group !== modelData.group
                        readonly property bool on: index === root.sel
                        width: list.width
                        RiceText {
                            visible: row.head
                            text: row.modelData.group
                            color: Theme.faint
                            font.pixelSize: Theme.small
                            font.letterSpacing: 1.5
                            leftPadding: 16
                            topPadding: 8
                            bottomPadding: 3
                        }
                        Rectangle {
                            width: parent.width
                            height: 26
                            color: row.on ? Theme.accentA : "transparent"
                            Rectangle { width: 2; height: parent.height; color: row.on ? Theme.accent : "transparent" }
                            RiceText { x: 16; width: 22; horizontalAlignment: Text.AlignHCenter; anchors.verticalCenter: parent.verticalCenter
                                       text: row.modelData.icon; color: row.on ? Theme.accent : Theme.faint }
                            RiceText {
                                x: 46
                                width: parent.width - 46 - keyText.implicitWidth - 24
                                anchors.verticalCenter: parent.verticalCenter
                                elide: Text.ElideRight
                                textFormat: Text.StyledText
                                color: row.on ? Theme.fg : Theme.dim
                                text: root.mark(row.modelData.title) + "  <font color='" + Theme.faint + "' size='2'>" + root.plain(row.modelData.sub || "") + "</font>"
                            }
                            RiceText { id: keyText; anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                                       text: row.modelData.key || ""; color: Theme.faint; font.pixelSize: Theme.small }
                            MouseArea {
                                anchors.fill: parent
                                hoverEnabled: true
                                onEntered: root.sel = row.index
                                onClicked: { root.sel = row.index; root.go("default"); }
                            }
                        }
                    }
                }

                Rectangle {
                    width: 230
                    height: parent.height
                    color: "transparent"
                    Rectangle { width: 1; height: parent.height; color: Theme.line }
                    Column {
                        x: 14; y: 14
                        width: parent.width - 28
                        spacing: 6
                        readonly property var p: root.picked ? root.picked.preview : null
                        RiceText { text: parent.p ? parent.p.kind : "DICA"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                        RiceText {
                            width: parent.width
                            wrapMode: Text.Wrap
                            visible: !!parent.p
                            text: parent.p ? parent.p.big : ""
                            color: parent.p && parent.p.calc ? Theme.accent : Theme.fg
                            font.pixelSize: parent.p && parent.p.calc ? 26 : 14
                        }
                        RiceText { width: parent.width; wrapMode: Text.Wrap; color: Theme.dim; font.pixelSize: Theme.small
                                   text: parent.p ? parent.p.line : "tente > para comandos do LW ou = para contas" }
                        Rectangle {
                            visible: !!(parent.p && parent.p.cmd)
                            width: parent.width
                            height: cmdText.implicitHeight + 12
                            color: "transparent"
                            border.color: Theme.line2
                            RiceText { id: cmdText; x: 8; y: 6; width: parent.width - 16; wrapMode: Text.WrapAnywhere
                                       text: parent.parent.p ? parent.parent.p.cmd : ""; color: Theme.dim; font.pixelSize: Theme.small }
                        }
                    }
                }
            }

            Rectangle {
                width: parent.width
                height: 26
                color: "transparent"
                Rectangle { width: parent.width; height: 1; color: Theme.line }
                Row {
                    x: 14
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 14
                    Repeater {
                        model: [["↑↓", "mover"], ["⏎", "abrir"], [">", "comando"], ["=", "conta"], ["/", "arquivo"], ["!", "web"], ["esc", "fechar"]]
                        RiceText {
                            required property var modelData
                            textFormat: Text.StyledText
                            font.pixelSize: Theme.small
                            color: Theme.faint
                            text: "<font color='" + Theme.dim + "'>" + root.plain(modelData[0]) + "</font> " + modelData[1]
                        }
                    }
                }
            }
        }
    }

    function plain(text) { return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
    // O trecho buscado em destaque (só desenho; quem decide o que casa é o lw).
    function mark(title) {
        const q = (result.query || "").toLowerCase();
        const i = q ? String(title).toLowerCase().indexOf(q) : -1;
        if (i < 0) return plain(title);
        return plain(title.slice(0, i)) + "<font color='" + Theme.accent + "'>" + plain(title.slice(i, i + q.length)) + "</font>" + plain(title.slice(i + q.length));
    }
}
