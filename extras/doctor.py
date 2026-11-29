"""Read-only session diagnostics. Never generates colors, reloads or repairs."""
# doctor.py — o "lw doctor": confere sessão, serviços, programas, tema e arquivos instalados.
# Cada checagem vira {status: OK/WARN/FAIL, name, detail}. Nunca conserta nada, só relata.
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
from theme import theme
import modules
import settings


def located(dep):
    """Onde está a dependência de um manifesto, ou '' se falta."""
    if 'python' in dep:
        spec=importlib.util.find_spec(dep['python'])
        return (spec.origin or dep['python']) if spec else ''
    if 'font' in dep:
        try:
            return subprocess.run(['fc-list',dep['font'],'file'],capture_output=True,text=True,timeout=8).stdout.split('\n')[0].strip(' :')
        except (OSError,subprocess.SubprocessError):
            return ''
    # cliamp and other user tools live in ~/.local/bin, not always on the PATH.
    path=os.environ.get('PATH','')+':'+str(Path.home()/'.local/bin')
    names=dep['command'] if isinstance(dep['command'],list) else [dep['command']]
    return next((found for found in (shutil.which(name,path=path) for name in names) if found),'')



# Variáveis da NVIDIA na sessão (S2 do docs/historico/sem-noctalia.md). Só lê /sys, /proc e arquivos.
PROFILE_D=Path('/etc/profile.d/Hyprland.sh')
SYS_MODULE=Path('/sys/module')


def _text(path):
    try:
        return Path(path).read_text(errors='replace')
    except OSError:
        return ''


def nvidia_facts():
    """O que a linha da NVIDIA precisa saber: placa só NVIDIA, onde o usuário pôs GBM_BACKEND, o Hyprland rodando."""
    only=(SYS_MODULE/'nvidia').is_dir() and not (SYS_MODULE/'i915').is_dir() and not (SYS_MODULE/'amdgpu').is_dir()
    base=Path(os.environ.get('XDG_CONFIG_HOME',settings.home()/'.config'))
    sources=[base/'uwsm'/'env']+(sorted((base/'hypr').rglob('*.lua')) if (base/'hypr').is_dir() else [])
    home=str(settings.home())
    mine=next((('~'+str(path)[len(home):] if str(path).startswith(home+'/') else str(path)) for path in sources
               if any('GBM_BACKEND' in line.split('#',1)[0].split('--',1)[0] for line in _text(path).splitlines())),'')
    hyprland=[]
    for comm in Path('/proc').glob('[0-9]*/comm'):
        if _text(comm).strip() == 'Hyprland': hyprland.append(comm.parent.name)
    live=''
    if hyprland:
        try:
            raw=Path(f'/proc/{hyprland[0]}/environ').read_bytes().decode(errors='replace')
            live=dict(item.split('=',1) for item in raw.split('\0') if '=' in item).get('GBM_BACKEND','')
        except OSError:
            pass
    return {'only_nvidia':only,'mine':mine,'hyprland':bool(hyprland),'live':live,'package':'GBM_BACKEND' in _text(PROFILE_D)}


def nvidia_verdict(only_nvidia,mine,hyprland,live,package):
    """(status, nome, detalhe) da linha Ambiente NVIDIA da sessão; a ordem dos testes é a da gravidade."""
    name='Ambiente NVIDIA da sessão'
    missing='o Hyprland não tem GBM_BACKEND; ' if hyprland and not live else ''
    # O bloco do uwsm/env (install.py) só exporta com placa só NVIDIA: fora disso, não ter a variável é o certo.
    if not only_nvidia:
        return 'OK',name,'não é só NVIDIA: não precisa'
    if mine and hyprland and not live:
        return 'FAIL',name,f'GBM_BACKEND em {mine}, mas o Hyprland rodando não tem (entre de novo na sessão) · entre de novo na sessão'
    if package and not mine:
        return 'WARN',name,missing+'ainda vem do cachyos-hypr-noctalia · python3 scripts/install.py --apply e entre de novo na sessão'
    if mine:
        return 'OK',name,f'GBM_BACKEND vem de {mine}'
    return 'FAIL',name,missing+'nem o cachyos-hypr-noctalia · python3 scripts/install.py --apply e entre de novo na sessão'


def nvidia_line():
    return nvidia_verdict(**nvidia_facts())


def installed(names):
    """Quais destes pacotes estão instalados (pacman -Qq, só consulta). Sem pacman, nenhum."""
    if not names:
        return set()
    try:
        out=subprocess.run(['pacman','-Qq',*names],capture_output=True,text=True,timeout=8).stdout
    except (OSError,subprocess.SubprocessError):
        return set()
    return set(out.split())&set(names)


