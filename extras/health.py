"""Módulo DISPOSITIVOS: como a máquina anda agora (aba HARDWARE): uso, temperatura e saúde dos discos."""
# health.py — a lógica do AO VIVO e dos DISCOS da aba HARDWARE (contrato em docs/modulos.md; comandos
# em cmd_devices.py). Tudo é leitura e nada pede root:
#
# - uso de CPU: duas leituras do /proc/stat (0,5 s); RAM e swap: /proc/meminfo;
# - temperatura: /sys/class/hwmon (coretemp/k10temp na CPU, amdgpu na GPU, nvme/drivetemp nos discos);
#   a NVIDIA não tem hwmon, então vem do nvidia-smi, mas só se a placa estiver acordada (num notebook
#   híbrido, chamar o nvidia-smi acorda a placa e gasta bateria);
# - saúde dos discos: o registro que o smartd (rodando como root, em segundo plano) grava a cada ciclo
#   com `-A /var/lib/smartmontools/` (um CSV por disco, legível por todos). O LW nunca chama o smartctl.
#
# A "linha de base" de cada disco (a pior saúde já aceita e os contadores de defeito) fica em
# ~/.local/share/lw/disks.json (temp + rename); a saúde piorou = está pior que a linha de base. O
# `lw hw ack DISCO` aceita o estado atual como nova base. O `lw hw check --notify` manda o aviso pelo
# notify-send uma vez por problema.
import json
import os
from pathlib import Path
import re
import subprocess
import time

import settings
from devices import run, which, size_text

PROC = Path('/proc')
SYS = Path('/sys')
RANK = {'boa': 0, 'atenção': 1, 'ruim': 2}
STALE = 3 * 3600            # registro do smartd mais velho que isso: o smartd parou?
# Atributos ATA que contam defeito (o valor bruto deveria ser zero).
ATA_DEFECTS = {5: 'setores realocados', 196: 'realocações', 197: 'setores pendentes',
               198: 'setores incorrigíveis', 187: 'erros incorrigíveis'}
# Atributos ATA de vida útil (o normalizado vai de 100 a 0), na ordem de preferência.
ATA_LIFE = (231, 233, 177, 169, 202)


def data_file():
    """~/.local/share/lw/disks.json: a linha de base de cada disco e os avisos já mandados."""
    return Path(os.environ.get('XDG_DATA_HOME', settings.home()/'.local'/'share'))/'lw'/'disks.json'


def memory():
    """O que foi guardado; ausente ou quebrado = vazio."""
    try:
        value = json.loads(data_file().read_text())
    except (OSError, ValueError):
        return {'disks': {}, 'notified': []}
    if not isinstance(value, dict):
        return {'disks': {}, 'notified': []}
    disks = value.get('disks') if isinstance(value.get('disks'), dict) else {}
    notified = value.get('notified') if isinstance(value.get('notified'), list) else []
    return {'disks': disks, 'notified': notified}


