// SavesSheet.qml — SAVES (JOGOS, tecla b na ficha): as cópias do save de um jogo, por data e hora.
// Sem pasta confirmada, mostra as prováveis para escolher. Quem copia e restaura é o `lw game saves…`.
import QtQuick
import Quickshell.Io
import qs
import qs.components

Item {
    id: root

    property string gameId: ""
    readonly property var game: gameId ? Games.byId(gameId) : null
    readonly property bool shown: gameId !== "" && game !== null
    property Item keyTarget: null
    property int bottomInset: 0

    property var info: null                  // lw game saves: {dir, folder, keep, copies}
    property var candidates: []
    property bool finding: false             // escolhendo a pasta, no lugar da lista de cópias
    property string busy: ""                 // o que está rodando agora
    property string problem: ""
    property int cursor: 0
    property string armed: ""                // cópia à espera do segundo Enter
    property int asked: 0                    // só a resposta do último pedido vale
    readonly property var rows: finding ? candidates : info ? info.copies : []

    // Abre com as cópias do jogo; sem pasta ainda, já procura.
    function openGame(id) { gameId = id; info = null; candidates = []; finding = false; problem = ""; cursor = 0; armed = ""; refresh(); }
    // Fecha e volta para a ficha.
    function close() { gameId = ""; asked++; busy = ""; if (keyTarget) keyTarget.forceActiveFocus(); }
    // Um comando `lw game …` deste jogo; done(data) só se a tela ainda é a mesma.
    function call(label, args, done, reading) {
        if (busy) return;
        const mine = ++asked;
        busy = label;
        problem = "";
        armed = "";
        Games.run(["game"].concat(args), (ok, data, error) => {
            if (!ok && !reading) Games.failed(error);
            if (!root || mine !== root.asked) return;
            root.busy = "";
            if (!ok) { root.problem = error; return; }
            done(data);
        }, reading ? Theme.lw : undefined);
    }
    function refresh() { call("lendo…", ["saves", gameId], data => { info = data; if (!data.dir) find(); }, true); }
    // Procura as pastas prováveis.
    function find() { call("procurando a pasta do save…", ["saves-find", gameId], data => { candidates = data.candidates; finding = true; cursor = 0; }, true); }
    // Confirma a pasta (e já copia).
    function choose(dir) { call("copiando…", ["saves-set", gameId, dir], data => { info = data; finding = false; cursor = 0; Games.changed("save copiado: " + data.folder.split("/").pop() + " · " + data.copied); }); }
    function copyNow() {
        if (finding || !info || !info.dir) return;
        call("copiando…", ["saves-copy", gameId], data => { info = data; cursor = 0; Games.changed(data.copied ? "save copiado: " + data.copied : "o save não mudou desde a última cópia"); });
    }
    // Enter: escolhe a pasta, ou restaura no segundo toque.
    function act() {
        const row = rows[cursor];
        if (!row || busy) return;
        if (finding) { choose(row.dir); return; }
        if (armed !== row.name) { armed = row.name; return; }
        call("restaurando…", ["saves-restore", gameId, row.name], data => {
            info = data; cursor = 0;
            Games.changed("save restaurado: " + data.restored + (data.before ? " · o anterior ficou em " + data.before : ""));
        });
    }
    // Troca a pasta: mostra as sugestões de novo; na lista delas, abre o seletor.
    function changeFolder() { if (!finding) find(); else if (!pickFolder.running) pickFolder.running = true; }
    // Esc: desarma, volta das sugestões ou fecha.
    function back() {
        if (armed) armed = "";
        else if (finding && info && info.dir) { finding = false; cursor = 0; }
        else close();
    }
    function move(step) { armed = ""; cursor = Math.max(0, Math.min(rows.length - 1, cursor + step)); }
    // Teclas: ↑↓ escolhe, Enter restaura/confirma, c copia agora, p troca a pasta, Esc volta.
    function handleKey(event) {
        if (!shown) return false;
        if (event.key === Qt.Key_Escape) back();
        else if (event.key === Qt.Key_Up) move(-1);
        else if (event.key === Qt.Key_Down) move(1);
        else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) act();
        else if (event.text === "c") copyNow();
        else if (event.text === "p") changeFolder();
        return true;
    }
    function size(bytes) { return bytes >= 1048576 ? (bytes / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(bytes / 1024)) + " KB"; }

    Process {
        id: pickFolder
        command: ["zenity", "--file-selection", "--directory", "--title=LW — a pasta do save"]
        stdout: StdioCollector { onStreamFinished: { const dir = text.trim(); if (dir && root.shown) root.choose(dir); } }
    }

    visible: scrim.opacity > 0

    Rectangle {
        id: scrim
        anchors.fill: parent
        color: Qt.alpha(Theme.bg, 0.6)
        opacity: root.shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 300; easing.type: Theme.ease } }
        MouseArea { anchors.fill: parent; onClicked: root.close() }
    }

    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(parent.width - 40, 760)
        height: body.implicitHeight + 46
        y: root.shown ? parent.height - height - root.bottomInset : parent.height + 10
        Behavior on y { NumberAnimation { duration: Theme.motion ? 400 : 0; easing.type: Theme.ease } }
        color: Theme.sheet
        border.width: 1
        border.color: Theme.line2
        MouseArea { anchors.fill: parent }

        Rectangle { anchors.horizontalCenter: parent.horizontalCenter; y: 10; width: 40; height: 4; color: Theme.line2 }

        Column {
            id: body
            x: 20
            y: 26
            width: parent.width - 40
            spacing: 12

            RiceText { width: parent.width; elide: Text.ElideRight; text: "SAVES · " + (root.game ? root.game.title : ""); font.pixelSize: 18; font.weight: Font.ExtraBold }
            RiceText {
                width: parent.width
                wrapMode: Text.Wrap
                color: Theme.dim
                text: root.finding ? "Qual destas é a pasta do save? Ela é copiada sempre que o jogo fechar."
                    : root.info && root.info.dir ? "save: " + Games.shown(root.info.dir) + "\ncópias: " + Games.shown(root.info.folder) + " · as " + root.info.keep + " últimas ficam" : ""
                visible: text !== ""
            }

            // ---- cópias ou sugestões ----
            Rectangle {
                width: parent.width
                height: Math.min(6, Math.max(1, root.rows.length)) * 30 + 2
                color: "transparent"
                border.width: 1
                border.color: Theme.line
                clip: true
                ListView {
                    id: list
                    anchors.fill: parent
                    anchors.margins: 1
                    boundsBehavior: Flickable.StopAtBounds
                    model: root.rows
                    currentIndex: root.cursor
                    onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
                    delegate: Rectangle {
                        id: row
                        required property var modelData
                        required property int index
                        readonly property bool current: index === root.cursor
                        readonly property bool confirm: !root.finding && root.armed === modelData.name
                        width: list.width
                        height: 30
                        color: current ? Theme.accentA : "transparent"
                        RiceText {
                            x: 10
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - side.width - 30
                            elide: Text.ElideMiddle
                            text: root.finding ? Games.shown(row.modelData.dir) : row.modelData.name
                            color: row.current ? Theme.accent : Theme.fg
                        }
                        RiceText {
                            id: side
                            anchors.right: parent.right
                            anchors.rightMargin: 10
                            anchors.verticalCenter: parent.verticalCenter
                            text: root.finding ? "mudou em " + Qt.formatDateTime(new Date(row.modelData.changed * 1000), "dd/MM/yy")
                                : row.confirm ? "voltar o save para esta? ⏎ confirma" : row.modelData.why + " · " + root.size(row.modelData.bytes)
                            color: row.confirm ? Theme.yel : Theme.faint
                            font.pixelSize: Theme.small
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: { if (root.cursor !== row.index) { root.armed = ""; root.cursor = row.index; } else root.act(); }
                        }
                    }
                }
                RiceText {
                    anchors.centerIn: parent
                    visible: root.rows.length === 0
                    text: root.busy || (root.finding ? "não achei: escolha a pasta (p)" : "nenhuma cópia ainda")
                    color: Theme.faint
                }
            }
            RiceText { visible: root.problem !== ""; width: parent.width; wrapMode: Text.Wrap; text: "[ !! ] " + root.problem; color: Theme.yel }

            Row {
                spacing: 10
                AccentButton { enabledState: !root.busy && root.rows.length > 0; label: root.finding ? "É ESTA  ⏎" : root.armed ? "CONFIRMAR  ⏎" : "RESTAURAR  ⏎"; onClicked: root.act() }
                AccentButton { visible: !root.finding; ghost: true; enabledState: !root.busy; label: "COPIAR AGORA (c)"; onClicked: root.copyNow() }
                AccentButton { ghost: true; enabledState: !root.busy; label: root.finding ? "OUTRA PASTA… (p)" : "TROCAR PASTA (p)"; onClicked: root.changeFolder() }
                RiceText { anchors.verticalCenter: parent.verticalCenter; visible: root.busy !== "" && root.rows.length > 0; text: root.busy; color: Theme.accent }
            }
        }
    }
}
