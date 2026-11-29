#!/usr/bin/env python3
"""LW — the terminal control panel: one modular, event-driven curses session."""
# rice.py — ponto de entrada do comando "lw" (e do nome antigo "rice").
# Com subcomando (lw gui, lw status, lw bt…) repassa para cli.py; sem nada, abre a TUI em curses.
import argparse
import curses
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from theme import theme, profiles
from wallpapers.wallpaper_tui import selector
import backups
import cli
import doctor
import lockscreen
import shortcuts
import ui


def appearance(screen):
    """Menu da TUI: trocar perfil Minimal/Refined, restaurar o anterior, ligar/desligar animações."""
    message='Ativo: '+theme.current_profile()
    while True:
        choice=ui.choose(screen,'APARÊNCIA',['Minimal','Refined','Perfil atual','Voltar ao perfil anterior','Ligar/desligar animações do menu'],message)
        if choice is None: return
        if choice in (0,1): message='[ OK ] Ativo: '+profiles.switch(('minimal','refined')[choice])
        elif choice == 2: message='Perfil atual: '+theme.current_profile()
        elif choice == 3: message='[ OK ] Restaurado: '+profiles.previous()
        else: message='Animações: '+('ligadas' if ui.toggle_animations() else 'desligadas')


def palette_menu(screen):
    """Menu da TUI: ver a paleta atual, gerar de novo a partir do wallpaper ou voltar a anterior."""
    message=''
    while True:
        choice=ui.choose(screen,'PALETA DE CORES',['Ver a paleta atual','Gerar as cores de novo','Voltar à paleta anterior'],message)
        if choice is None: return
        if choice == 0:
            p=theme.read_palette()
            ui.page(screen,'PALETA',[p.get('generator','desconhecido'),p.get('wallpaper','')]+[f'{k:20} {v}' for k,v in p['colors'].items()])
        elif choice == 1:
            with theme.locked(): message='[ OK ] '+theme.regenerate(force=True)
            theme.sync_greeter()
        elif choice == 2:
            message='[ OK ] Restaurada: '+theme.restore_previous()
            theme.sync_greeter()


def restore_menu(screen):
    """Menu da TUI: lista de backups e restauração de perfil/paleta."""
    message=''
    while True:
        choice=ui.choose(screen,'RESTAURAR / BACKUPS',['Listar backups','Voltar ao perfil anterior','Voltar à paleta anterior','Como recuperar'],message)
        if choice is None: return
        if choice == 0:
            ui.page(screen,'BACKUPS',[f"{b['kind']:9}{b['name']}" for b in backups.listing()['backups']] or ['Nenhum backup ainda'])
        elif choice == 1:
            if ui.confirm(screen,'CONFIRMAR','Voltar ao perfil de aparência anterior?'): message=profiles.previous()
        elif choice == 2:
            if ui.confirm(screen,'CONFIRMAR','Voltar à paleta adaptativa anterior?'):
                message=theme.restore_previous()
                theme.sync_greeter()
        else:
            full=backups.listing()['recovery']['full']
            ui.page(screen,'RECUPERAÇÃO',['A restauração completa roda num terminal normal:',full or 'Nenhum backup completo encontrado.','Ela guarda uma cópia de resgate antes de restaurar.','Nada de reiniciar, suspender ou sair da sessão.'])


