import QtQuick
import qs
import qs.components

// DevicesModule.qml — o gancho de DISPOSITIVOS: o bloco HARDWARE da barra lateral (o que a tela leu por
// último), as dicas do rodapé e o "devicesTab" do IPC, que os prints usam para abrir uma aba.
LwModule {
    id: root

    property Item screen: null
    readonly property var devs: screen ? screen.devs.devices : []
    readonly property var printer: devs.find(d => d.kind === "impressora") || null
    // O teste mais recente entre todos os de HARDWARE.
    readonly property var lastTest: {
        let best = null;
        for (const i of (screen ? screen.hw.items : []))
            if (i.test && i.test.last && (!best || i.test.last.at > best.at)) best = Object.assign({ name: i.name }, i.test.last);
        return best;
    }

    summary: "impressora · áudio · bluetooth"
    context: screen && screen.busy ? screen.busy : "—"
    idleText: "[ ] aba · ⏎ faz a ação"
    hints: [["[ ]", "aba"], ["j/k", "item"], ["h/l", "ação"], ["⏎", "faz"], ["r", "relê"], ["b", "btop (HARDWARE)"]]

    function screenLoaded(item) { screen = item; }
    function exited() { screen = null; }
    function state() { return screen ? { devicesTab: screen.tab } : ({}); }
    function act(op, arg) {
        if (op !== "devicesTab" || !screen) return false;
        screen.goTab(parseInt(arg));
        return true;
    }

    sidebar: Component {
        Column {
            spacing: 4
            RiceText { text: "HARDWARE"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5; bottomPadding: 2 }
            Repeater {
                model: [["dispositivos", root.screen ? String(root.devs.length) : "—"],
                        ["bluetooth", !root.screen || !root.screen.bt.adapter.found ? "—"
                                      : root.screen.bt.adapter.powered ? "ligado · " + root.screen.bt.devices.filter(d => d.connected).length : "desligado"],
                        ["cpu", root.screen && root.screen.liveText("cpu") ? root.screen.liveText("cpu") : "—"],
                        ["alertas", root.screen ? (root.screen.alerts.length ? String(root.screen.alerts.length) : "nenhum") : "—"],
                        ["impressora", root.printer ? root.printer.state : "—"],
                        ["último teste", root.lastTest ? root.lastTest.name + " " + root.lastTest.value : "—"]]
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
                        color: modelData[0] === "alertas" && modelData[1] !== "nenhum" && modelData[1] !== "—" ? Theme.red
                               : modelData[1].indexOf("ligado") === 0 ? Theme.ok : Theme.fg
                    }
                }
            }
        }
    }
}
