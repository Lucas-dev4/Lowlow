"""Subcomandos do módulo ENVIAR: lw send list|push|receive."""
# cmd_send.py — os comandos declarados em modules/send/module.toml (contrato em docs/modulos.md).
# Só chama a lógica (send.py); o envelope JSON e os erros são do cli.py.
# Um fluxo sem envelope: `lw send push` (uma linha JSON por andamento, como o download de MÚSICA).
import signal
import send


def push(args):
    """lw send push DESTINO ARQUIVO…: o sinal de parar (x na tela) vira KeyboardInterrupt e limpa a cópia pela metade."""
    def stop(signum, frame):
        raise KeyboardInterrupt
    old = signal.signal(signal.SIGTERM, stop)
    try:
        return send.push(args.dest, args.files)
    except (KeyboardInterrupt, BrokenPipeError):
        return 130
    finally:
        signal.signal(signal.SIGTERM, old)


def register(actions, common):
    """Cria os parsers deste módulo; cada um diz que função o executa."""
    group = actions.add_parser('send').add_subparsers(dest='operation', required=True)
    group.add_parser('list', parents=[common]).set_defaults(run=lambda args: send.listing(), stream=False)
    group.add_parser('receive', parents=[common]).set_defaults(run=lambda args: send.receive(), stream=False)
    sender = group.add_parser('push')
    sender.add_argument('dest')
    sender.add_argument('files', nargs='+')
    sender.set_defaults(run=push, stream=True)
