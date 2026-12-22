// PickSheet.qml — "Escolhe pra mim" (JOGOS, tecla e): pergunta quanto tempo há e mostra um jogo e o motivo.
// Quem sorteia é o `lw game pick`; aqui só se escolhe o tempo, joga ou pede outro.
import QtQuick
import qs
import qs.components
import qs.arcade

Item {
    id: root

    property bool shown: false
    property Item keyTarget: null
    property int bottomInset: 0
    signal launch(string id)

    readonly property var times: [["short", "até 1 hora"], ["evening", "uma noite"], ["any", "sem pressa"]]
    property int time: 1                     // o último tempo escolhido fica para a próxima
    property var result: null                // {id, title, why, …}; null: ainda na pergunta
    property var seen: []                    // os que já saíram desde que abriu
    property string problem: ""
    property int asked: 0                    // só a resposta do último pedido vale
    readonly property var game: result ? Games.byId(result.id) : null

    // Abre na pergunta.
    function openSheet() { shown = true; result = null; seen = []; problem = ""; asked++; }
    // Fecha e devolve o foco à tela.
    function close() { shown = false; asked++; if (keyTarget) keyTarget.forceActiveFocus(); }
    // Sorteia um jogo para o tempo escolhido, sem os que já saíram.
    function draw() {
        const mine = ++asked;
        const skip = seen.length ? ["--not"].concat(seen) : [];
        Games.run(["game", "pick", "--time", times[time][0]].concat(skip), (ok, data, error) => {
            if (!root || mine !== root.asked) return;
            root.problem = ok ? "" : error;
            root.result = ok ? data : null;
            if (ok) root.seen = (data.again ? [] : root.seen).concat([data.id]);
        }, Theme.lw);
    }
    // Muda o tempo e volta à pergunta: só Enter (ou A) sorteia. Os que já saíram continuam fora.
    function setTime(index) {
        const next = Math.max(0, Math.min(times.length - 1, index));
        if (next === time) return;
        time = next;
        result = null;
        problem = "";
        asked++;
    }
    // Enter: sorteia (na pergunta) ou joga.
    function act() { if (result) { const id = result.id; close(); launch(id); } else draw(); }
    // Teclas: ←→ tempo, Enter sorteia/joga, e outro, Esc fecha.
    function handleKey(event) {
        if (!shown) return false;
        if (event.key === Qt.Key_Escape) close();
        else if (event.key === Qt.Key_Left) setTime(time - 1);
        else if (event.key === Qt.Key_Right) setTime(time + 1);
        else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) act();
        else if (event.text === "e" && result) draw();
        return true;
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
        width: Math.min(parent.width - 40, 660)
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
            spacing: 16

            RiceText { text: "ESCOLHE PRA MIM"; font.pixelSize: 18; font.weight: Font.ExtraBold }
            Row {
                spacing: 6
                RiceText { anchors.verticalCenter: parent.verticalCenter; rightPadding: 8; text: "quanto tempo você tem?"; color: Theme.dim }
                Repeater {
                    model: root.times
                    Chip {
                        required property var modelData
                        required property int index
                        label: modelData[1]
                        on: root.time === index
                        onClicked: root.setTime(index)
                    }
                }
            }

            // ---- o escolhido ----
            Row {
                visible: !!root.result
                width: parent.width
                spacing: 16
                GameCover { id: cover; width: 120; height: 160; game: root.game; showTitle: false }
                Column {
                    width: parent.width - cover.width - 16
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 6
                    RiceText { width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; text: root.result ? root.result.title : ""; font.pixelSize: 20; font.weight: Font.ExtraBold; bottomPadding: 6 }
                    Repeater {
                        model: root.result ? root.result.why : []
                        RiceText { required property string modelData; width: parent.width; wrapMode: Text.Wrap; text: "· " + modelData; color: Theme.dim }
                    }
                }
            }
            RiceText { visible: root.problem !== ""; width: parent.width; wrapMode: Text.Wrap; text: "[ -- ] " + root.problem; color: Theme.yel }

            Row {
                spacing: 10
                AccentButton { label: root.result ? "▶ JOGAR  ⏎" : "ESCOLHER  ⏎"; onClicked: root.act() }
                AccentButton { visible: !!root.result; ghost: true; label: "OUTRO (e)"; onClicked: root.draw() }
            }
        }
    }
}
