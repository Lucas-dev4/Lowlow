"""Subcomandos do módulo TERMINAL: lw term (kitty, prompt, saudação, Hyprland) e lw greet (modelos)."""
# cmd_terminal.py — os comandos declarados em modules/terminal/module.toml (contrato em docs/modulos.md).
# Só chama a lógica do terminal.py; o envelope JSON e os erros são do cli.py.
import terminal


def register(actions, common):
    """Cria os parsers deste módulo; cada um diz que função o executa."""
    def add(group, operation, run):
        """Um subcomando com saída JSON."""
        parser = group.add_parser(operation, parents=[common])
        parser.set_defaults(run=run)
        return parser
    term = actions.add_parser('term').add_subparsers(dest='operation', required=True)
    add(term, 'state', lambda args: terminal.state())
    change = add(term, 'set', lambda args: terminal.set_value(args.key, args.value))
    change.add_argument('key')
    change.add_argument('value')
    add(term, 'save', lambda args: terminal.save())
    add(term, 'undo', lambda args: terminal.undo())
    greet = actions.add_parser('greet').add_subparsers(dest='operation', required=True)
    add(greet, 'list', lambda args: {'models': terminal.models(), 'options': terminal.greet_options()})
    new = add(greet, 'add', lambda args: terminal.add_model(args.kind, args.name, args.value))
    new.add_argument('--kind', required=True)
    new.add_argument('--name', default='')
    new.add_argument('value')
    add(greet, 'remove', lambda args: terminal.remove_model(args.id)).add_argument('id')