def conflict(dep):
    """Por que a dependência não pode ser resolvida aqui: um pacote que conflita com ela está instalado ('' se nenhum)."""
    found=installed(dep.get('conflicts',[]))
    if not found:
        return ''
    names=' e '.join(sorted(found))
    return f"{names} instalado, que conflita com {dep.get('package') or dep.get('aur')}; o LW não troca: faça à mão, se quiser"


def module_dependencies(module):
    """As dependências de um módulo (ligado ou não), obrigatórias antes, cada uma com onde está ('' = falta).
    key é o pacote (pacman ou AUR) que a resolve, ou '' quando ela é manual."""
    m=modules.load()[0][module]
    found=[]
    # when = "editor=vscode": só conta com essa escolha na config do módulo.
    chosen=settings.section(module) if any('when' in d for d in m.get('dependency',[])) else {}
    for dep in sorted(m.get('dependency',[]),key=lambda d: d.get('optional',False)):
        key,_,value=dep.get('when','=').partition('=')
        if key and str(chosen.get(key))!=value:
            continue
        name=dep.get('command') or dep.get('python') or dep.get('font')
        found.append({'name':' / '.join(name) if isinstance(name,list) else name,'key':dep.get('package') or dep.get('aur') or '',
                      'optional':dep.get('optional',False),'why':dep.get('why',''),'found':located(dep),
                      'package':dep.get('package',''),'aur':dep.get('aur',''),'manual':dep.get('manual',''),
                      'conflict':conflict(dep)})
    return found


def helper():
    """O instalador do AUR que existir (paru antes de yay), ou None."""
    return next((name for name in ('paru','yay') if shutil.which(name)),None)


def not_in_repos(names):
    """Quais destes pacotes o pacman não acha nos repositórios (pacman -Si, só consulta). Esses vão para o AUR:
    o matugen e o waypaper estão no repositório do CachyOS, mas no Arch puro só no AUR."""
    if not names:
        return set()
    try:
        p=subprocess.run(['pacman','-Si',*names],capture_output=True,text=True,timeout=30,
                         env=dict(os.environ,LC_ALL='C'))
    except (OSError,subprocess.SubprocessError):
        return set()
    return set(re.findall(r"package '([^']+)' was not found",p.stderr))&set(names)


def install_plan(deps,picks=None,optional=False):
    """Os comandos exatos para instalar o que falta. picks: só esses pacotes; sem picks, as obrigatórias
    (e as opcionais com optional=True). AUR sem paru/yay e o que é manual ficam em blocked, sem comando."""
    # Com conflito, nunca entra num comando: nem se faltar, nem se marcada.
    missing=[d for d in deps if not d['found'] and not d.get('conflict')]
    clash=list(dict.fromkeys(d['key']+': '+d['conflict'] for d in deps if d.get('conflict')
                             and (picks is None and (optional or not d['optional']) or picks is not None and d['key'] in picks)))
    if picks is None:
        chosen=[d for d in missing if optional or not d['optional']]
    else:
        known={d['key'] for d in deps if d['key']}
        unknown=[p for p in picks if p not in known]
        if unknown:
            raise ValueError('pacote que não é dependência deste módulo: '+', '.join(unknown))
        chosen=[d for d in missing if d['key'] in picks]
    pacman=list(dict.fromkeys(d['package'] for d in chosen if d['package']))
    away=not_in_repos(pacman)
    aur=list(dict.fromkeys([d['aur'] for d in chosen if d['aur']]+[p for p in pacman if p in away]))
    pacman=[p for p in pacman if p not in away]
    tool=helper()
    commands=[['sudo','pacman','-S','--needed',*pacman]] if pacman else []
    blocked=clash
    if aur and tool:
        commands.append([tool,'-S','--needed',*aur])
    elif aur:
        blocked.append('AUR, sem paru nem yay: instale '+' '.join(aur)+' com um deles')
    blocked+=[d['name']+': '+d['manual'] for d in chosen if d['manual']]
    return {'pacman':pacman,'aur':aur,'helper':tool,'commands':commands,'blocked':blocked}


def module_deps(name,picks=None,optional=False):
    """lw modules deps NOME: as dependências do módulo e o plano para o que falta."""
    m=modules.find(name)
    deps=module_dependencies(m['id'])
    return {'module':m['id'],'name':m['name'],'dependencies':deps,'install':install_plan(deps,picks,optional)}