def lock_menu(screen):
    """Menu da TUI da tela de bloqueio (só a aparência; senha/PAM nunca mudam)."""
    message='Bloqueio seguro atual: Noctalia; o teste de verdade pede confirmação.'
    while True:
        choice=ui.choose(screen,'TELA DE BLOQUEIO',['Ver ajustes','Atualizar cores / candidato','Escurecimento do fundo','Conferir a configuração','Voltar ao visual anterior','Bloqueio de teste (volta depois de desbloquear)','Ativar o visual testado'],message)
        if choice is None: return
        if choice == 0:
            ui.page(screen,'AJUSTES DO BLOQUEIO',[
                'Bloqueio: Noctalia (bloqueio nativo de sessão do Wayland)',
                'Visual: '+('ativo' if (theme.STATE/'lock-enabled').exists() else 'só candidato'),
                'Escurecimento: '+str(lockscreen.dim()),'PAM / senha / autenticação: sem mudança',
                'Candidato: '+str(theme.STATE/'current/lockscreen.toml'),
                'Atalho: o Super+L de sempre; ociosidade/suspensão ficam como estão'])
        elif choice == 1:
            message=lockscreen.update()
        elif choice == 2:
            level=ui.choose(screen,'ESCURECIMENTO DO FUNDO',['Claro (35%)','Equilibrado (55%)','Escuro (75%)'])
            if level is not None:
                lockscreen.set_dim((.35,.55,.75)[level])
                message='[ OK ] Escurecimento atualizado'
        elif choice == 3: message=lockscreen.validate()
        elif choice == 4:
            if ui.confirm(screen,'RESTAURAR BLOQUEIO','Voltar ao visual anterior do bloqueio, guardando um backup de resgate?'): message=lockscreen.restore()
        elif choice == 5:
            if ui.confirm(screen,'CONFIRMAR BLOQUEIO DE VERDADE','Bloqueia esta sessão. Desbloqueie com sua senha normal. O visual anterior volta sozinho depois. Recuperação: veja RICE-FINAL.md.'):
                message=lockscreen.run_trial()
        elif choice == 6:
            if not lockscreen.tested():
                message='[ WARN ] Faça antes o bloqueio de teste; o candidato continua preparado.'
            elif ui.confirm(screen,'ATIVAR BLOQUEIO','Ativar o visual que você conferiu no bloqueio de teste?'):
                message='[ OK ] Ativado; backup: '+str(lockscreen.activate())


def menu(screen):
    """Menu principal da TUI; cada entrada chama uma das funções acima."""
    ui.setup(screen)
    message='Perfil: '+theme.current_profile()
    actions=[selector,shortcuts.selector,appearance,palette_menu,
             lambda s:ui.page(s,'DIAGNÓSTICO',doctor.lines(doctor.inspect())),restore_menu,lock_menu]
    entries=['Wallpapers','Atalhos do Super','Aparência / Perfis','Paleta de cores','Diagnóstico','Restaurar / Backups','Tela de bloqueio']
    while True:
        choice=ui.choose(screen,'LW',entries,message)
        if choice is None: return
        try:
            actions[choice](screen)
            message='[ OK ] '+theme.current_profile()
        except Exception as exc:
            message='[ FAIL ] '+str(exc)


def main():
    """Decide o que fazer com os argumentos: subcomando do cli.py, doctor, lock-* ou a TUI."""
    if sys.argv[1:2] and sys.argv[1] in cli.COMMANDS: return cli.main(sys.argv[1:])
    parser=argparse.ArgumentParser(prog="lw", description=__doc__)
    parser.add_argument('action',nargs='?',choices=['doctor','lock-check','lock-trial','lock-restore'])
    parser.add_argument('--json',action='store_true')
    parser.add_argument('--stream',action='store_true',help='doctor: one JSON line per check, as each finishes')
    parser.add_argument('--confirm',action='store_true',help='Explicit consent for a real lock trial')
    args=parser.parse_args()
    if args.action == 'doctor':
        import json
        if args.stream:
            result=doctor.inspect(lambda item: print(json.dumps(item,ensure_ascii=False),flush=True))
            return int(any(r['status']=='FAIL' for r in result))
        result=doctor.inspect()
        print(json.dumps(result,indent=2,ensure_ascii=False) if args.json else '\n'.join(doctor.lines(result)))
        return int(any(r['status']=='FAIL' for r in result))
    if args.action == 'lock-check': print(lockscreen.validate())
    elif args.action == 'lock-restore': print(lockscreen.restore())
    elif args.action == 'lock-trial':
        if not args.confirm: parser.error('Real locking requires --confirm; read RICE-FINAL.md recovery instructions first')
        print(lockscreen.run_trial())
    else: curses.wrapper(menu)
    return 0

if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print('lw: '+str(exc),file=sys.stderr)
        sys.exit(1)
