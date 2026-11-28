// Center.qml — a central de notificações, como no protótipo docs/prototipos/lw-menus.html: o histórico
// por app (o "lw menu notif list"), o não perturbe e limpar (tudo ou um app). Teclas: d, c, esc.
import QtQuick
import qs
import qs.components

Item {
    id: root

    signal done(string message)
    signal close()

    property var info: ({ dnd: false, total: 0, groups: [] })

    width: 380

    function load() { if (!reader.running) reader.call(["menu", "notif", "list", "--json"]); }
    function dnd() {
        if (setter.running) return;
        info = Object.assign({}, info, { dnd: !info.dnd });
        setter.call(["menu", "set", "dnd", info.dnd ? "on" : "off", "--json"]);
    }
    function clear(app) {
        if (setter.running) return;
        setter.call(["menu", "notif", "clear"].concat(app ? ["--app", app] : []).concat(["--json"]));
    }
    function key(event) {
        switch (event.key) {
        case Qt.Key_D: dnd(); return true;
        case Qt.Key_C: clear(""); return true;
        case Qt.Key_Escape: close(); return true;
        }
        return false;
    }

    RiceCommand { id: reader; onSucceeded: data => root.info = data; onFailed: message => root.done("[ FAIL ] " + message) }
    RiceCommand { id: setter; onSucceeded: () => root.load(); onFailed: message => { root.done("[ FAIL ] " + message); root.load(); } }

    Rectangle {
        anchors.fill: parent
        color: Theme.panel
        border.color: Theme.line2
        RiceText { text: "┌"; color: Theme.faint; font.pixelSize: Theme.small; x: 6; y: 4 }
        RiceText { text: "┐"; color: Theme.faint; font.pixelSize: Theme.small; anchors.right: parent.right; anchors.rightMargin: 6; y: 4 }

        Column {
            id: head
            x: 14
            width: parent.width - 28
            topPadding: 12
            bottomPadding: 12
            spacing: 8
            Item {
                width: parent.width
                height: title.implicitHeight
                RiceText { id: title; text: "NOTIFICAÇÕES"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                RiceText {
                    anchors.right: parent.right
                    text: "limpar tudo"
                    color: wipe.containsMouse ? Theme.red : Theme.faint
                    font.pixelSize: Theme.small
                    MouseArea { id: wipe; anchors.fill: parent; hoverEnabled: true; onClicked: root.clear("") }
                }
            }
            Item {
                width: parent.width
                height: dndText.implicitHeight
                RiceText { id: dndText; text: "não perturbe"; color: Theme.dim }
                RiceText { anchors.right: parent.right; text: root.info.dnd ? "[ on ]" : "[ off ]"; color: root.info.dnd ? Theme.accent : Theme.faint }
                MouseArea { anchors.fill: parent; onClicked: root.dnd() }
            }
        }
        Rectangle { y: head.height; width: parent.width; height: 1; color: Theme.line }

        Flickable {
            y: head.height + 1
            x: 14
            width: parent.width - 28
            height: parent.height - head.height - 28
            contentHeight: list.height
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: list
                width: parent.width
                topPadding: 6
                RiceText { visible: !root.info.total; width: parent.width; topPadding: 40; horizontalAlignment: Text.AlignHCenter
                           text: "nada por aqui ✓"; color: Theme.faint }
                Repeater {
                    model: root.info.groups
                    Column {
                        id: group
                        required property var modelData
                        width: list.width
                        Item {
                            width: parent.width
                            height: name.implicitHeight + 14
                            RiceText { id: name; y: 10; text: String(group.modelData.app).toUpperCase() + " · " + group.modelData.count
                                       color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5 }
                            RiceText {
                                y: 10
                                anchors.right: parent.right
                                text: "✕"
                                color: drop.containsMouse ? Theme.red : Theme.faint
                                font.pixelSize: Theme.small
                                MouseArea { id: drop; anchors.fill: parent; hoverEnabled: true; onClicked: root.clear(group.modelData.app) }
                            }
                        }
                        Repeater {
                            model: group.modelData.items
                            Item {
                                required property var modelData
                                width: group.width
                                height: lines.height + 6
                                Rectangle { width: 2; height: lines.height; color: modelData.urgency >= 2 ? Theme.red : Theme.line2 }
                                Column {
                                    id: lines
                                    x: 10
                                    width: parent.width - 10
                                    topPadding: 4
                                    bottomPadding: 4
                                    Item {
                                        width: parent.width
                                        height: summary.implicitHeight
                                        RiceText { id: summary; width: parent.width - 50; wrapMode: Text.Wrap; text: modelData.summary; color: Theme.fg }
                                        RiceText { anchors.right: parent.right; text: modelData.clock; color: Theme.faint; font.pixelSize: Theme.small }
                                    }
                                    RiceText { width: parent.width; wrapMode: Text.Wrap; visible: text !== ""; text: modelData.body; textFormat: Text.PlainText
                                               color: Theme.dim; font.pixelSize: Theme.small; maximumLineCount: 3; elide: Text.ElideRight }
                                }
                            }
                        }
                    }
                }
            }
        }

        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width
            height: 26
            color: "transparent"
            Rectangle { width: parent.width; height: 1; color: Theme.line }
            RiceText { x: 14; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: Theme.small; color: Theme.faint
                       text: "d não perturbe   c limpar   esc fechar" }
        }
    }
}