def module_install(name,picks=None,optional=False,yes=False):
    """lw modules install NOME --yes: roda o plano em primeiro plano (o sudo pede a senha no terminal)."""
    if not yes:
        raise ValueError('nada foi instalado: confira antes com lw modules deps '+name+' e repita com --yes')
    data=module_deps(name,picks,optional)
    data['ran']=[]
    for argv in data['install']['commands']:
        code=subprocess.run(argv).returncode
        data['ran'].append({'command':argv,'code':code})
        if code:
            raise RuntimeError(' '.join(argv)+f' saiu com {code}')
    return data


def batch(required=(),picks=(),optional=False):
    """lw modules batch: as dependências de todos os módulos e um plano só para o que foi pedido.
    required: módulos cujas obrigatórias que faltam entram (o instalar.sh pede system); picks: pacotes de
    qualquer módulo. Um comando pacman com tudo do repositório e um paru/yay com tudo do AUR."""
    on=settings.switches()
    asked={modules.find(name)['id'] for name in required}
    found,wanted=[],{}
    for m in modules.load()[0].values():
        deps=module_dependencies(m['id'])
        found.append({'id':m['id'],'name':m['name'],'description':m.get('description',''),'enabled':on[m['id']],
                      'required':bool(m.get('required')),'dependencies':deps})
        for d in deps:
            if d['key'] and (d['key'] in picks or m['id'] in asked and (optional or not d['optional'])):
                wanted.setdefault(d['key'],d)
    known={d['key'] for m in found for d in m['dependencies'] if d['key']}
    unknown=[p for p in picks if p not in known]
    if unknown:
        raise ValueError('pacote que não é dependência de nenhum módulo: '+', '.join(unknown))
    # Pedido de propósito: entra como obrigatória (install_plan só pula opcional sem picks).
    chosen=[dict(d,optional=False) for d in wanted.values()]
    return {'modules':found,'install':install_plan(chosen),
            'packages':sorted(d['key'] for d in chosen if not d['found'] and not d.get('conflict'))}


def batch_install(required=(),picks=(),optional=False,yes=False):
    """lw modules batch --yes: roda o plano em primeiro plano, um comando por vez, e para no primeiro erro.
    Com o VSCode como editor, deixa ele pronto para C e C++ no fim (lw editor prepare)."""
    if not yes:
        raise ValueError('nada foi instalado: confira antes com lw modules batch e repita com --yes')
    data=batch(required,picks,optional)
    data['ran']=[]
    for argv in data['install']['commands']:
        code=subprocess.run(argv).returncode
        data['ran'].append({'command':argv,'code':code})
        if code:
            raise RuntimeError(' '.join(argv)+f' saiu com {code}')
    import editor
    data['editor']=editor.prepare()
    return data


def batch_text(data):
    """O plano do lote (ou o que rodou), para o terminal e para o instalar.sh."""
    plan=data['install']
    if 'ran' in data:
        out=[f"[ {'OK' if r['code'] == 0 else 'FAIL'} ] "+' '.join(r['command']) for r in data['ran']]
    else:
        out=(['Vai instalar: '+' '.join(data['packages'])] if data['packages'] else [])+[' '.join(c) for c in plan['commands']]
    out+=['não instala: '+b for b in plan['blocked']]
    for line in (data.get('editor') or {}).get('lines',[]):
        out.append(line)
    return '\n'.join(out) or 'nada a instalar'


def deps_text(data):
    """As dependências de um módulo e o plano, para o terminal."""
    out=[data['name']]
    for d in data['dependencies']:
        if d['conflict']:
            out.append(f"[ !! ] {d['name']} — conflito · {d['conflict']}")
            continue
        out.append(f"[ {'OK' if d['found'] else '--'} ] {d['name']}"+(' (opcional)' if d['optional'] else '')
                   +' — '+(d['found'] or 'falta · '+d['why']))
    plan=data['install']
    out+=['']+[' '.join(c) for c in plan['commands']]+plan['blocked']
    if not plan['commands'] and not plan['blocked']:
        out.append('nada a instalar')
    return '\n'.join(out)


def install_text(data):
    """O resultado da instalação, para o terminal."""
    return '\n'.join([f"[ {'OK' if r['code'] == 0 else 'FAIL'} ] "+' '.join(r['command']) for r in data['ran']]
                     +data['install']['blocked']) or 'nada a instalar'


