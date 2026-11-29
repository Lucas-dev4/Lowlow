import QtQuick
import qs
import qs.components

// SendModule.qml — o gancho de ENVIAR: o bloco ENVIAR da barra lateral (o que a tela leu por último)
// as dicas do rodapé e o "sendFiles" do IPC, que os prints usam para mostrar um envio.
LwModule {
    id: root

    property Item screen: null
    readonly property var dests: screen ? screen.dests : []

    summary: "pasta · celular · servidor"
    context: screen && screen.busy ? screen.going + " enviando" : "—"
    idleText: "[ ⏎ ] escolher arquivos · ou arraste para a janela"
    hints: [["j/k", "destino"], ["⏎", "arquivos"], ["x", "para"], ["e", "receber"], ["r", "relê"]]

    function screenLoaded(item) { screen = item; }
    function exited() { screen = null; }
    // IPC dos prints: "sendFiles" "N:arquivo,arquivo" manda os arquivos para o destino N.
    function act(op, arg) {
        if (op !== "sendFiles" || !screen) return false;
        const cut = arg.indexOf(":");
        screen.sel = parseInt(arg.slice(0, cut));
        screen.send(arg.slice(cut + 1).split(","));
        return true;
    }

    sidebar: Component {
        Column {
            spacing: 4
            RiceText { text: "ENVIAR"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5; bottomPadding: 2 }
            Repeater {
                model: [["destinos", root.screen ? root.dests.filter(d => d.ready).length + "/" + root.dests.length : "—"],
                        ["enviando", root.screen && root.screen.going ? String(root.screen.going) : "—"],
                        ["receber", !root.screen ? "—" : root.screen.info.receive.ready ? "ligado" : "desligado"]]
                Item {
                    required property var modelData
                    width: parent.width
                    height: label.implicitHeight
                    RiceText { id: label; text: modelData[0]; color: Theme.dim }
                    RiceText {
                        anchors.right: parent.right
                        width: parent.width - label.implicitWidth - 8
                        horizontalAlignment: Text.AlignRight
                        elide: Text.ElideLeft
                        text: modelData[1]
                        color: modelData[1] === "ligado" ? Theme.ok : Theme.fg
                    }
                }
            }
        }
    }
}
