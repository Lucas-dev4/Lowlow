"""Subcomandos do módulo IA: lw ai status|models|load|unload|pull|rm|ask|chats|chat|context|cancel|prompt|run|agent."""
# cmd_ai.py — os comandos declarados em modules/ai/module.toml (contrato em docs/modulos.md).
# Só chama a lógica (ai.py); o envelope JSON e os erros são do cli.py.
# Fluxos sem envelope (uma linha JSON por pedaço): `lw ai ask`, `lw ai pull` e `lw ai run --lines`;
# `lw ai run` sem --lines imprime só a resposta, para usar num pipe.
import signal
import agents
import ai


def stoppable(work):
    """O sinal de parar (x na tela, lw ai cancel) vira KeyboardInterrupt: o pedido sai da fila e a conversa é gravada."""
    def run(args):
        def stop(signum, frame):
            raise KeyboardInterrupt
        old = signal.signal(signal.SIGTERM, stop)
        try:
            return work(args)
        except (KeyboardInterrupt, BrokenPipeError):
            return 130
        finally:
            signal.signal(signal.SIGTERM, old)
    return run


def register(actions, common):
    """Cria os parsers deste módulo; cada um diz que função o executa."""
    group = actions.add_parser('ai').add_subparsers(dest='operation', required=True)
    group.add_parser('status', parents=[common]).set_defaults(run=lambda args: ai.status(), stream=False)
    group.add_parser('models', parents=[common]).set_defaults(run=lambda args: ai.models(), stream=False)
    group.add_parser('chats', parents=[common]).set_defaults(run=lambda args: ai.chats(), stream=False)
    for name, work in (('load', ai.load), ('unload', ai.unload), ('rm', ai.remove)):
        p = group.add_parser(name, parents=[common])
        p.add_argument('model')
        p.set_defaults(run=lambda args, work=work: work(args.model), stream=False)
    p = group.add_parser('chat', parents=[common])
    p.add_argument('id')
    p.set_defaults(run=lambda args: ai.chat(args.id), stream=False)
    p = group.add_parser('context', parents=[common])
    p.add_argument('name', help='kitty, hypr ou file:CAMINHO')
    p.set_defaults(run=lambda args: ai.context(args.name), stream=False)
    p = group.add_parser('cancel', parents=[common])
    p.add_argument('id')
    p.set_defaults(run=lambda args: ai.cancel(args.id), stream=False)

    p = group.add_parser('pull')
    p.add_argument('model')
    p.set_defaults(run=stoppable(lambda args: ai.pull(args.model)), stream=True)
    p = group.add_parser('ask')
    p.add_argument('text')
    p.add_argument('--chat', default='new', help='id da conversa (new: nova)')
    p.add_argument('--model')
    p.add_argument('--attach', action='append', default=[], help='kitty, hypr ou file:CAMINHO (repita para vários)')
    p.set_defaults(run=stoppable(lambda args: ai.ask(args.chat, args.text, args.model, args.attach)), stream=True)
    p = group.add_parser('run')
    p.add_argument('id')
    p.add_argument('text', nargs='?', help='a entrada; sem ela, lê a entrada padrão')
    p.add_argument('--model')
    p.add_argument('--lines', action='store_true', help='uma linha JSON por pedaço (a tela usa)')
    p.set_defaults(run=stoppable(lambda args: ai.run_prompt(args.id, args.text, args.model, args.lines)), stream=True)

    prompt = group.add_parser('prompt').add_subparsers(dest='step', required=True)
    prompt.add_parser('list', parents=[common]).set_defaults(run=lambda args: ai.prompts(), stream=False)
    p = prompt.add_parser('save', parents=[common])
    p.add_argument('id')
    p.add_argument('--name')
    p.add_argument('--template')
    p.add_argument('--input', dest='input_text')
    p.set_defaults(run=lambda args: ai.save_prompt(args.id, args.name, args.template, args.input_text), stream=False)
    p = prompt.add_parser('remove', parents=[common])
    p.add_argument('id')
    p.set_defaults(run=lambda args: ai.remove_prompt(args.id), stream=False)

    agent = group.add_parser('agent').add_subparsers(dest='step', required=True)
    p = agent.add_parser('open', parents=[common], help='abre um terminal na pasta de trabalho do agente')
    p.add_argument('pid')
    p.set_defaults(run=lambda args: agents.open_terminal(args.pid), stream=False)
    p = agent.add_parser('stop', parents=[common], help='encerra o agente (SIGTERM)')
    p.add_argument('pid')
    p.add_argument('--start', type=int, help='o início do processo que a tela mostrou (confere que é o mesmo)')
    p.set_defaults(run=lambda args: agents.stop(args.pid, args.start), stream=False)