def save(value):
    settings.write(data_file(), json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def limit(name):
    """O limite de temperatura da config (°C); valor estranho cai no padrão do manifesto."""
    value = settings.get('devices', name + '_temp_limit')
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else None


# ---- sensores (hwmon) --------------------------------------------------------------------------

def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''


def hwmons():
    """[(nome, pasta)] dos sensores do kernel."""
    base = SYS/'class/hwmon'
    return [(read(h/'name'), h) for h in sorted(base.iterdir())] if base.is_dir() else []


def temps(folder):
    """{rótulo: °C} de um hwmon (temp1 sem rótulo vira "temp1")."""
    out = {}
    for f in sorted(folder.glob('temp*_input')):
        try:
            value = int(read(f)) / 1000
        except ValueError:
            continue
        key = f.name[:-len('_input')]
        out[read(folder/(key + '_label')) or key] = round(value, 1)
    return out


def cpu_temp():
    """A temperatura da CPU: o pacote (Intel) ou o Tctl/Tdie (AMD); senão a maior."""
    for name, folder in hwmons():
        if name in ('coretemp', 'k10temp', 'zenpower', 'cpu_thermal'):
            found = temps(folder)
            for key in ('Package id 0', 'Tctl', 'Tdie', 'temp1'):
                if key in found:
                    return found[key]
            if found:
                return max(found.values())
    return None


def nvidia_awake():
    """A placa NVIDIA está acordada? (runtime PM "suspended" = dormindo: não acordar só para ler)."""
    base = SYS/'bus/pci/devices'
    for dev in sorted(base.iterdir()) if base.is_dir() else []:
        if read(dev/'vendor') == '0x10de' and read(dev/'class').startswith('0x03'):
            return read(dev/'power/runtime_status') != 'suspended'
    return None


def gpu():
    """{'temp', 'usage', 'source', 'note'} da placa de vídeo, ou None sem sensor."""
    for name, folder in hwmons():
        if name in ('amdgpu', 'radeon', 'nouveau'):
            found = temps(folder)
            busy = read(folder/'device/gpu_busy_percent')
            return {'temp': found.get('edge', next(iter(found.values()), None)),
                    'usage': int(busy) if busy.isdigit() else None, 'source': name, 'note': ''}
    awake = nvidia_awake()
    if awake is False:
        return {'temp': None, 'usage': None, 'source': 'nvidia', 'note': 'dormindo (economia de energia)'}
    if awake and which('nvidia-smi'):
        ok, text = run('nvidia-smi', '--query-gpu=temperature.gpu,utilization.gpu', '--format=csv,noheader,nounits')
        m = re.match(r'\s*([\d.]+)\s*,\s*(\d+)', text) if ok else None
        if m:
            return {'temp': round(float(m.group(1)), 1), 'usage': int(m.group(2)), 'source': 'nvidia', 'note': ''}
        return {'temp': None, 'usage': None, 'source': 'nvidia', 'note': 'nvidia-smi não respondeu'}
    if awake:
        return {'temp': None, 'usage': None, 'source': 'nvidia', 'note': 'precisa do nvidia-smi (nvidia-utils)'}
    return None


def disk_temps():
    """{disco: °C} pelo hwmon: o nvme (Composite) e o drivetemp (SATA, se o módulo estiver carregado)."""
    out = {}
    for name, folder in hwmons():
        if name not in ('nvme', 'drivetemp'):
            continue
        device = folder/'device'
        found = temps(folder)
        value = found.get('Composite', next(iter(found.values()), None))
        if value is None:
            continue
        if name == 'nvme':
            disks = [p.name for p in device.glob('nvme*n*') if re.fullmatch(r'nvme\d+n\d+', p.name)]
        else:
            disks = [p.name for p in (device/'block').glob('*')]
        for disk in disks:
            out[disk] = value
    return out


# ---- uso ao vivo -----------------------------------------------------------------------------

def cpu_times():
    """{cpu: (ocupado, total)} do /proc/stat."""
    out = {}
    for line in read(PROC/'stat').splitlines():
        parts = line.split()
        if not parts or not re.fullmatch(r'cpu\d*', parts[0]):
            continue
        values = [int(v) for v in parts[1:9] if v.isdigit()]
        if len(values) < 4:
            continue
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        out[parts[0]] = (sum(values) - idle, sum(values))
    return out


def cpu_usage(interval=0.5):
    """(total %, [% por núcleo]) entre duas leituras do /proc/stat."""
    first = cpu_times()
    time.sleep(interval)
    second = cpu_times()
    def pct(key):
        if key not in first or key not in second:
            return None
        busy, total = (second[key][0] - first[key][0]), (second[key][1] - first[key][1])
        return round(100 * busy / total, 1) if total > 0 else 0.0
    cores = sorted((k for k in second if k != 'cpu'), key=lambda k: int(k[3:]))
    return pct('cpu'), [pct(k) for k in cores]


def meminfo():
    out = {}
    for line in read(PROC/'meminfo').splitlines():
        m = re.match(r'(\w+):\s+(\d+) kB', line)
        if m:
            out[m.group(1)] = int(m.group(2)) * 1024
    return out


def gib(n):
    return round(n / 2**30, 1) if n is not None else None


def hot(alerts, what, value, name):
    """Acrescenta o alerta de temperatura se passou do limite."""
    top = limit(name)
    if value is not None and top is not None and value >= top:
        alerts.append({'id': f'temp:{what}', 'level': 'ruim', 'text': f'{what} a {value:.0f} °C (limite {top:.0f} °C)'})


def live():
    """lw hw live: CPU e RAM agora, e as temperaturas (CPU, GPU, discos), com os alertas de limite."""
    total, cores = cpu_usage()
    mem = meminfo()
    used = mem['MemTotal'] - mem['MemAvailable'] if 'MemTotal' in mem and 'MemAvailable' in mem else None
    swap_used = mem['SwapTotal'] - mem.get('SwapFree', 0) if mem.get('SwapTotal') else None
    alerts = []
    ctemp = cpu_temp()
    hot(alerts, 'CPU', ctemp, 'cpu')
    card = gpu()
    if card:
        hot(alerts, 'GPU', card['temp'], 'gpu')
    drives = disk_temps()
    for disk, value in sorted(drives.items()):
        hot(alerts, disk, value, 'disk')
    return {'cpu': {'usage': total, 'cores': cores, 'temp': ctemp, 'limit': limit('cpu')},
            'ram': {'used': gib(used), 'total': gib(mem.get('MemTotal')),
                    'percent': round(100 * used / mem['MemTotal'], 1) if used is not None and mem['MemTotal'] else None},
            'swap': {'used': gib(swap_used), 'total': gib(mem.get('SwapTotal'))},
            'gpu': dict(card, limit=limit('gpu')) if card else None,
            'disks': [{'name': d, 'temp': v} for d, v in sorted(drives.items())], 'disk_limit': limit('disk'),
            'alerts': alerts}


# ---- discos: lsblk + o registro do smartd -------------------------------------------------------

def smartd_dir():
    return Path(os.path.expanduser(str(settings.get('devices', 'smartd_dir') or '/var/lib/smartmontools')))


def smartd_active():
    """O serviço smartd está rodando? (None: sem systemctl para perguntar)."""
    if not which('systemctl'):
        return None
    ok, text = run('systemctl', 'is-active', 'smartd')
    return text.strip() == 'active'


def clean(text):
    """Como o smartd monta o nome do arquivo: o que não é letra, número, ponto ou traço vira _."""
    return re.sub(r'[^A-Za-z0-9.\-]', '_', (text or '').strip())


def last_line(path):
    """A última linha de um arquivo que só cresce (lê só o fim)."""
    try:
        with open(path, 'rb') as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 8192))
            lines = [l for l in f.read().decode(errors='replace').splitlines() if l.strip()]
    except OSError:
        return ''
    return lines[-1] if lines else ''


