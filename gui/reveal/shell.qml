// reveal/shell.qml — a transição "desenho" que revela o wallpaper novo ao trocar (chamada pelo theme.py).
// Só enfeite: se falhar, a troca de wallpaper acontece igual.
//
// Referência: overlay() e strokesTo() em docs/prototipos/lw-wallpaper-desenho.html.
// Em ~5 s, sobre um papel escuro com grão:
//   rascunho  traço claro e tremido, que some depois
//   tinta     8 canetas ao mesmo tempo, fino nas pontas e grosso no meio, com ponta luminosa
//   hachura   riscos curtos nas áreas escuras
//   cor       a imagem em 6 cores (flat.png) e depois a imagem real, as duas entrando como mancha
//             d'água pelo MultiEffect com a máscara de ruído (mask.png)
//   final     zoom lento que termina em 1 e vinheta que some; a imagem da camada é a mesma do
//             wallpaper que o Noctalia já pôs por baixo, então sumir é invisível
//
// Contrato com o theme.py (reveal()), pelo ambiente:
//   RICE_REVEAL_IMAGE    o wallpaper novo (obrigatório; sem ele sai na hora)
//   RICE_REVEAL_READY    escrito quando a tela está coberta: o gancho troca a imagem por baixo
//   RICE_REVEAL_STROKES  strokes.json do extras/theme/drawing.py (formato descrito lá)
//   RICE_REVEAL_FLAT     flat.png
//   RICE_REVEAL_MASK     mask.png
// Os três últimos são opcionais: sem traços, só a cor (mais curto); sem máscara, um fade simples.
// Cliques passam, sem teclado, limite duro de 9 s. Sem GPU (renderizador software), mostra a
// imagem e some. As cores e os tempos ficam aqui no topo: esta camada é um processo qs à parte e
// não carrega o gui/Theme.qml.
import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "drawing.js" as Drawing

