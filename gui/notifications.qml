// notifications.qml — o servidor de notificações do LW (escolha "lw" no lw setup; lógica em
// extras/notifications.py). Fica rodando (qs -n -d -p gui/notifications.qml, iniciado pelo
// "lw notifications apply"), segura o org.freedesktop.Notifications e desenha os toasts no
// canto superior direito, logo abaixo da Waybar, numa pilha só:
//
//   sem corpo  → uma linha:  "✓ sleep 11 · 11 s"  (marca ✓/✗ do terminal, ! crítico, ▸ o resto)
//   com corpo  → cartão:     "[app]  hora" / título / corpo (só <b> e <i>) / barra de tempo
//
// Não decide nada: cada notificação passa por "lw notifications receive", que diz se mostra
// (silenciados, não perturbe), limpa o corpo e grava o histórico. Tempo: expire_timeout do app
// (-1 = Theme.toastTime, 0 = nunca); crítico sem tempo próprio fica até o clique. replaces_id
// atualiza o mesmo toast e recomeça o tempo. Clique: ação padrão do app (ou fecha); direito: fecha.
import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Services.Notifications
import qs
import qs.components

ShellRoot {
    id: root

    // [{note, info, born}]: a pilha, de cima para baixo.
    property var toasts: []
    property real now: Date.now()
    readonly property int lineMax: 420
    readonly property int cardWidth: 340
    readonly property int pad: 12
    readonly property int blocks: 16

    function index(note) {
        return toasts.findIndex(t => t.note === note);
    }

    function remove(note) {
        toasts = toasts.filter(t => t.note !== note);
    }

    // Põe (ou troca, se for um replaces_id) o toast da notificação, com o tempo recomeçando.
    function place(note, info) {
        const entry = {note: note, info: info, born: Date.now()};
        const at = index(note);
        toasts = at < 0 ? toasts.concat([entry]) : toasts.map((t, i) => i === at ? entry : t);
    }

    // Quanto o toast fica: ms, ou 0 para nunca sumir sozinho.
    function lifetime(note, info) {
        const asked = note.expireTimeout;
        if (asked > 0)
            return asked;
        if (asked === 0 || info.critical)
            return 0;
        return Theme.toastTime;
    }

    function ask(note, replaced) {
        const call = asker.createObject(root, {note: note, replaced: replaced});
        call.call(["notifications", "receive", JSON.stringify({
            app: note.appName, summary: note.summary, body: note.body, urgency: note.urgency
        })].concat(replaced ? ["--replaced"] : []).concat(["--json"]));
    }

    function activate(note) {
        const main = note.actions.find(a => a.identifier === "default");
        if (main)
            main.invoke();
        else
            note.dismiss();
        remove(note);
    }

    function close(note) {
        note.dismiss();
        remove(note);
    }

    NotificationServer {
        bodySupported: true
        bodyMarkupSupported: true
        actionsSupported: true
        onNotification: note => {
            note.tracked = true;
            note.closed.connect(() => root.remove(note));
            // replaces_id: o Quickshell atualiza este mesmo objeto; o toast acompanha.
            note.summaryChanged.connect(() => root.ask(note, true));
            note.bodyChanged.connect(() => root.ask(note, true));
            root.ask(note, false);
        }
    }

    Component {
        id: asker
        RiceCommand {
            property var note
            property bool replaced
            program: Theme.lw
            onSucceeded: data => {
                if (data.show)
                    root.place(note, data);
                else if (!replaced)
                    note.dismiss();
                destroy();
            }
            // Sem o lw, mostra pelo menos o título (o corpo não passou pela limpeza).
            onFailed: message => {
                console.warn("notifications: lw falhou:", message);
                root.place(note, {mark: "", title: note.summary, body: "", critical: note.urgency === 2,
                                  app: note.appName});
                destroy();
            }
        }
    }

    // Um relógio só para todos: tira os vencidos e anda as barras.
    Timer {
        running: root.toasts.length > 0
        repeat: true
        interval: 200
        onTriggered: {
            root.now = Date.now();
            for (const t of root.toasts) {
                const life = root.lifetime(t.note, t.info);
                if (life > 0 && root.now - t.born >= life) {
                    t.note.expire();
                    root.remove(t.note);
                }
            }
        }
    }

    PanelWindow {
        visible: root.toasts.length > 0
        anchors.top: true
        anchors.right: true
        margins.top: 8              // abaixo da Waybar (a camada já desconta a faixa dela)
        margins.right: 12
        exclusiveZone: 0
        color: "transparent"
        WlrLayershell.namespace: "lw-notifications"
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        implicitWidth: root.lineMax
        implicitHeight: Math.max(1, stack.implicitHeight)
        // Só os toasts pegam clique; o vão em volta deixa passar para a janela de baixo.
        mask: Region { item: stack }

        Column {
            id: stack
            anchors.right: parent.right
            spacing: 6

            Repeater {
                model: root.toasts

                Rectangle {
                    id: toast
                    required property var modelData
                    readonly property var note: modelData.note
                    readonly property var info: modelData.info
                    readonly property bool line: info.body === ""
                    readonly property int life: root.lifetime(note, info)
                    readonly property real remaining: life > 0 ? Math.max(0, life - (root.now - modelData.born)) : 0
                    readonly property string mark: info.mark || (info.critical ? "!" : "▸")
                    readonly property color markColor: info.mark === "✓" ? Theme.accent
                        : info.mark === "✗" || info.critical ? Theme.red : Theme.accent

                    anchors.right: parent.right
                    width: line ? Math.min(root.lineMax, root.pad * 2 + markText.implicitWidth + 8 + Math.ceil(measure.advanceWidth) + 2)
                                : root.cardWidth
                    height: line ? 30 : card.implicitHeight + root.pad * 2 - 4
                    radius: 6
                    color: Theme.toastBg
                    border.width: 1
                    border.color: info.critical || info.mark === "✗" ? Theme.red : Theme.toastLine

                    TextMetrics {
                        id: measure
                        font.family: Theme.barFont
                        font.pixelSize: Theme.fontSize
                        text: toast.info.title
                    }

                    // Uma linha: marca + título.
                    Row {
                        visible: toast.line
                        x: root.pad
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 8
                        Text {
                            id: markText
                            text: toast.mark
                            color: toast.markColor
                            font.family: Theme.barFont
                            font.pixelSize: Theme.fontSize
                            font.bold: true
                        }
                        Text {
                            width: toast.width - root.pad * 2 - markText.implicitWidth - 8
                            text: toast.info.title
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            color: Theme.fg
                            font.family: Theme.barFont
                            font.pixelSize: Theme.fontSize
                        }
                    }

                    // Cartão: [app] e hora / título / corpo / barra de tempo.
                    Column {
                        id: card
                        visible: !toast.line
                        x: root.pad
                        y: root.pad - 2
                        width: toast.width - root.pad * 2
                        spacing: 2

                        Item {
                            width: parent.width
                            height: head.implicitHeight
                            Text {
                                id: head
                                width: parent.width - clock.implicitWidth - 8
                                text: toast.info.critical ? "[!] " + toast.info.app : "[" + toast.info.app + "]"
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                color: toast.info.critical ? Theme.red : Theme.accent
                                font.family: Theme.barFont
                                font.pixelSize: Theme.small + 1
                            }
                            Text {
                                id: clock
                                anchors.right: parent.right
                                text: Qt.formatTime(new Date(toast.modelData.born), "HH:mm")
                                color: Theme.dim
                                font.family: Theme.barFont
                                font.pixelSize: Theme.small + 1
                            }
                        }
                        Text {
                            width: parent.width
                            text: toast.info.title
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            color: Theme.fg
                            font.family: Theme.barFont
                            font.pixelSize: Theme.fontSize
                            font.bold: true
                        }
                        Text {
                            width: parent.width
                            text: toast.info.body
                            textFormat: Text.StyledText
                            wrapMode: Text.Wrap
                            maximumLineCount: 3
                            elide: Text.ElideRight
                            color: Theme.dim
                            font.family: Theme.barFont
                            font.pixelSize: Theme.small + 1
                        }
                        Row {
                            visible: toast.life > 0
                            spacing: 6
                            topPadding: 2
                            Text {
                                readonly property int full: Math.ceil(toast.remaining / toast.life * root.blocks)
                                text: "<font color='" + Theme.accent + "'>" + "█".repeat(full) + "</font>"
                                    + "<font color='" + Theme.line2 + "'>" + "█".repeat(root.blocks - full) + "</font>"
                                textFormat: Text.StyledText
                                font.family: Theme.barFont
                                font.pixelSize: Theme.small
                            }
                            Text {
                                text: Math.ceil(toast.remaining / 1000) + "s"
                                color: Theme.dim
                                font.family: Theme.barFont
                                font.pixelSize: Theme.small
                            }
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        cursorShape: Qt.PointingHandCursor
                        onClicked: mouse => mouse.button === Qt.RightButton ? root.close(toast.note) : root.activate(toast.note)
                    }
                }
            }
        }
    }
}
