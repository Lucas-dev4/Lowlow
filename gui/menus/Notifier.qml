// Notifier.qml — o servidor de notificações do Quickshell. Só nasce quando o "lw menu run" viu o nome
// org.freedesktop.Notifications livre (LW_MENUS_NOTIFY=1): nunca dois servidores. Cada notificação vai
// para o histórico com "lw menu notif add", que responde se o toast aparece (não perturbe e modo jogo
// seguram; crítica passa). As vivas ficam aqui, porque só o servidor fecha e invoca ações (exceção
// "servidor de notificações" em docs/modulos.md).
import QtQuick
import Quickshell
import Quickshell.Services.Notifications
import qs
import qs.components

Scope {
    id: root

    signal arrived(var notification, var entry)
    property int count: 0

    NotificationServer {
        id: server
        keepOnReload: false
        actionsSupported: true
        bodySupported: true
        bodyMarkupSupported: false
        imageSupported: false
        persistenceSupported: true
        onNotification: n => {
            n.tracked = true;
            root.count++;
            const cmd = adder.createObject(root, { notification: n });
            cmd.call(["menu", "notif", "add", "--app", n.appName || "", "--summary", n.summary || "", "--body", n.body || "",
                      "--urgency", String(n.urgency === NotificationUrgency.Critical ? 2 : n.urgency === NotificationUrgency.Low ? 0 : 1),
                      "--id", String(n.id), "--json"]);
        }
    }

    Component {
        id: adder
        RiceCommand {
            property var notification
            onSucceeded: data => { if (data.show && notification) root.arrived(notification, data.entry); destroy(); }
            onFailed: () => { if (notification) root.arrived(notification, { app: notification.appName, summary: notification.summary,
                                                                              body: notification.body, urgency: 1 }); destroy(); }
        }
    }
}