def dependencies(add):
    """As dependências de cada módulo ativo, obrigatórias antes, e o pacman do que falta."""
    on=settings.switches()
    missing={False:[],True:[]}
    for m in modules.load()[0].values():
        if not on[m['id']]:
            continue
        for dep in module_dependencies(m['id']):
            optional=dep['optional']
            detail=place=dep['found']
            if dep['conflict']:
                # Achar o comando não basta: ele pode ser o do pacote que conflita (o qs do noctalia-qs).
                add('INFO' if optional else 'FAIL',dep['name'],'conflito · '+dep['conflict'],module=m['id'],optional=optional)
                continue
            if not place:
                # Pacote entra na linha do pacman; AUR e manual dizem o caminho aqui.
                way='AUR: '+dep['aur'] if dep['aur'] else dep['manual']
                detail='falta · '+dep['why']+(' · '+way if way else '')
                if dep['package'] and dep['package'] not in missing[optional]:
                    missing[optional].append(dep['package'])
            add('OK' if place else 'INFO' if optional else 'FAIL',dep['name'],detail,
                module=m['id'],optional=optional)
    extra=[p for p in missing[True] if p not in missing[False]]
    if missing[False]:
        add('WARN','Pacotes obrigatórios','sudo pacman -S --needed '+' '.join(missing[False]))
    if extra:
        add('INFO','Pacotes opcionais','sudo pacman -S --needed '+' '.join(extra))


