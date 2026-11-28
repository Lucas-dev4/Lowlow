"""Módulo DISPOSITIVOS: o que tem na máquina e os testes rápidos (aba HARDWARE)."""
# hardware.py — a lógica da aba HARDWARE (contrato em docs/modulos.md; comandos em cmd_devices.py).
#
# O que é a máquina vem do lscpu, do lspci, do /proc/meminfo, do lsblk e do /sys/class/net, sempre com
# LC_ALL=C. Os testes são programas de fora (sysbench, fio, vkmark, iperf3); o número que eles dão
# vai para ~/.local/share/lw/hardware.json (temp + rename, os últimos 20 de cada teste). A comparação
# é só com os teus resultados anteriores: o LW não tem tabela de outras máquinas.
import json
import os
from pathlib import Path
import re
import time

import settings
from devices import run, which, size_text

PROC = Path('/proc')
SYS = Path('/sys')
KEEP = 20
TIMEOUT = {'cpu': 60, 'ram': 60, 'disk': 120, 'gpu': 300, 'net': 60}


def data_file():
    """~/.local/share/lw/hardware.json: o histórico dos testes."""
    return Path(os.environ.get('XDG_DATA_HOME', settings.home()/'.local'/'share'))/'lw'/'hardware.json'


def history():
    """{teste: [{"at", "value", "unit"}, …]}; arquivo ausente ou quebrado = vazio."""
    try:
        value = json.loads(data_file().read_text()).get('tests', {})
    except (OSError, ValueError, AttributeError):
        return {}
    return {k: v for k, v in value.items() if isinstance(v, list)} if isinstance(value, dict) else {}


def remember(test, value, unit):
    """Acrescenta um resultado ao histórico (temp + rename)."""
    tests = history()
    tests[test] = (tests.get(test, []) + [{'at': int(time.time()), 'value': value, 'unit': unit}])[-KEEP:]
    settings.write(data_file(), json.dumps({'tests': tests}, indent=2, ensure_ascii=False) + '\n')


def gib(n):
    """Bytes → "23.4 GiB" (memória se conta em potências de 2)."""
    return f'{n / 2**30:.1f} GiB' if n else None


def disk_file():
    """O arquivo temporário do fio, na pasta pessoal (é o disco que o teste mede)."""
    return Path(os.environ.get('XDG_CACHE_HOME', settings.home()/'.cache'))/'lw'/'fio-teste.tmp'


# ---- o que é a máquina -----------------------------------------------------------------------

def lscpu():
    """lscpu -J em inglês → {campo sem ':': valor}."""
    ok, text = run('lscpu', '-J')
    try:
        rows = json.loads(text).get('lscpu', []) if ok else []
    except ValueError:
        rows = []
    out = {}
    for r in rows:
        out[r.get('field', '').rstrip(':')] = r.get('data')
        for child in r.get('children') or []:
            out[child.get('field', '').rstrip(':')] = child.get('data')
    return out


def gpus():
    """Placas de vídeo pelo lspci -vmmk: [{'name', 'driver'}]."""
    ok, text = run('lspci', '-vmmk')
    out = []
    for block in (text.split('\n\n') if ok else []):
        fields = dict(re.findall(r'^(\w+):\s*(.*)$', block, re.M))
        if re.search(r'VGA|3D|Display', fields.get('Class', '')):
            out.append({'name': f"{fields.get('Vendor', '')} {fields.get('Device', '')}".strip(), 'driver': fields.get('Driver')})
    return out


def meminfo():
    """/proc/meminfo em bytes."""
    out = {}
    try:
        for line in (PROC/'meminfo').read_text().splitlines():
            m = re.match(r'(\w+):\s+(\d+) kB', line)
            if m:
                out[m.group(1)] = int(m.group(2)) * 1024
    except OSError:
        pass
    return out


def disks():
    """Discos fixos (sem os removíveis nem os zram)."""
    ok, text = run('lsblk', '-J', '-b', '-d', '-o', 'NAME,MODEL,SIZE,ROTA,TRAN,RM,TYPE')
    try:
        found = json.loads(text).get('blockdevices', []) if ok else []
    except ValueError:
        found = []
    return [d for d in found if d.get('type') == 'disk' and not d.get('rm') and not d.get('name', '').startswith(('zram', 'loop'))]


