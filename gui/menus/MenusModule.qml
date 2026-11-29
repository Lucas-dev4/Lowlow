import QtQuick
import qs
import qs.components

// MenusModule.qml — o gancho de MENUS na janela do LW: o bloco MENUS da barra lateral (o processo dos menus
// está no ar? quem é o servidor de notificações? quantas funções do Noctalia já têm substituto?), as dicas do rodapé e o "menusRead" do IPC dos testes.
// Os menus em si não moram aqui: são o processo gui/menus.qml ("lw menu run").
LwModule {
    id: root

    property Item screen: null
    readonly property var info: screen ? screen.info : null
    readonly property var funcs: screen ? screen.funcs : null

    summary: "lançador · painel · notificações"
    context: !info ? "—" : info.running ? "menus no ar" : "menus parados"
    idleText: "[ s ] liga os menus · [ l ] lançador · [ p ] painel · [ n ] central"
    hints: [["s", "liga"], ["x", "para"], ["l", "lançador"], ["p", "painel"], ["n", "central"], ["r", "relê"]]

    function screenLoaded(item) { screen = item; }
    function exited() { screen = null; }
    function state() { return info ? { menusRunning: info.running, menusOwner: info.owner ? info.owner.program : "",
                                             menusFuncs: funcs ? funcs.prontas + "/" + funcs.total : "" } : {}; }

    sidebar: Component {
        Column {
            spacing: 4
            RiceText { text: "MENUS"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5; bottomPadding: 2 }
            Repeater {
                model: [["processo", !root.info ? "—" : root.info.running ? "on" : "off"],
                        ["notificações", !root.info ? "—" : root.info.owner ? root.info.owner.program : "ninguém"],
                        ["sem noctalia", !root.funcs ? "—" : root.funcs.prontas + "/" + root.funcs.total]]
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
                        color: modelData[1] === "on" ? Theme.ok : Theme.fg
                    }
                }
            }
        }
    }
}
