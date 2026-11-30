// toast.qml — o aviso de comando terminado do terminal (config/fish/conf.d/lw-notify.fish).
// Uma linha monoespaçada, sem ícone, no canto superior direito logo abaixo da Waybar:
// "✓ sleep 11 · 11 s". Cada aviso é um processo curto do Quickshell (qs -n -p gui/toast.qml)
// que recebe tudo por ambiente e se fecha sozinho; não tem lógica nem ação além de fechar.
//
//   LW_TOAST_TEXT   o texto (sem a marca)
//   LW_TOAST_KIND   "ok" (✓, some em 5 s) ou "erro" (✗, fica até o clique)
//   LW_TOAST_SLOT   0, 1, 2…: a posição na pilha, para avisos ao mesmo tempo não se cobrirem
//
// Cores, fonte e tempo vêm do Theme.qml (paleta do wallpaper); um clique fecha.
import QtQuick
import Quickshell
import Quickshell.Wayland
import qs

ShellRoot {
    id: root

    readonly property string message: Quickshell.env("LW_TOAST_TEXT") || ""
    readonly property bool failed: Quickshell.env("LW_TOAST_KIND") === "erro"
    readonly property int slot: parseInt(Quickshell.env("LW_TOAST_SLOT") || "0") || 0
    readonly property int top: 8           // abaixo da Waybar (a camada já desconta a faixa dela)
    readonly property int side: 12
    readonly property int tall: 30
    readonly property int maxWidth: 420
    readonly property int padX: 12
    readonly property int markGap: 8

    PanelWindow {
        id: toast
        visible: root.message !== ""
        anchors.top: true
        anchors.right: true
        margins.top: root.top + root.slot * (root.tall + 6)
        margins.right: root.side
        exclusiveZone: 0
        color: "transparent"
        WlrLayershell.namespace: "lw-toast"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        implicitHeight: root.tall
        implicitWidth: Math.min(root.padX * 2 + mark.implicitWidth + root.markGap + Math.ceil(measure.advanceWidth) + 2, root.maxWidth)

        TextMetrics {
            id: measure
            font.family: Theme.barFont
            font.pixelSize: Theme.fontSize
            text: root.message
        }

        Rectangle {
            anchors.fill: parent
            radius: 6
            color: Theme.toastBg
            border.width: 1
            border.color: root.failed ? Theme.red : Theme.toastLine

            Text {
                id: mark
                x: root.padX
                anchors.verticalCenter: parent.verticalCenter
                text: root.failed ? "✗" : "✓"
                color: root.failed ? Theme.red : Theme.accent
                font.family: Theme.barFont
                font.pixelSize: Theme.fontSize
                font.bold: true
            }

            Text {
                id: body
                anchors.left: mark.right
                anchors.leftMargin: root.markGap
                anchors.right: parent.right
                anchors.rightMargin: root.padX
                anchors.verticalCenter: parent.verticalCenter
                text: root.message
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: Theme.fg
                font.family: Theme.barFont
                font.pixelSize: Theme.fontSize
            }

            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: Qt.quit()
            }
        }
    }

    // Sem texto não há o que mostrar; o ✓ some sozinho, o ✗ espera o clique.
    Timer {
        running: true
        interval: root.message === "" ? 0 : Theme.toastTime
        onTriggered: if (root.message === "" || !root.failed) Qt.quit()
    }
}