def nets():
    """Placas de rede ligadas: nome, tipo e velocidade (o que o kernel informa)."""
    out = []
    base = SYS/'class/net'
    for nic in sorted(base.iterdir()) if base.is_dir() else []:
        if nic.name == 'lo' or not (nic/'device').exists():
            continue
        read = lambda f: (nic/f).read_text().strip() if (nic/f).is_file() else ''
        try:
            speed = int(read('speed'))
        except (OSError, ValueError):
            speed = None
        out.append({'name': nic.name, 'wifi': (nic/'wireless').exists(), 'up': read('operstate') == 'up',
                    'speed': speed if speed and speed > 0 else None})
    return out


# ---- os testes ---------------------------------------------------------------------------------

def threads():
    """Quantos núcleos lógicos (os de lscpu, senão os do os)."""
    try:
        return int(lscpu().get('CPU(s)') or 0) or os.cpu_count() or 1
    except ValueError:
        return os.cpu_count() or 1


def commands():
    """{teste: (programa, argumentos, unidade)}. O de rede só existe com iperf_server na config."""
    server = settings.get('devices', 'iperf_server')
    out = {'cpu': ('sysbench', ['sysbench', 'cpu', f'--threads={threads()}', '--time=5', 'run'], 'eventos/s'),
           'ram': ('sysbench', ['sysbench', 'memory', '--memory-total-size=10G', '--time=5', 'run'], 'MiB/s'),
           'disk': ('fio', ['fio', '--name=lw', f'--filename={disk_file()}', '--rw=read', '--bs=1M', '--size=512M',
                            '--direct=1', '--output-format=json'], 'MB/s'),
           'gpu': ('vkmark', ['vkmark'], 'pontos'),
           'net': ('iperf3', ['iperf3', '-c', server or 'SERVIDOR', '-t', '5', '-J'], 'Mb/s')}
    return out


PACKAGES = {'sysbench': 'sysbench', 'fio': 'fio', 'vkmark': 'vkmark', 'iperf3': 'iperf3'}


def parse(test, text):
    """O número que interessa na saída de cada teste."""
    if test == 'cpu':
        m = re.search(r'events per second:\s*([\d.]+)', text)
        return round(float(m.group(1)), 1) if m else None
    if test == 'ram':
        m = re.search(r'([\d.]+) MiB/sec', text)
        return round(float(m.group(1)), 1) if m else None
    if test == 'gpu':
        m = re.search(r'vkmark Score:\s*(\d+)', text)
        return int(m.group(1)) if m else None
    try:
        data = json.loads(text[text.find('{'):]) if '{' in text else {}
    except ValueError:
        return None
    if test == 'disk':
        bw = ((data.get('jobs') or [{}])[0].get('read') or {}).get('bw')        # KiB/s
        return round(bw * 1024 / 1e6, 1) if bw else None
    if test == 'net':
        bits = (((data.get('end') or {}).get('sum_received') or {}).get('bits_per_second'))
        return round(bits / 1e6, 1) if bits else None
    return None


def summary(test, unit):
    """Último, melhor e os 5 mais recentes de um teste."""
    past = history().get(test, [])
    values = [p['value'] for p in past if isinstance(p.get('value'), (int, float))]
    return {'last': past[-1] if past else None, 'best': max(values) if values else None, 'recent': past[-5:]}


def item(ident, name, model, info, test=None):
    """Uma linha da lista, com o teste e o histórico dele."""
    out = {'id': ident, 'name': name, 'model': model or '—', 'info': [list(i) for i in info if i[1] not in (None, '')]}
    if test:
        program, argv, unit = commands()[test]
        ready = bool(which(program))
        note = '' if ready else f'precisa do {PACKAGES[program]}'
        if test == 'net' and not settings.get('devices', 'iperf_server'):
            ready, note = False, 'defina iperf_server em [devices] no ~/.config/lw/config.toml (um iperf3 -s na rede)'
        out['test'] = dict({'id': test, 'command': ' '.join(argv), 'unit': unit, 'ready': ready, 'note': note},
                           **summary(test, unit))
    return out


