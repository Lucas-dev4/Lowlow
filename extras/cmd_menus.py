"""Subcomandos do módulo MENUS: lw menu …"""
# cmd_menus.py — os comandos declarados em modules/menus/module.toml (contrato em docs/modulos.md).
# Só chama a lógica (menus.py); o envelope JSON e os erros são do cli.py.
import menus


def register(actions, common):
    """Cria os parsers deste módulo; cada um diz que função o executa."""
    group = actions.add_parser('menu').add_subparsers(dest='operation', required=True)
    group.add_parser('status', parents=[common]).set_defaults(run=lambda args: menus.status())
    group.add_parser('funcoes', parents=[common]).set_defaults(run=lambda args: menus.funcoes())
    group.add_parser('run', parents=[common]).set_defaults(run=lambda args: menus.start())
    group.add_parser('stop', parents=[common]).set_defaults(run=lambda args: menus.stop())
    for part in ('launcher', 'panel', 'center'):
        group.add_parser(part, parents=[common]).set_defaults(run=lambda args, part=part: menus.show(part))
    finder = group.add_parser('search', parents=[common])
    finder.add_argument('text', nargs='?', default='')
    finder.set_defaults(run=lambda args: menus.search(args.text))
    opener = group.add_parser('open', parents=[common])
    opener.add_argument('id')
    opener.add_argument('--how', choices=('default', 'editor', 'folder'), default='default')
    opener.set_defaults(run=lambda args: menus.open_item(args.id, args.how))
    group.add_parser('quick', parents=[common]).set_defaults(run=lambda args: menus.quick())
    setter = group.add_parser('set', parents=[common])
    setter.add_argument('key')
    setter.add_argument('value')
    setter.set_defaults(run=lambda args: menus.set_value(args.key, args.value))
    player = group.add_parser('media', parents=[common])
    player.add_argument('op', choices=('toggle', 'next', 'prev'))
    player.set_defaults(run=lambda args: menus.media(args.op))
    energy = group.add_parser('power', parents=[common])
    energy.add_argument('op', choices=('lock', 'suspend', 'reboot', 'poweroff'))
    energy.add_argument('--yes', action='store_true', help='confirma reiniciar e desligar')
    energy.set_defaults(run=lambda args: menus.power(args.op, args.yes))
    notif = group.add_parser('notif').add_subparsers(dest='step', required=True)
    adder = notif.add_parser('add', parents=[common])
    adder.add_argument('--app', default='')
    adder.add_argument('--summary', default='')
    adder.add_argument('--body', default='')
    adder.add_argument('--urgency', type=int, choices=(0, 1, 2), default=1)
    adder.add_argument('--id', type=int, default=0)
    adder.set_defaults(run=lambda args: menus.notif_add(args.app, args.summary, args.body, args.urgency, args.id))
    notif.add_parser('list', parents=[common]).set_defaults(run=lambda args: menus.notif_list())
    clearer = notif.add_parser('clear', parents=[common])
    clearer.add_argument('--app')
    clearer.set_defaults(run=lambda args: menus.notif_clear(args.app))