def parse_line(line):
    """Uma linha do attrlog → (quando, {nome ou id: [valores]})."""
    fields = line.split('\t')
    try:
        at = time.mktime(time.strptime(fields[0].strip(), '%Y-%m-%d %H:%M:%S'))
    except (ValueError, IndexError, OverflowError):
        return None, {}
    values = {}
    for item in fields[1:]:
        parts = item.strip().rstrip(';').split(';')
        if len(parts) >= 2 and parts[0]:
            values[parts[0]] = parts[1:]
    return at, values


def number(text):
    try:
        return int(str(text).strip())
    except (TypeError, ValueError):
        return None


def ata(values):
    """O que interessa de um disco SATA (atributos "id;normalizado;bruto")."""
    attrs = {}
    for key, parts in values.items():
        k = number(key)
        if k is not None and len(parts) >= 2:
            attrs[k] = (number(parts[0]), number(parts[1]))
    defects = {ATA_DEFECTS[k]: attrs[k][1] for k in ATA_DEFECTS if k in attrs and attrs[k][1] is not None}
    wear = None
    for k in ATA_LIFE:
        if k in attrs and attrs[k][0] is not None and 0 <= attrs[k][0] <= 100:
            wear = 100 - attrs[k][0]
            break
    temp = None
    for k in (194, 190):
        if k in attrs and attrs[k][1] is not None:
            temp = float(attrs[k][1] & 0xFF)          # o bruto guarda mínima/máxima nos bytes de cima
            break
    hours = attrs[9][1] & 0xFFFFFFFF if 9 in attrs and attrs[9][1] is not None else None
    return {'temp': temp, 'wear': wear, 'spare': None, 'hours': hours, 'defects': defects, 'critical': 0}


def nvme(values):
    """O que interessa de um NVMe (pares "nome;valor"; o nome é comparado sem traço nem maiúscula)."""
    by = {re.sub(r'[^a-z]', '', k.lower()): number(v[0]) for k, v in values.items() if v}
    pick = lambda *names: next((by[n] for n in names if by.get(n) is not None), None)
    temp = pick('temperature', 'compositetemperature', 'temp')
    if temp is not None and temp > 200:
        temp -= 273                                   # o NVMe informa em kelvin
    defects = {}
    for key, label in (('mediaerrors', 'erros de mídia'), ('mediaanddataintegrityerrors', 'erros de mídia')):
        if by.get(key) is not None:
            defects[label] = by[key]
    return {'temp': float(temp) if temp is not None else None, 'wear': pick('percentageused', 'percentused'),
            'spare': pick('availablespare'), 'spare_min': pick('availablesparethreshold'),
            'hours': pick('poweronhours'), 'defects': defects, 'critical': pick('criticalwarning') or 0}


