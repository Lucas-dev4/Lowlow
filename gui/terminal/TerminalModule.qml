import QtQuick
import qs
import qs.components

// TerminalModule.qml — o gancho de TERMINAL: bloco KITTY na barra lateral (o que a tela mostra agora),
// as dicas do rodapé e o "tab" do IPC, que os prints usam para abrir uma aba.
LwModule {
    id: root

    property Item screen: null
    readonly property var info: screen ? screen.info : ({})
    // Valor de uma chave no estado que a tela recebeu.
    function valueOf(key) {
        for (const t of (info.tabs || []))
            for (const c of t.controls)
                if (c.key === key) return c.value;
        return "—";
    }

    summary: "kitty · hyprland"
    context: info.kitty_remote ? "kitty @ " + info.kitty_remote : "kitty @ —"
    idleText: (info.live || []).length ? (info.live.length + (info.live.length === 1 ? " mudança ao vivo" : " mudanças ao vivo") + " · w grava · u desfaz") : "w grava · u desfaz"
    hints: [["[ ]", "aba"], ["j/k", "item"], ["h/l", "valor"], ["w", "gravar"], ["u", "desfazer"]]

    function screenLoaded(item) { screen = item; }
    function exited() { screen = null; }
    function state() { return screen ? { terminalTab: screen.tab } : ({}); }
    function act(op, arg) {
        if (op !== "terminalTab" || !screen) return false;
        screen.goTab(parseInt(arg));
        return true;
    }

    sidebar: Component {
        Column {
            spacing: 4
            RiceText { text: "KITTY"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5; bottomPadding: 2 }
            Repeater {
                model: [["fonte", "kitty.font"], ["tamanho", "kitty.size"], ["opacidade", "kitty.opacity"], ["cores", "colors.scheme"]]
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
                        text: String(root.valueOf(modelData[1])).replace(" Nerd Font Mono", " NF")
                    }
                }
            }
            RiceText {
                width: parent.width
                topPadding: 6
                wrapMode: Text.Wrap
                color: Theme.faint
                font.pixelSize: Theme.small
                text: "kitty @ aplica nas janelas abertas; w grava em ~/.config/lw/terminal."
            }
        }
    }
}
