"""Subcomandos do módulo DISPOSITIVOS: lw dev (dispositivos), lw bt (Bluetooth) e lw hw (hardware)."""
# cmd_devices.py — os comandos declarados em modules/devices/module.toml (contrato em docs/modulos.md).
# Só chama a lógica (devices.py, bluetooth.py, hardware.py e health.py); o envelope JSON e os erros são do cli.py.
# Dois fluxos sem envelope: `lw bt` sem operação (o menu no terminal) e `lw dev mic` (nível do microfone).
import json
import bluetooth
import devices
import hardware
import health


def bluetooth_menu(args):
    """lw bt: o menu de Bluetooth no terminal."""
    return bluetooth.run()


def mic(args):
    """lw dev mic FONTE: o nível do microfone, linha a linha; devolve o código de saída."""
    try:
        return devices.mic_level(args.source)
    except (KeyboardInterrupt, BrokenPipeError):
        return 0
    except OSError as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False), flush=True)
        return 1


def register(actions, common):
    """Cria os parsers deste módulo; cada um diz que função o executa."""
    def add(group, operation, run):
        """Uma operação com saída JSON."""
        parser = group.add_parser(operation, parents=[common])
        parser.set_defaults(run=run, stream=False)
        return parser
    dev = actions.add_parser('dev').add_subparsers(dest='operation', required=True)
    add(dev, 'list', lambda args: devices.listing())
    act = add(dev, 'act', lambda args: devices.act(args.id, args.do))
    act.add_argument('id')
    act.add_argument('do')
    dev.add_parser('mic').set_defaults(run=mic, stream=True)
    dev.choices['mic'].add_argument('source')
    # lw bt sozinho abre o menu no terminal; com operação, responde em JSON.
    bt = actions.add_parser('bt')
    bt.set_defaults(run=bluetooth_menu, stream=True)
    ops = bt.add_subparsers(dest='operation')
    add(ops, 'list', lambda args: bluetooth.state())
    do = add(ops, 'do', lambda args: bluetooth.do(args.do, args.mac))
    do.add_argument('do')
    do.add_argument('mac', nargs='?')
    add(ops, 'scan', lambda args: bluetooth.scan(args.seconds)).add_argument('--seconds', type=int, default=10)
    hw = actions.add_parser('hw').add_subparsers(dest='operation', required=True)
    add(hw, 'info', lambda args: hardware.info())
    add(hw, 'test', lambda args: hardware.test(args.id)).add_argument('id')
    add(hw, 'history', lambda args: hardware.history())
    add(hw, 'live', lambda args: health.live())
    add(hw, 'disks', lambda args: health.disks())
    add(hw, 'ack', lambda args: health.ack(args.disk)).add_argument('disk')
    add(hw, 'check', lambda args: health.check(args.notify)).add_argument('--notify', action='store_true')
    add(hw, 'btop', lambda args: health.btop())