ShellRoot {
    id: shell

    readonly property string image: Quickshell.env("RICE_REVEAL_IMAGE") || ""
    readonly property string strokesFile: Quickshell.env("RICE_REVEAL_STROKES") || ""
    readonly property string flatFile: Quickshell.env("RICE_REVEAL_FLAT") || ""
    readonly property string maskFile: Quickshell.env("RICE_REVEAL_MASK") || ""

    // Tempos (ms): cobrir a tela, o desenho inteiro, só a cor (sem traços) e o sumiço final.
    readonly property int coverMs: 300
    readonly property int drawMs: 5000
    readonly property int colorMs: 2500
    readonly property int fadeMs: 400
    // Cores: papel, borda da mancha de cor, rascunho e ponta das canetas.
    readonly property color paper: "#0d0c0b"
    readonly property color rim: "#0a0604"
    readonly property string sketchColor: "rgba(236,228,214,0.75)"
    readonly property color tipColor: "#ffffff"

    // Os traços ficam no drawing.js; aqui só se há traços e se a leitura terminou (mesmo com falha).
    property bool drawn: false
    property bool loaded: strokesFile === ""

    FileView { id: ready; path: Quickshell.env("RICE_REVEAL_READY") || ""; printErrors: false }
    FileView {
        path: shell.strokesFile
        printErrors: false
        onLoaded: {
            shell.drawn = Drawing.load(text());
            shell.loaded = true;
        }
        onLoadFailed: shell.loaded = true
    }

    Component.onCompleted: if (!image) Qt.quit()
    // Nunca fica na tela, aconteça o que acontecer.
    Timer { running: true; interval: 9000; onTriggered: Qt.quit() }

    // Caminho → URL de arquivo, com cada parte codificada (nomes com "#", "?" ou espaço).
    function url(path) { return path ? "file://" + path.split("/").map(encodeURIComponent).join("/") : ""; }
    // Curva suave 0..1 (smoothstep), usada em todas as fases.
    function ease(v) { v = Math.max(0, Math.min(1, v)); return v * v * (3 - 2 * v); }

    Variants {
        model: Quickshell.screens

        PanelWindow {
            id: win
            required property var modelData
            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.namespace: "rice-reveal"
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            color: "transparent"
            // Região de entrada vazia: os cliques vão para o que está por baixo.
            mask: Region {}

            // Progresso da animação, 0..1. Tudo abaixo é função dele.
            property real p: 0
            property bool covered: false
            property bool started: false
            // Com traços: as fases do protótipo. Sem traços: só a cor, começando logo.
            readonly property bool drawn: shell.drawn
            readonly property real flatAt: drawn ? .42 : 0
            readonly property real flatSpan: drawn ? .3 : .4
            readonly property real photoAt: drawn ? .62 : .3
            readonly property real photoSpan: drawn ? .28 : .6
            // Quanto de cada camada já entrou (0..1).
            readonly property real flatIn: shell.flatFile ? shell.ease((p - flatAt) / flatSpan) : 0
            readonly property real photoIn: shell.ease((p - photoAt) / photoSpan)
            readonly property real sketchIn: shell.ease((p - .02) / .32)
            readonly property real hatchIn: shell.ease((p - .3) / .28)
            readonly property real inkIn: shell.ease((p - .12) / .46)

            // O estado desta tela no drawing.js (-1 = ainda não montado) e onde está a ponta de cada
            // caneta agora ([x0, y0, x1, y1, …]; NaN = parada).
            property int ident: -1
            property var tips: []

            // Monta os traços em px desta tela (uma vez, quando a animação começa).
            function build() {
                if (drawn && ident < 0 && width > 0) ident = Drawing.create(width, height);
            }

            onPChanged: if (ident >= 0) { sketch.requestPaint(); ink.requestPaint(); }

            Item {
                id: stage
                anchors.fill: parent
                opacity: 0
                // Zoom lento que termina exatamente em 1 (a imagem fica igual à de baixo).
                scale: 1 + .035 * (1 - shell.ease(win.p))

                // Papel escuro com grão (ruído em meia resolução, pintado uma vez).
                Rectangle { anchors.fill: parent; color: shell.paper }
                Canvas {
                    id: grain
                    width: Math.ceil(parent.width / 2); height: Math.ceil(parent.height / 2)
                    scale: 2; transformOrigin: Item.TopLeft
                    smooth: false
                    onPaint: {
                        const ctx = getContext("2d"), im = ctx.createImageData(width, height), d = im.data;
                        for (let i = 0; i < d.length; i += 4) { const v = Math.random() * 255; d[i] = d[i + 1] = d[i + 2] = v; d[i + 3] = 14; }
                        ctx.putImageData(im, 0, 0);
                    }
                }

                // A máscara de ruído; a imagem real usa a mesma espelhada, para a mancha não se repetir.
                Image { id: maskImage; source: shell.url(shell.maskFile); visible: false; smooth: true }
                Image { id: maskMirror; source: maskImage.source; mirror: true; visible: false; smooth: true }

                // Cor em etapas: a imagem em 6 cores, entrando pela máscara.
                Image {
                    id: flat
                    anchors.fill: parent
                    source: shell.url(shell.flatFile)
                    fillMode: Image.PreserveAspectCrop
                    smooth: true
                    visible: false
                }
                MultiEffect {
                    anchors.fill: parent
                    source: flat
                    visible: win.flatIn > 0 && flat.status === Image.Ready
                    maskEnabled: maskImage.status === Image.Ready && win.flatIn < 1
                    maskSource: maskImage
                    maskThresholdMin: 1 - win.flatIn
                    maskSpreadAtMin: .25
                    opacity: maskImage.status === Image.Ready ? 1 : win.flatIn
                }
                // Borda de aquarela: uma faixa escura só na frente da mancha (limiar mínimo e máximo
                // juntos), que some quando a cor termina de entrar.
                Rectangle { id: rimColor; anchors.fill: parent; color: shell.rim; visible: false }
                MultiEffect {
                    anchors.fill: parent
                    source: rimColor
                    visible: win.flatIn > 0 && win.flatIn < 1 && maskImage.status === Image.Ready && flat.status === Image.Ready
                    maskEnabled: true
                    maskSource: maskImage
                    maskThresholdMin: 1 - win.flatIn
                    maskThresholdMax: Math.min(1, 1 - win.flatIn + .06)
                    maskSpreadAtMin: .2
                    maskSpreadAtMax: .2
                    opacity: .55 * (1 - win.flatIn)
                }

                // A imagem real, cortada como o wallpaper (cobrindo a tela).
                Image {
                    id: photo
                    anchors.fill: parent
                    source: shell.url(shell.image)
                    sourceSize.width: win.width
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    smooth: true
                    visible: false
                }
                MultiEffect {
                    id: photoWash
                    anchors.fill: parent
                    source: photo
                    visible: win.photoIn > 0 && photo.status === Image.Ready
                    maskEnabled: maskMirror.status === Image.Ready && win.photoIn < 1
                    maskSource: maskMirror
                    maskThresholdMin: 1 - win.photoIn
                    maskSpreadAtMin: .25
                    opacity: maskMirror.status === Image.Ready ? 1 : win.photoIn
                }

                // Rascunho: os mesmos traços tremidos, finos e claros; some trocando só a opacidade.
                Canvas {
                    id: sketch
                    anchors.fill: parent
                    visible: win.drawn
                    opacity: .8 * (1 - shell.ease((win.p - .42) / .2))
                    onPaint: if (win.ident >= 0) Drawing.paintSketch(win.ident, getContext("2d"), win.sketchIn, shell.sketchColor)
                }

                // Tinta e hachura num Canvas só, com um brilho (cópia desfocada) por baixo.
                // Some no fim, quando a imagem real já cobriu tudo.
                Item {
                    id: inkLayer
                    anchors.fill: parent
                    visible: win.drawn
                    opacity: win.p > .8 ? 1 - shell.ease((win.p - .8) / .17) : 1

                    MultiEffect {
                        anchors.fill: parent
                        source: ink
                        blurEnabled: true
                        blur: 1
                        blurMax: 24
                        brightness: .25
                        opacity: .5
                    }
                    Canvas {
                        id: ink
                        anchors.fill: parent
                        // A hachura e a tinta com pressão; as pontas viram os pontinhos luminosos abaixo.
                        onPaint: if (win.ident >= 0) win.tips = Drawing.paintInk(win.ident, getContext("2d"), win.inkIn, win.hatchIn)
                    }
                    // A ponta luminosa de cada caneta, enquanto ela anda.
                    Repeater {
                        model: win.drawn ? 8 : 0
                        Rectangle {
                            required property int index
                            readonly property real atX: win.tips.length > index * 2 ? win.tips[index * 2] : NaN
                            readonly property real atY: win.tips.length > index * 2 ? win.tips[index * 2 + 1] : NaN
                            visible: !isNaN(atX)
                            width: Math.max(3.2, win.width / 350); height: width; radius: width / 2
                            x: isNaN(atX) ? 0 : atX - width / 2
                            y: isNaN(atY) ? 0 : atY - height / 2
                            color: shell.tipColor
                        }
                    }
                }

                // Vinheta (gradiente radial pintado uma vez), que some na segunda metade.
                Canvas {
                    anchors.fill: parent
                    opacity: .45 * (1 - shell.ease((win.p - .6) / .4))
                    onPaint: {
                        const ctx = getContext("2d");
                        const g = ctx.createRadialGradient(width / 2, height / 2, height * .35, width / 2, height / 2, Math.hypot(width, height) * .6);
                        g.addColorStop(0, "rgba(0,0,0,0)");
                        g.addColorStop(1, "rgba(0,0,0,1)");
                        ctx.fillStyle = g;
                        ctx.fillRect(0, 0, width, height);
                    }
                }
            }

            // Começa quando a tela está coberta e o strokes.json já foi lido (ou falhou).
            function tryStart() {
                if (!covered || !shell.loaded || started) return;
                started = true;
                // Sem GPU o MultiEffect não desenha: mostra a imagem pura e some, como antes.
                if (stage.GraphicsInfo.api === GraphicsInfo.Software) {
                    photo.visible = true;
                    plain.start();
                    return;
                }
                build();
                run.start();
            }
            Connections { target: shell; function onLoadedChanged() { win.tryStart(); } }

            Component.onCompleted: cover.start()
            SequentialAnimation {
                id: cover
                NumberAnimation { target: stage; property: "opacity"; to: 1; duration: shell.coverMs; easing.type: Easing.OutCubic }
                ScriptAction { script: { if (ready.path) ready.setText("1\n"); win.covered = true; win.tryStart(); } }
            }
            SequentialAnimation {
                id: plain
                PauseAnimation { duration: 600 }
                NumberAnimation { target: stage; property: "opacity"; to: 0; duration: shell.fadeMs; easing.type: Easing.OutCubic }
                ScriptAction { script: Qt.quit() }
            }
            SequentialAnimation {
                id: run
                NumberAnimation { target: win; property: "p"; from: 0; to: 1; duration: win.drawn ? shell.drawMs : shell.colorMs }
                // A mesma imagem já está por baixo: sumir é invisível.
                NumberAnimation { target: stage; property: "opacity"; to: 0; duration: shell.fadeMs; easing.type: Easing.OutCubic }
                ScriptAction { script: Qt.quit() }
            }
        }
    }
}
