// Surface.qml — onde um conteúdo dos menus aparece: a camada do Wayland (Layer.qml) ou, sem compositor
// (QT_QPA_PLATFORM=offscreen, os testes), uma janela comum do mesmo tamanho.
import QtQuick
import Quickshell

Scope {
    id: root

    property Item content
    property bool menu: true
    property bool shown: false
    readonly property bool plain: Quickshell.env("QT_QPA_PLATFORM") === "offscreen"

    Loader {
        active: !root.plain
        source: active ? "Layer.qml" : ""
        onLoaded: { item.menu = root.menu; item.content = root.content; item.shown = Qt.binding(() => root.shown); }
    }
    Loader {
        active: root.plain
        sourceComponent: FloatingWindow {
            visible: root.shown
            color: "transparent"
            implicitWidth: root.menu ? 1280 : 380
            implicitHeight: root.menu ? 760 : 600
            Component.onCompleted: root.content.parent = contentItem
        }
    }
}