def judge(info):
    """(saúde, [motivos]) a partir dos números; o smartd não grava o PASSED/FAILED no registro."""
    bad, warn = [], []
    if info.get('critical'):
        bad.append(f"aviso crítico do NVMe ({info['critical']})")
    spare, spare_min = info.get('spare'), info.get('spare_min')
    if spare is not None and spare_min is not None and spare <= spare_min:
        bad.append(f'reserva no fim ({spare}%)')
    wear = info.get('wear')
    if wear is not None and wear >= 90:
        bad.append(f'desgaste {wear}%')
    elif wear is not None and wear >= 70:
        warn.append(f'desgaste {wear}%')
    for label, value in info.get('defects', {}).items():
        if value and value >= 100:
            bad.append(f'{label}: {value}')
        elif value:
            warn.append(f'{label}: {value}')
    return ('ruim' if bad else 'atenção' if warn else 'boa'), bad + warn


def smart_file(disk, files):
    """O CSV do smartd deste disco: o nome tem MODELO-SÉRIE."""
    serial = clean(disk.get('serial'))
    if not serial:
        return None
    found = [f for f in files if serial in f.name]
    return max(found, key=lambda f: f.stat().st_mtime) if found else None


def block_disks():
    ok, text = run('lsblk', '-J', '-b', '-o', 'NAME,MODEL,SERIAL,SIZE,ROTA,TRAN,TYPE,RM,MOUNTPOINTS,FSSIZE,FSUSED,FSAVAIL')
    try:
        found = json.loads(text).get('blockdevices', []) if ok else []
    except ValueError:
        found = []
    return [d for d in found if d.get('type') == 'disk' and not d.get('rm') and not d.get('name', '').startswith(('zram', 'loop'))]


def space(disk):
    """O espaço de cada partição montada do disco (uma linha por sistema de arquivos)."""
    out, seen = [], set()
    def walk(node):
        mounts = [m for m in (node.get('mountpoints') or []) if m and m.startswith('/')]
        if mounts and node.get('fssize') and node.get('name') not in seen:
            seen.add(node.get('name'))
            size, used = node['fssize'], node.get('fsused') or 0
            out.append({'part': node.get('name'), 'mount': sorted(mounts, key=len)[0], 'size': size_text(size),
                        'used': size_text(used), 'free': size_text(node.get('fsavail')),
                        'percent': round(100 * used / size, 1) if size else None})
        for child in node.get('children') or []:
            walk(child)
    walk(disk)
    return out