def inspect(report=None):
    """report, when given, receives each result as soon as it is known (rice doctor --stream)."""
    results=[]
    def add(status,name,detail='',**extra):
        """Guarda um resultado e, no modo --stream, já o envia para quem está ouvindo."""
        results.append({'status':status,'name':name,'detail':str(detail),**extra})
        if report:
            report(results[-1])
    def command(name,args,empty=False):
        """Roda um comando e vira resultado: OK se deu certo. Com empty=True, só é OK se não imprimir nada."""
        try:
            p=subprocess.run([str(x) for x in args],capture_output=True,text=True,timeout=8)
            output=(p.stdout+p.stderr).strip()
            good=p.returncode == 0 and (not output if empty else True)
            add('OK' if good else ('FAIL' if empty and p.returncode == 0 and output else 'WARN'),name,output[:300])
            return good,output
        except (OSError,subprocess.SubprocessError) as exc:
            add('WARN',name,exc)
            return False,''
    command('Versão do Hyprland',['hyprctl','version'])
    command('Erros no Lua do Hyprland',['hyprctl','configerrors'],empty=True)
    hypr=Path.home()/'.config/hypr/hyprland.lua'
    add('OK' if hypr.is_file() and 'rice-appearance' in hypr.read_text() else 'FAIL','Aparência no hyprland.lua',hypr)
    command('Waybar rodando',['pgrep','-u',str(theme.os.getuid()),'-x','waybar'])
    command('Serviços do Noctalia',['noctalia','msg','status'])
    command('Config do Noctalia',['noctalia','config','validate'])
    command('Áudio / PipeWire',['wpctl','status'])
    command('NetworkManager',['systemctl','is-active','NetworkManager'])
    command('Portais do Wayland',['systemctl','--user','is-active','xdg-desktop-portal.service','xdg-desktop-portal-hyprland.service'])
    command('Sessão gráfica do UWSM',['systemctl','--user','is-active','graphical-session.target'])
    try:
        # GBM_BACKEND/EGL_PLATFORM: do ~/.config/uwsm/env, não do pacote cachyos-hypr-noctalia (docs/historico/sem-noctalia.md, S2).
        add(*nvidia_line())
    except Exception as exc:
        add('WARN','Ambiente NVIDIA da sessão',exc)
    command('Bloqueio de tela do Noctalia',['noctalia','msg','config-get','lockscreen'])
    command('Opacidade do Kitty',['kitty','+runpy','from kitty.config import load_config; o=load_config("'+str(Path.home()/'.config/kitty/kitty.conf')+'"); assert o.background_opacity == 0.85; print(o.background_opacity)'])
    command('Sintaxe do Fish',['fish','-n',Path.home()/'.config/fish/config.fish'])
    command('Sintaxe Lua do Neovim',['luac','-p',Path.home()/'.config/nvim/init.lua'])
    wal=Path.home()/'.cache/wal/colors-wal.vim'
    add('OK' if wal.is_file() else 'WARN','Cores do Neovim (pywal.nvim)',wal if wal.is_file() else 'falta; rode lw sync')
    command('Atalhos válidos (Supers)',['python3',theme.ROOT/'extras/supers/Supers','--check'])
    palette=theme.read_palette()
    path=Path(palette.get('wallpaper','/missing'))
    add('OK' if path.is_file() else 'FAIL','Wallpaper da paleta',path)
    try:
        command_ok,current=command('Wallpaper atual',['noctalia','msg','wallpaper-get'])
        if command_ok:
            add('OK' if Path(current).resolve() == path.resolve() else 'WARN','Wallpaper e paleta juntos',current)
        hook=theme.waypaper_settings().get('post_command','')
        add('OK' if 'theme.py' in hook and 'wallpaper' in hook else 'FAIL','Gancho Waypaper / Matugen',hook)
        add('OK' if palette.get('generator','').startswith('matugen') else 'WARN','Gerador da paleta',palette.get('generator'))
        profile_file=theme.STATE/'profile'
        value=profile_file.read_text().strip()
        add('OK' if value in ('minimal','refined') else 'FAIL','Perfil de aparência salvo',value)
    except Exception as exc:
        add('WARN','Configuração adaptativa',exc)
    # GTK and Qt follow the theme only through the files Noctalia regenerates.
    sources={Path.home()/'.config/gtk-3.0/gtk.css':'noctalia.css',Path.home()/'.config/gtk-4.0/gtk.css':'noctalia.css',
             Path.home()/'.config/qt5ct/qt5ct.conf':'colors/noctalia.conf',Path.home()/'.config/qt6ct/qt6ct.conf':'colors/noctalia.conf'}
    imports=lambda text:[line for line in text.splitlines() if line.startswith(('@import','color_scheme_path'))]
    stray=[str(path) for path,expected in sources.items() if path.is_file() and any(expected not in line for line in imports(path.read_text()))]
    add('WARN' if stray else 'OK','Origem do tema GTK / Qt',', '.join(stray) or 'Noctalia')
    try:
        greeter=theme.greeter_status()
        synced=greeter['colors_match'] and greeter['image_match']
        add('OK' if synced or not greeter['staged'] else 'WARN','Sincronia do login',
            ('igual ao tema atual' if synced else 'diferente do tema atual') if greeter['staged'] else 'nada enviado desde o boot')
        add('OK' if greeter['auto_sync'] else 'WARN','Sincronia automática do login','ligada' if greeter['auto_sync'] else 'desligada')
    except Exception as exc:
        add('WARN','Sincronia do login',exc)
    try:
        import lockscreen
        add('OK','Visual do bloqueio (candidato)',lockscreen.validate())
        enabled=(theme.STATE/'lock-enabled').exists()
        add('OK' if enabled else 'WARN','Bloqueio ativado','ativo' if enabled else 'testado neste layout; ainda não ativado' if lockscreen.tested() else 'preparado; faça um bloqueio de teste antes')
    except Exception as exc:
        add('WARN','Visual do bloqueio (candidato)',exc)
    # Manifestos dos módulos e ~/.config/lw/config.toml: com erro vale o padrão.
    bad=settings.problems()
    add('FAIL' if bad else 'OK','Config do LW','; '.join(bad) or (settings.path() if settings.path().exists() else 'padrão'))
    try:
        # Installed copies that drifted from the repository (scripts/install.py fixes them).
        spec=importlib.util.spec_from_file_location('rice_install',theme.ROOT/'scripts/install.py')
        install=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(install)
        pending=[str(path).replace(str(Path.home()),'~') for path in install.plan()]
        add('WARN' if pending else 'OK','Instalado igual ao repo',', '.join(pending) or 'tudo instalado; scripts/install.py mostra os detalhes')
    except Exception as exc:
        add('WARN','Instalado igual ao repo',exc)
    try:
        hashes=json.loads((theme.ROOT/'config/integrity.json').read_text())
        bad=[name for name,digest in hashes.items() if not (theme.ROOT/name).is_file() or hashlib.sha256((theme.ROOT/name).read_bytes()).hexdigest()!=digest]
        add('FAIL' if bad else 'OK','Integridade dos arquivos gerenciados',', '.join(bad) or str(len(hashes))+' arquivos conferem')
    except (OSError,ValueError) as exc:
        add('WARN','Integridade dos arquivos gerenciados',exc)
    dependencies(add)
    return results


def lines(results):
    """Formata os resultados como texto para o terminal: "[ OK ] nome — detalhe", com um título por módulo."""
    found=modules.load()[0]
    out,title=[],None
    for r in results:
        # As checagens da sessão vêm antes dos módulos, sem título; depois deles só o que instalar.
        block=(found[r['module']]['name']+(' — opcionais' if r['optional'] else ' — obrigatórias') if 'module' in r
               else 'INSTALAR' if title else None)
        if block != title:
            out+=['',block]
            title=block
        out.append(f"[ {r['status']} ] {r['name']}"+(' — '+r['detail'] if r['detail'] else ''))
    return out
