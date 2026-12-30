import QtQuick
import Quickshell.Io
import qs
import qs.components

// GamesModule.qml — o gancho de JOGOS: a sessão na seção fechada, fontes e sessão na barra lateral,
// a ficha do jogo, INSTALAR e a tela de lançamento por cima da janela, o último scan no rodapé e as
// mensagens do que os jogos fazem. Também lê o controle (lw emu pad-nav) e o transforma nas ações
// das telas. Quem chama os comandos é o Games.qml.
LwModule {
    id: root

    // A tela aberta de JOGOS (null nas outras seções) e as fichas (a camada por cima da janela).
    property Item screenItem: null
    property Item sheets: null
    // O scan roda uma vez por janela, ao entrar em JOGOS.
    property bool scanned: false

    summary: Games.session ? "<font color='" + Theme.ok + "'>● " + elapsed(Games.sessionSeconds) + "</font> " + (Games.sessionGame ? Games.sessionGame.title : "") : ""
    context: Games.scanning ? "procurando…" : Games.lastScan ? "procura: " + Games.lastScan.total + " · " + Games.lastScan.new + " novos" : "—"
    bootStep: ({ label: "lendo o games.json: " + Games.games.length + " jogos", done: Games.loaded })

    // Uma sessão que ficou aberta volta ao abrir a janela, em qualquer seção.
    function started() { Games.recover(); }
    function entered() { if (!scanned) { scanned = true; Games.scan(true); } }
    // Sair de JOGOS fecha as fichas.
    function exited() { if (sheets) { sheets.sheet.close(); sheets.installSheet.close(); sheets.pickSheet.close(); sheets.savesSheet.close(); } }
    function screenLoaded(item) { screenItem = item; }

    // Fecha a ficha e inicia o jogo.
    function launchGame(id) { sheets.sheet.close(); Games.launch(id); }
    // Segundos → "m:ss" ou "h:mm:ss".
    function elapsed(t) {
        return (t >= 3600 ? Math.floor(t / 3600) + ":" + String(Math.floor(t % 3600 / 60)).padStart(2, "0") : Math.floor(t / 60)) + ":" + String(t % 60).padStart(2, "0");
    }

    // Com uma camada aberta, as teclas são dela: nada chega à tela de trás.
    readonly property Item openLayer: !sheets ? null : [sheets.launchScreen, sheets.savesSheet, sheets.pickSheet, sheets.installSheet, sheets.sheet].find(x => x.shown) || null
    function overlayKey(event) {
        padUsed = false;            // uma tecla de verdade: o rodapé volta às dicas do teclado
        const open = openLayer;
        if (!open) return false;
        open.handleKey(event);
        return true;
    }

    // ---- o controle no menu --------------------------------------------------------------
    // Só com JOGOS à vista e em foco, sem jogo aberto ou abrindo e fora do teste/mapeamento de
    // EMULADORES: jogar nunca mexe no menu atrás do jogo.
    readonly property bool padOn: active && !parked && Window.active && !Games.session
        && !(Games.launching && !Games.launching.error) && !(screenItem && screenItem.mode)
    property bool padUsed: false             // o último comando veio do controle
    property bool padShift: false            // Y apertado: no BACKLOG, leva o jogo junto
    property var padName: undefined          // undefined: ainda não se sabe; null: nenhum
    property var padBattery: null            // carga em %; null: o controle não informa
    property int padWarned: 100              // o menor nível já avisado: cada um avisa uma vez
    readonly property var layerHints: !openLayer ? null
        : openLayer === sheets.sheet ? [["A", "jogar"], ["X", "status"], ["Y", "favorito"], ["L1", "a dois"]].concat(sheets.sheet.hasSaves ? [["select", "saves"]] : [], [["B", "fechar"]])
        : openLayer === sheets.savesSheet ? [["↑↓", "escolher"], ["A", sheets.savesSheet.finding ? "é esta" : "restaurar"]].concat(sheets.savesSheet.finding ? [] : [["X", "copiar agora"], ["Y", "trocar pasta"]], [["B", "voltar"]])
        : openLayer === sheets.pickSheet ? [["←→", "tempo"], ["↑↓", "a dois"]].concat(sheets.pickSheet.result ? [["A", "jogar"], ["X", "outro"]] : [["A", "escolher"]], [["B", "fechar"]])
        : openLayer === sheets.installSheet ? [["↑↓", "escolher"], ["A", "confirmar"], ["B", "voltar"]] : [["B", "fechar"]]
    Binding { target: Games; property: "padHints"; value: !root.padUsed ? null : root.layerHints || (root.screenItem && root.screenItem.padHints) || null }
    Process {
        running: root.padOn
        command: Theme.lw.concat(["emu", "pad-nav"])
        onRunningChanged: root.padShift = false
        stdout: SplitParser { onRead: line => { let ev = null; try { ev = JSON.parse(line); } catch (e) { return; } root.padEvent(ev); } }
    }
    // Uma linha do pad-nav: controle que entrou ou saiu, erro ou botão.
    function padEvent(ev) {
        if (ev.error) { Games.failed(ev.error); return; }
        if (ev.pad !== undefined) {
            if (padName !== undefined && padName !== ev.pad) Games.changed(ev.pad ? "🎮 " + ev.pad : "🎮 controle desconectado");
            if (padName !== ev.pad) { padBattery = null; padWarned = 100; }
            padName = ev.pad;
            if (!ev.pad) padUsed = false;
            return;
        }
        if (ev.battery !== undefined) {
            padBattery = ev.battery;
            if (!ev.low) padWarned = 100;
            else if (ev.low < padWarned) {
                padWarned = ev.low;
                Status.say("[ !! ] 🎮 bateria do controle em " + ev.battery + "%", ev.low <= 10 ? Theme.red : Theme.yel);
            }
            return;
        }
        if (!padOn) return;                  // o que chegou depois de o jogo começar a abrir
        if (ev.k === "y") padShift = ev.v === 1;
        if (ev.v !== 1) return;
        padUsed = true;
        padPress(ev.k, ev.r === true);
    }
    // O evento de tecla que as telas entendem.
    function padKey(code, modifiers) { return { key: code, text: "", modifiers: modifiers || 0, accepted: false }; }
    // Um botão → a ação da camada aberta ou da tela.
    function padPress(k, repeated) {
        const code = { up: Qt.Key_Up, down: Qt.Key_Down, left: Qt.Key_Left, right: Qt.Key_Right }[k];
        const open = openLayer;
        if (open === (sheets && sheets.sheet) && open) {
            // ←→ não chega aqui: na ficha ele muda o progresso.
            if (k === "a") launchGame(open.gameId);
            else if (k === "x") open.cycleStatus();
            else if (k === "y") Games.toggleFav(open.gameId);
            else if (k === "l1") Games.toggleDuo(open.gameId);
            else if (k === "select" && open.hasSaves) sheets.savesSheet.openGame(open.gameId);
            else if (k === "b") open.close();
            return;
        }
        if (open) {
            // Segurar ↑↓ no "Escolhe" não fica trocando de resposta.
            if (code) { if (!(repeated && open === sheets.pickSheet)) open.handleKey(padKey(code)); }
            else if (k === "a") open.handleKey(padKey(Qt.Key_Return));
            else if (k === "b") open.handleKey(padKey(Qt.Key_Escape));
            else if (k === "x" && open === sheets.savesSheet) open.copyNow();
            // Nas sugestões, "outra pasta" abre um seletor que o controle não alcança.
            else if (k === "y" && open === sheets.savesSheet && !open.finding) open.changeFolder();
            else if (k === "x" && open === sheets.pickSheet && open.result) open.draw();
            return;
        }
        const at = screenItem;
        if (!at) return;
        if (k === "l1" || k === "r1") { openScreen(current + (k === "r1" ? 1 : -1)); return; }
        if (k === "start") { if (at.chosenId) launchGame(at.chosenId); return; }
        if (k === "select") { if (at.picker) at.picker(); return; }
        if (code) {
            // Segurar só repete o que anda; o que grava (ordem do BACKLOG, resolução) vai um por vez.
            const carry = padShift && at instanceof BacklogView;
            const writes = carry || (at instanceof EmulatorsView && (k === "left" || k === "right"));
            if (!(repeated && writes)) at.handleKey(padKey(code, carry ? Qt.ShiftModifier : 0));
        }
        else if (k === "a" && at.chosenId) at.handleKey(padKey(Qt.Key_Return));
        else if (k === "x" && at instanceof LibraryView) at.handleKey(padKey(Qt.Key_Tab));
        else if (k === "y" && at instanceof LibraryView && at.chosenId) Games.toggleFav(at.chosenId);
        // B aqui não faz nada: Esc na tela fecharia o LW.
    }

    // ---- IPC dos testes
    function state() {
        const sheet = sheets && sheets.sheet.shown ? { id: sheets.sheet.gameId, hours: sheets.sheet.hoursShown } : null;
        // As horas do primeiro jogo, como a tela aberta as escreve.
        const hours = screenItem && screenItem.hours && Games.games.length ? screenItem.hours(Games.hoursOf(Games.games[0])) : null;
        return { games: Games.games.length, scanning: Games.scanning, session: Games.session, sheet: sheet, hours: hours,
                 saves: sheets && sheets.savesSheet.shown ? { finding: sheets.savesSheet.finding, busy: sheets.savesSheet.busy, problem: sheets.savesSheet.problem, armed: sheets.savesSheet.armed, rows: sheets.savesSheet.rows.map(r => r.name || r.dir) } : null,
                 pick: sheets && sheets.pickSheet.shown ? { duo: sheets.pickSheet.duo, time: sheets.pickSheet.times[sheets.pickSheet.time][0], id: sheets.pickSheet.result ? sheets.pickSheet.result.id : "", problem: sheets.pickSheet.problem } : null,
                 pad: { on: padOn, name: padName || null, used: padUsed, battery: padBattery, chosen: (screenItem && screenItem.chosenId) || "" } };
    }
    function act(op, arg) {
        switch (op) {
        // Abre a ficha de um jogo (vazio fecha).
        case "openSheet": if (arg) sheets.sheet.openGame(arg); else sheets.sheet.close(); break;
        // Digita um nome na edição da ficha e grava.
        case "sheetTitle": sheets.sheet.typeTitle(arg); break;
        case "installer": openSection(); sheets.installSheet.openSheet(); break;
        // Uma linha do pad-nav, como se viesse do controle.
        case "pad": padEvent(JSON.parse(arg)); break;
        default: return false;
        }
        return true;
    }

    // ---- o que as telas pedem
    Connections {
        target: root.screenItem
        ignoreUnknownSignals: true
        function onOpen(id) { root.sheets.sheet.openGame(id); }
        function onLaunch(id) { root.launchGame(id); }
        function onPicker() { root.sheets.pickSheet.openSheet(); }
        function onInstaller() { root.sheets.installSheet.openSheet(); }
    }

    // ---- mensagens curtas no rodapé
    Connections {
        target: Games
        function onFailed(message) { Status.say("[ !! ] " + message, Theme.red); }
        function onChanged(message) { Status.say(message, Theme.ok); }
        function onSessionEnded(title, hours) { Status.say(Games.hoursText(hours) + " em " + title, Theme.ok); }
    }

    // ---- barra lateral: de onde vêm os jogos e a sessão
    sidebar: Component {
        Column {
            spacing: 2
            RiceText { text: "FONTES"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5; bottomPadding: 4 }
            Repeater {
                model: [["steam", "steam"], ["wine / .exe", "wine"], ["hydra", "hydra"], ["roms", "rom"]]
                Item {
                    required property var modelData
                    readonly property int count: Games.games.filter(g => g.source === modelData[1] && !g.missing).length
                    width: parent.width
                    height: gameSrc.implicitHeight + 2
                    RiceText {
                        id: gameSrc
                        textFormat: Text.StyledText
                        text: (parent.count ? "<font color='" + Theme.ok + "'>●</font> " : "<font color='" + Theme.faint + "'>○</font> ") + parent.modelData[0]
                        color: parent.count ? Theme.fg : Theme.dim
                    }
                    RiceText { anchors.right: parent.right; text: parent.count; color: Theme.faint }
                }
            }
            // Só com um controle que informa a carga.
            Item { width: 1; height: 14; visible: padLine.visible }
            Item {
                id: padLine
                visible: root.padBattery !== null
                width: parent.width
                height: padText.implicitHeight + 2
                RiceText { id: padText; text: "🎮 controle"; color: Theme.dim }
                RiceText { anchors.right: parent.right; text: root.padBattery + "%"; color: root.padWarned <= 10 ? Theme.red : root.padWarned <= 20 ? Theme.yel : Theme.faint }
            }
            Item { width: 1; height: 14 }
            // SESSÃO: ● jogo mm:ss enquanto roda (o vigia conta mesmo com o LW fechado).
            RiceText { text: "SESSÃO"; color: Theme.faint; font.pixelSize: Theme.small; font.letterSpacing: 1.5; bottomPadding: 2 }
            RiceText {
                width: parent.width
                elide: Text.ElideRight
                textFormat: Text.StyledText
                text: Games.session ? "<font color='" + Theme.ok + "'>● " + root.elapsed(Games.sessionSeconds) + "</font>  " + (Games.sessionGame ? Games.sessionGame.title : "") : "nenhum jogo rodando"
                color: Games.session ? Theme.fg : Theme.dim
                font.pixelSize: Games.session ? Theme.fontSize : Theme.small
            }
            RiceText {
                visible: !!Games.session
                text: "■ PARAR"
                color: stopMouse.containsMouse ? Theme.fg : Theme.red
                font.pixelSize: Theme.small
                MouseArea { id: stopMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Games.stop(Games.session.id) }
            }
        }
    }

    // ---- por cima da janela, em qualquer seção
    overlay: Component {
        Item {
            id: layers
            readonly property alias sheet: sheet
            readonly property alias installSheet: installSheet
            readonly property alias pickSheet: pickSheet
            readonly property alias savesSheet: savesSheet
            readonly property alias launchScreen: launchScreen
            Component.onCompleted: root.sheets = layers
            GameSheet {
                id: sheet
                anchors.fill: parent
                keyTarget: root.keyTarget
                bottomInset: root.footerHeight
                onLaunch: id => root.launchGame(id)
                onSaves: id => savesSheet.openGame(id)
            }
            SavesSheet {
                id: savesSheet
                anchors.fill: parent
                keyTarget: root.keyTarget
                bottomInset: root.footerHeight
            }
            InstallSheet {
                id: installSheet
                anchors.fill: parent
                keyTarget: root.keyTarget
                bottomInset: root.footerHeight
            }
            PickSheet {
                id: pickSheet
                anchors.fill: parent
                keyTarget: root.keyTarget
                bottomInset: root.footerHeight
                onLaunch: id => root.launchGame(id)
            }
            LaunchScreen {
                id: launchScreen
                anchors.fill: parent
            }
        }
    }
}