def info():
    """lw hw info: CPU, GPU, RAM, disco e rede, cada um com o teste dele."""
    cpu = lscpu()
    cores = None
    try:
        cores = int(cpu.get('Core(s) per socket')) * int(cpu.get('Socket(s)') or 1)
    except (TypeError, ValueError):
        pass
    mhz = lambda k: f"{float(cpu[k]) / 1000:.1f} GHz" if cpu.get(k) else None
    items = [item('cpu', 'CPU', cpu.get('Model name'),
                  [('núcleos', f"{cores}c/{cpu.get('CPU(s)')}t" if cores else cpu.get('CPU(s)')),
                   ('clock', ' / '.join(x for x in (mhz('CPU min MHz'), mhz('CPU max MHz')) if x)),
                   ('cache L3', cpu.get('L3 cache'))], 'cpu')]
    cards = gpus()
    items.append(item('gpu', 'GPU', ' + '.join(g['name'] for g in cards) or None,
                      [('driver', ', '.join(g['driver'] for g in cards if g['driver']))], 'gpu'))
    mem = meminfo()
    items.append(item('ram', 'RAM', gib(mem.get('MemTotal')),
                      [('em uso', gib(mem['MemTotal'] - mem['MemAvailable']) if 'MemAvailable' in mem and 'MemTotal' in mem else None),
                       ('swap', gib(mem.get('SwapTotal')))], 'ram'))
    fixed = disks()
    try:
        st = os.statvfs(settings.home())
        free = size_text(st.f_bavail * st.f_frsize)
    except OSError:
        free = None
    items.append(item('disk', 'DISCO', ' + '.join(f"{(d.get('model') or d['name']).strip()} {size_text(d.get('size'))}" for d in fixed) or None,
                      [('tipo', ', '.join(f"{d['name']}: " + ('NVMe' if (d.get('tran') == 'nvme' or d['name'].startswith('nvme')) else 'HD' if d.get('rota') else 'SSD')
                                         for d in fixed)),
                       ('livre na pasta pessoal', free), ('o teste lê', '512 MB em ~/.cache/lw (apaga no fim)')], 'disk'))
    cards = nets()
    items.append(item('net', 'REDE', ', '.join(f"{n['name']} ({'Wi-Fi' if n['wifi'] else 'cabo'})" for n in cards) or None,
                      [('ligada', ', '.join(n['name'] for n in cards if n['up'])),
                       ('velocidade', ', '.join(f"{n['name']}: {n['speed']} Mb/s" for n in cards if n['speed'])),
                       ('servidor', settings.get('devices', 'iperf_server'))], 'net'))
    return {'items': items}


def test(ident):
    """lw hw test ID: roda o teste, guarda o número e compara com os anteriores."""
    known = commands()
    if ident not in known:
        raise ValueError('teste desconhecido: ' + ident + ' (cpu, ram, disk, gpu, net)')
    program, argv, unit = known[ident]
    if not which(program):
        raise FileNotFoundError(f'{program} não instalado: sudo pacman -S {PACKAGES[program]}')
    if ident == 'net' and not settings.get('devices', 'iperf_server'):
        raise ValueError('sem servidor: defina iperf_server em [devices] no ~/.config/lw/config.toml')
    before = summary(ident, unit)
    if ident == 'disk':
        disk_file().parent.mkdir(parents=True, exist_ok=True)
    try:
        ok, text = run(*argv, timeout=TIMEOUT[ident])
    finally:
        if ident == 'disk':
            disk_file().unlink(missing_ok=True)
    value = parse(ident, text) if ok else None
    if value is None:
        last = text.strip().splitlines()[-1] if text.strip() else 'sem saída'
        raise RuntimeError(f'{program} não deu resultado: {last[:160]}')
    remember(ident, value, unit)
    return {'id': ident, 'value': value, 'unit': unit, 'previous': before['last'], 'best': before['best'],
            'recent': history().get(ident, [])[-5:]}
