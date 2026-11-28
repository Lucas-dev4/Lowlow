// Layer.qml — a camada do Wayland (PanelWindow) de um menu ou dos toasts. Só é carregada no Wayland,
// por caminho (Surface.qml): sem compositor (offscreen, nos testes) o Quickshell não tem PanelWindow e
// recusa o arquivo inteiro, então este é o único que cita o tipo.
import QtQuick
import Quickshell
import Quickshell.Wayland

PanelWindow {
    id: root

    property Item content
    // true: a tela toda (véu e teclado só dele); false: o canto dos toasts, sem teclado.
    property bool menu: true
    property bool shown: false

    visible: shown
    color: "transparent"
    anchors { top: true; right: true; left: menu; bottom: menu }
    margins { top: menu ? 0 : 34; right: menu ? 0 : 12 }
    implicitWidth: content ? content.implicitWidth : 1
    implicitHeight: content ? Math.max(1, content.implicitHeight) : 1
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: menu ? "lw-menus" : "lw-toasts"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: menu ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

    onContentChanged: if (content) content.parent = contentItem
}
