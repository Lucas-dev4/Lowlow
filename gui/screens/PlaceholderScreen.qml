// PlaceholderScreen.qml — tela vazia usada enquanto uma tela ainda não existe.
import QtQuick
import qs
import qs.components

Item {
    id: root
    property string title: ""

    Column {
        anchors.centerIn: parent
        spacing: 8
        RiceText {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.title
            color: Theme.accent
            font.bold: true
        }
        RiceText {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Ainda não está na GUI. Use a TUI: lw"
            color: Theme.muted
        }
    }
}