def disks():
    """lw hw disks: cada disco com espaço, temperatura, desgaste e saúde; os alertas; o estado do smartd."""
    folder = smartd_dir()
    files = sorted(folder.glob('*.csv')) if folder.is_dir() else []
    readable = [f for f in files if os.access(f, os.R_OK)]
    active = smartd_active()
    saved = memory()
    live_temps = disk_temps()
    now = time.time()
    out, alerts = [], []
    for d in block_disks():
        name = d['name']
        kind = 'NVMe' if d.get('tran') == 'nvme' or name.startswith('nvme') else 'HD' if d.get('rota') else 'SSD'
        row = {'name': name, 'model': (d.get('model') or '').strip() or name, 'serial': d.get('serial') or '',
               'kind': kind, 'size': size_text(d.get('size')), 'space': space(d), 'temp': live_temps.get(name),
               'wear': None, 'spare': None, 'hours': None, 'health': 'sem dados', 'reasons': [], 'updated': None,
               'stale': False, 'worse': False, 'baseline': None}
        source = smart_file(d, readable)
        at, values = parse_line(last_line(source)) if source else (None, {})
        if values:
            info = nvme(values) if source.name.endswith('.nvme.csv') else ata(values)
            health, reasons = judge(info)
            row.update(wear=info['wear'], spare=info['spare'], hours=info['hours'], health=health, reasons=reasons,
                       updated=int(at), stale=now - at > STALE)
            if row['temp'] is None:
                row['temp'] = info['temp']
            key = row['serial'] or name
            base = saved['disks'].get(key)
            if not isinstance(base, dict):
                base = {'health': health, 'defects': info['defects'], 'at': int(now)}
                saved['disks'][key] = base
                save(saved)
            grew = [f'{k}: {base.get("defects", {}).get(k, 0)} → {v}' for k, v in info['defects'].items()
                    if isinstance(v, int) and v > (base.get('defects', {}).get(k) or 0)]
            if RANK.get(health, 0) > RANK.get(base.get('health'), 0) or grew:
                row['worse'] = True
                text = f"{name}: saúde piorou ({base.get('health')} → {health})" if RANK.get(health, 0) > RANK.get(base.get('health'), 0) \
                       else f"{name}: " + ', '.join(grew)
                alerts.append({'id': f'worse:{key}:{health}:' + ','.join(grew), 'level': 'ruim' if health == 'ruim' else 'atenção',
                               'text': text + ' · lw hw ack ' + name + ' aceita'})
            elif health == 'ruim':
                alerts.append({'id': f'bad:{key}', 'level': 'ruim', 'text': f"{name}: saúde ruim ({', '.join(reasons)})"})
            row['baseline'] = base.get('health')
        hot(alerts, name, row['temp'], 'disk')
        for s in row['space']:
            if s['percent'] is not None and s['percent'] >= 95:
                alerts.append({'id': f"full:{s['part']}", 'level': 'atenção', 'text': f"{s['mount']} com {s['percent']:.0f}% usado"})
        out.append(row)
    note = ''
    if not which('smartctl') and not files:
        note = 'sem smartmontools: sudo pacman -S smartmontools (e ative o smartd: veja o README do DISPOSITIVOS)'
    elif not files:
        note = (f'o smartd não grava o registro em {folder}/: ' if active else 'o smartd não está rodando: ') + \
               'veja "saúde dos discos" no README do DISPOSITIVOS'
    elif files and not readable:
        note = f'sem permissão de leitura em {folder}/'
    elif active is False:
        note = 'o smartd parou: os números são da última vez que ele rodou'
    return {'disks': out, 'alerts': alerts, 'smartd': {'active': active, 'dir': str(folder), 'files': len(readable), 'note': note}}


def ack(name):
    """lw hw ack DISCO: aceita a saúde e os contadores de agora como a nova linha de base."""
    found = disks()
    row = next((d for d in found['disks'] if d['name'] == name or d['serial'] == name), None)
    if row is None:
        raise ValueError('disco desconhecido: ' + name + ' (' + ', '.join(d['name'] for d in found['disks']) + ')')
    if row['health'] == 'sem dados':
        raise ValueError(f'{name}: sem dados do smartd para aceitar')
    folder = smartd_dir()
    source = smart_file(row, sorted(folder.glob('*.csv')))
    _, values = parse_line(last_line(source))
    info = nvme(values) if source.name.endswith('.nvme.csv') else ata(values)
    saved = memory()
    saved['disks'][row['serial'] or name] = {'health': row['health'], 'defects': info['defects'], 'at': int(time.time())}
    save(saved)
    return {'disk': name, 'health': row['health'], 'done': f'{name}: linha de base agora é "{row["health"]}"'}


def check(notify=False):
    """lw hw check [--notify]: todos os alertas; com --notify, manda o aviso só dos que ainda não foram."""
    alerts = []
    for a in live()['alerts'] + disks()['alerts']:          # a temperatura do disco vem nos dois
        if a['id'] not in {b['id'] for b in alerts}:
            alerts.append(a)
    sent = []
    if notify:
        saved = memory()
        new = [a for a in alerts if a['id'] not in saved['notified']]
        if new and which('notify-send'):
            for a in new:
                urgency = 'critical' if a['level'] == 'ruim' else 'normal'
                subprocess.run(['notify-send', '-a', 'LW', '-u', urgency, 'DISPOSITIVOS', a['text']],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
                sent.append(a['id'])
        # Só lembra os que ainda valem: o mesmo problema que some e volta avisa de novo.
        saved['notified'] = [i for i in saved['notified'] if i in {a['id'] for a in alerts}] + sent
        save(saved)
    return {'alerts': alerts, 'sent': sent}


# ---- btop -------------------------------------------------------------------------------------

BTOP = ['kitty', '--class', 'lw-btop', '--title', 'btop', '-e', 'btop']


def btop():
    """lw hw btop: abre o btop num kitty flutuante (a regra da classe lw-btop está no rice-integration.lua)."""
    for program, package in (('kitty', 'kitty'), ('btop', 'btop')):
        if not which(program):
            raise FileNotFoundError(f'{program} não instalado: sudo pacman -S {package}')
    subprocess.Popen(BTOP, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return {'done': 'btop aberto', 'command': ' '.join(BTOP)}
