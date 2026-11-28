// Toasts.qml — as notificações que chegam no canto, como no protótipo docs/prototipos/lw-menus.html:
// app, hora, ✕, título, texto e os botões das ações. Somem depois de [menus] toast_seconds (o mouse em
// cima segura); a crítica fica até fechar. No máximo 4; a mais nova em cima.
import QtQuick
import Quickshell
import qs
import qs.components

Item {
    id: root

    // { key, app, summary, body, critical, clock, notification (a viva, ou null para aviso do próprio lw) }
    property var list: []
    readonly property int seconds: Math.max(1, Number(Quickshell.env("LW_MENUS_TOAST") || 5))

    width: 360
    implicitWidth: 360
    implicitHeight: list.length ? column.height : 0

    function push(n, entry) {
        const item = { key: String(entry.key || Date.now()), app: entry.app || "lw", summary: entry.summary || "", body: entry.body || "",
                       critical: (entry.urgency || 1) >= 2, clock: Qt.formatTime(new Date(), "hh:mm"), notification: n };
        list = [item].concat(list).slice(0, 4);
        if (n) n.closed.connect(() => drop(item.key, false));
    }
    function say(text) { push(null, { app: "lw", summary: text, urgency: 1 }); }
    // close: true pede ao app que feche (✕); false: a notificação já saiu.
    function drop(key, close) {
        const item = list.find(t => t.key === key);
        list = list.filter(t => t.key !== key);
        if (close && item && item.notification) item.notification.dismiss();
    }
    function clear() { list = []; }

    Column {
        id: column
        width: parent.width
        spacing: 8
        Repeater {
            model: root.list
            Rectangle {
                id: toast
                required property var modelData
                readonly property var n: modelData.notification
                readonly property var actions: n ? n.actions : []
                width: column.width
                height: body.height + 20
                color: Theme.panel
                border.color: Theme.line2
                clip: true
                Rectangle { width: 2; height: parent.height; color: toast.modelData.critical ? Theme.red : Theme.accent }
                HoverHandler { id: hover }
                // A vida do toast: a barra de baixo esvazia; o mouse em cima pausa.
                property real life: 1
                NumberAnimation on life {
                    running: !toast.modelData.critical
                    paused: running && hover.hovered
                    from: 1; to: 0
                    duration: root.seconds * 1000
                    onFinished: { root.drop(toast.modelData.key, false); if (toast.n) toast.n.expire(); }
                }
                Column {
                    id: body
                    x: 12; y: 10
                    width: parent.width - 24
                    spacing: 3
                    Item {
                        width: parent.width
                        height: appName.implicitHeight
                        RiceText { id: appName; text: String(toast.modelData.app).toUpperCase(); font.pixelSize: Theme.small; font.letterSpacing: 1
                                   color: toast.modelData.critical ? Theme.red : Theme.accent }
                        RiceText {
                            anchors.right: parent.right
                            text: toast.modelData.clock + " · ✕"
                            color: Theme.faint
                            font.pixelSize: Theme.small
                            MouseArea { anchors.fill: parent; onClicked: root.drop(toast.modelData.key, true) }
                        }
                    }
                    RiceText { width: parent.width; wrapMode: Text.Wrap; text: toast.modelData.summary; color: Theme.fg }
                    RiceText { width: parent.width; wrapMode: Text.Wrap; visible: text !== ""; text: toast.modelData.body
                               color: Theme.dim; font.pixelSize: Theme.small; maximumLineCount: 4; elide: Text.ElideRight; textFormat: Text.PlainText }
                    Row {
                        visible: toast.actions.length > 0
                        spacing: 6
                        topPadding: 5
                        Repeater {
                            model: toast.actions
                            Rectangle {
                                required property var modelData
                                required property int index
                                width: label.implicitWidth + 20
                                height: label.implicitHeight + 2
                                color: press.containsMouse ? Theme.accent : "transparent"
                                border.color: index ? Theme.line2 : Theme.accent
                                RiceText { id: label; anchors.centerIn: parent; text: parent.modelData.text; font.pixelSize: Theme.small
                                           color: press.containsMouse ? Theme.bg : parent.index ? Theme.dim : Theme.accent }
                                MouseArea { id: press; anchors.fill: parent; hoverEnabled: true
                                            onClicked: { const k = toast.modelData.key; parent.modelData.invoke(); root.drop(k, false); } }
                            }
                        }
                    }
                }
                Rectangle {
                    visible: !toast.modelData.critical
                    anchors.bottom: parent.bottom
                    height: 2
                    color: Theme.accent
                    opacity: 0.6
                    width: parent.width * toast.life
                }
            }
        }
    }
}
