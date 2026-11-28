// menus.qml — a raiz do processo dos menus (módulo MENUS), um Quickshell separado da janela do LW:
// o lançador, o painel rápido, a central e os toasts. Aberto por "lw menu run" (qs -p gui/menus.qml);
// os atalhos chamam "lw menu launcher|panel|center", que chegam aqui pelo IPC "menus".
// Fica em gui/ e não em gui/menus/ porque o Quickshell só resolve qs.* (Theme, components) a partir da
// pasta da raiz. O servidor de notificações só nasce com LW_MENUS_NOTIFY=1 (o lw viu o nome livre).
import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.components
import qs.menus

ShellRoot {
    id: root

    readonly property bool notify: Quickshell.env("LW_MENUS_NOTIFY") === "1"
    readonly property bool hasLauncher: Quickshell.env("LW_MENUS_LAUNCHER") !== "0"
    readonly property bool hasPanel: Quickshell.env("LW_MENUS_PANEL") !== "0"
    // O menu aberto: "launcher", "panel", "center" ou "".
    property string open: ""
    // Só nos prints (scripts/prints.py): um fundo no lugar da área de trabalho.
    readonly property bool backdrop: Quickshell.env("LW_MENUS_BACKDROP") === "1"

    function toggle(part) {
        if (part === "launcher" && !hasLauncher || part === "panel" && !hasPanel) return "off";
        open = open === part ? "" : part;
        if (open === "panel") { panel.sel = 0; panel.load(); }
        if (open === "center") { toasts.clear(); center.load(); }
        if (open) stage.forceActiveFocus();
        if (open === "launcher") launcher.reset();
        return open || "closed";
    }
    function say(text) { if (open !== "center") toasts.say(text); }

    // A tela toda, quando um menu está aberto: o véu (clique fora fecha) e o menu.
    Item {
        id: stage
        implicitWidth: 1280
        implicitHeight: 760
        anchors.fill: parent
        focus: true
        Keys.onPressed: event => {
            const used = root.open === "panel" ? panel.key(event) : root.open === "center" ? center.key(event)
                       : event.key === Qt.Key_Escape ? (root.open = "", true) : false;
            if (used) event.accepted = true;
        }
        Rectangle {
            visible: root.backdrop
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.darker(Theme.accent, 2.6) }
                GradientStop { position: 0.7; color: Theme.bg }
            }
        }
        Rectangle {
            anchors.fill: parent
            color: Qt.rgba(0.03, 0.027, 0.024, root.open === "center" ? 0 : 0.55)
            MouseArea { anchors.fill: parent; onClicked: root.open = "" }
        }
        Launcher {
            id: launcher
            visible: root.open === "launcher"
            anchors.horizontalCenter: parent.horizontalCenter
            y: 120
            onClose: root.open = ""
            onDone: message => root.say(message)
        }
        QuickPanel {
            id: panel
            visible: root.open === "panel"
            anchors { right: parent.right; rightMargin: 12; top: parent.top; topMargin: 34 }
            onClose: root.open = ""
            onDone: message => root.say(message)
        }
        Center {
            id: center
            visible: root.open === "center"
            anchors { right: parent.right; rightMargin: 12; top: parent.top; topMargin: 34; bottom: parent.bottom; bottomMargin: 50 }
            onClose: root.open = ""
            onDone: message => root.say(message)
        }
    }
    Surface { menu: true; shown: root.open !== ""; content: stage }

    // As cores do terminal, como a janela do LW faz (shell.qml): sem isso os menus ficam com a cor da paleta.
    RiceCommand {
        onSucceeded: data => Theme.terminal = data.terminal
        Component.onCompleted: call(["status", "--json"])
    }

    Toasts { id: toasts }
    Surface { menu: false; shown: toasts.list.length > 0 && root.open !== "center"; content: toasts }

    Loader {
        active: root.notify
        sourceComponent: Notifier {
            onArrived: (n, entry) => {
                if (root.open === "center") center.load();
                else toasts.push(n, entry);
            }
        }
    }

    IpcHandler {
        target: "menus"
        function ping(): string { return "pong"; }
        function toggle(part: string): string { return root.toggle(part); }
        function quit(): void { Qt.quit(); }
        function shot(path: string): void { stage.grabToImage(result => result.saveToFile(path)); }
        // Para os testes e os prints.
        function state(): string {
            return JSON.stringify({ open: root.open, notify: root.notify,
                                    launcher: { query: launcher.query, mode: launcher.result.mode, sel: launcher.sel,
                                                items: launcher.items.map(i => [i.group, i.title]) },
                                    panel: { loaded: !!panel.info, sel: panel.sel,
                                             toggles: panel.toggles.map(t => [t.id, t.on, t.ready]) },
                                    center: center.info,
                                    toasts: toasts.list.map(t => ({ app: t.app, summary: t.summary, critical: t.critical,
                                                                    actions: t.notification ? t.notification.actions.map(a => a.text) : [] })) });
        }
        // type TEXTO, down, up, enter, flip N, dismiss N, act N (primeira ação do toast N).
        function act(op: string, arg: string): string {
            if (op === "type") launcher.write(arg);
            else if (op === "down") launcher.move(1);
            else if (op === "up") launcher.move(-1);
            else if (op === "enter") launcher.go(arg || "default");
            else if (op === "flip") panel.flip(parseInt(arg));
            else if (op === "dismiss") toasts.drop(toasts.list[parseInt(arg)].key, true);
            else if (op === "act") { const t = toasts.list[parseInt(arg)]; t.notification.actions[0].invoke(); toasts.drop(t.key, false); }
            else return "unknown";
            return "ok";
        }
    }
}
