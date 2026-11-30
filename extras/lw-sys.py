#!/usr/bin/env python3
"""Módulos CPU, RAM e GPU da Waybar: texto curto na barra e tooltip detalhado em markup Pango.

  lw-sys.py cpu [segundos]   fluxo para "custom/cpu" (uma linha JSON por ciclo; padrão 2 s)
  lw-sys.py ram [segundos]   fluxo para "custom/ram" (padrão 2 s)
  lw-sys.py gpu [segundos]   fluxo para "custom/gpu" (padrão 3 s; só NVIDIA, pelo nvidia-smi)
"""
# lw-sys.py — os módulos custom/cpu, custom/ram e custom/gpu de config/waybar/config.jsonc.
# Os módulos nativos cpu/memory da Waybar não têm temperatura nem lista de processos no tooltip,
# então este script roda contínuo (um processo por módulo) e guarda a leitura anterior para calcular
# uso por núcleo e por processo sem precisar dormir no meio do ciclo.
#
# Lê /proc e /sys direto (os leitores vêm de health.py). A GPU vem do nvidia-smi, mas só com a placa
# acordada: se o runtime PM disser "suspended", o script não chama nada. Sem placa NVIDIA (ou sem
# nvidia-smi), o módulo GPU imprime texto vazio e sai — a Waybar esconde módulo vazio.
#
# Cores: nada fixo. Vêm do palette.json que o theme.py gera a partir do wallpaper (relidas quando ele
# muda); o acento é o mesmo bar_accent que pinta a borda do tooltip no style.css.
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from health import cpu_temp, cpu_times, meminfo, nvidia_awake, read  # noqa: E402

PALETTE = Path(os.environ.get('RICE_THEME_STATE', Path.home()/'.local/state/rice-minimal/theme'))/'current/palette.json'
# Reserva quando o tema ainda não foi gerado (as cores do protótipo).
FALLBACK = {'accent': '#e0965f', 'muted': '#888888', 'ok': '#b8bb26', 'mid': '#e0965f', 'hot': '#ea6962'}
TEMP_OK, TEMP_MID = 70, 85          # verde até 70°, laranja até 85°, vermelho acima
WIDTH = 22                          # largura das barras de bloco
RULE = '─' * 30
SPARK = '▁▂▃▄▅▆▇█'
CLK_TCK = os.sysconf('SC_CLK_TCK')
NCPU = os.cpu_count() or 1
PAGE = os.sysconf('SC_PAGE_SIZE')


# ---- cores e markup ---------------------------------------------------------------------------

_colors = {'mtime': None, 'value': dict(FALLBACK)}


def colors():
    """{accent, muted, ok, mid, hot} do tema atual; relê o palette.json só quando ele muda."""
    try:
        mtime = PALETTE.stat().st_mtime
    except OSError:
        return _colors['value']
    if mtime != _colors['mtime']:
        try:
            c = json.loads(PALETTE.read_text()).get('colors', {})
        except (OSError, ValueError):
            c = {}
        _colors['value'] = {'accent': c.get('bar_accent') or c.get('accent') or FALLBACK['accent'],
                            'muted': c.get('muted') or FALLBACK['muted'],
                            'ok': c.get('green') or FALLBACK['ok'],
                            'mid': c.get('yellow') or FALLBACK['mid'],
                            'hot': c.get('red') or FALLBACK['hot']}
        _colors['mtime'] = mtime
    return _colors['value']


def span(text, color=None, alpha=None, bold=False):
    attrs = ''
    if color:
        attrs += f" foreground='{color}'"
    if alpha:
        attrs += f" alpha='{alpha}'"
    if bold:
        attrs += " weight='bold'"
    return f'<span{attrs}>{text}</span>' if attrs else text


def dim(text, alpha=None):
    return span(text, colors()['muted'], alpha)


def label(name):
    return dim(f'{name:<6}')


def level(temp):
    """'ok' | 'mid' | 'hot' pela temperatura (None = ok)."""
    if temp is None or temp <= TEMP_OK:
        return 'ok'
    return 'mid' if temp <= TEMP_MID else 'hot'


def temp_text(temp):
    if temp is None:
        return dim('—')
    lv = level(temp)
    return span(f'{temp:.0f}°C', colors()[lv], bold=lv == 'hot')


def blocks(pct, width=WIDTH):
    full = max(0, min(width, round((pct or 0) / 100 * width)))
    c = colors()
    return (span('█' * full, c['accent']) if full else '') + span('█' * (width - full), c['muted'], '25%')


def header(name, detail):
    return span(name, colors()['accent'], bold=True) + '  ' + dim(html.escape(detail))


def footer(click):
    return [dim(RULE, '50%'), dim(f'clique: {click}', '75%')]


def bar_text(text, temp):
    """Texto da barra: cor do CSS no normal; laranja/vermelho do tema quando esquenta."""
    lv = level(temp)
    return text if lv == 'ok' else span(text, colors()[lv], bold=lv == 'hot')


def emit(text, tooltip, cls, pct=None):
    out = {'text': text, 'tooltip': tooltip, 'class': cls}
    if pct is not None:
        out['percentage'] = round(pct)
    print(json.dumps(out, ensure_ascii=False), flush=True)


# ---- processos --------------------------------------------------------------------------------

_names = {}


def proc_name(pid, start, comm):
    """Nome do programa: o executável (firefox, e não "Isolated Web Co"); senão o comm."""
    key = (pid, start)
    if key not in _names:
        try:
            name = os.path.basename(os.readlink(f'/proc/{pid}/exe')).removesuffix(' (deleted)')
        except OSError:
            name = comm
        # executável com nome de versão ("2.1.332") não diz nada: fica o comm
        _names[key] = name if any(ch.isalpha() for ch in name) else comm
    return _names[key]


def processes():
    """{pid: (nome, ticks de CPU, bytes de RSS)} de todos os processos visíveis."""
    out = {}
    for entry in os.scandir('/proc'):
        if not entry.name.isdigit():
            continue
        try:
            with open(f'/proc/{entry.name}/stat', 'rb') as f:
                raw = f.read().decode(errors='replace')
        except OSError:
            continue
        close = raw.rfind(')')
        fields = raw[close + 2:].split()
        if len(fields) < 22:
            continue
        pid = int(entry.name)
        name = proc_name(pid, fields[19], raw[raw.find('(') + 1:close])
        out[pid] = (name, int(fields[11]) + int(fields[12]), int(fields[21]) * PAGE)
    if len(_names) > 4 * len(out) + 256:    # esquece pids que já morreram
        for key in [k for k in _names if k[0] not in out]:
            del _names[key]
    return out


def top(totals, count):
    """Os count maiores de {nome: valor}, já somados por programa."""
    return sorted(((v, n) for n, v in totals.items() if v > 0), reverse=True)[:count]


def top_lines(rows, fmt, faded=False):
    """Linhas "  nome      valor" alinhadas (o preenchimento é feito antes do markup)."""
    out = []
    for value, name in rows:
        number = f'{fmt(value):>9}'
        out.append('  ' + html.escape(f'{name[:16]:<16}') + (dim(number) if faded else number))
    return out


# ---- CPU --------------------------------------------------------------------------------------

def avg_mhz():
    values = []
    for f in Path('/sys/devices/system/cpu').glob('cpu[0-9]*/cpufreq/scaling_cur_freq'):
        v = read(f)
        if v.isdigit():
            values.append(int(v) / 1000)
    return sum(values) / len(values) if values else None


def cpu_loop(interval):
    prev_times, prev_procs, prev_clock = cpu_times(), processes(), time.monotonic()
    time.sleep(min(interval, 0.5))
    while True:
        times, procs, clock = cpu_times(), processes(), time.monotonic()
        def pct(key):
            if key not in times or key not in prev_times:
                return 0.0
            busy, total = times[key][0] - prev_times[key][0], times[key][1] - prev_times[key][1]
            return 100 * busy / total if total > 0 else 0.0
        usage = pct('cpu')
        cores = [pct(k) for k in sorted((k for k in times if k != 'cpu'), key=lambda k: int(k[3:]))]
        temp = cpu_temp()
        elapsed = max(clock - prev_clock, 0.001)
        per_name = {}
        for pid, (name, ticks, _) in procs.items():
            before = prev_procs.get(pid)
            if before and before[0] == name and ticks >= before[1]:
                per_name[name] = per_name.get(name, 0) + (ticks - before[1])
        scale = 100 / (elapsed * CLK_TCK * NCPU)
        prev_times, prev_procs, prev_clock = times, procs, clock

        c = colors()
        mhz = avg_mhz()
        detail = f'{len(cores)} threads' + (f' · {mhz / 1000:.1f} GHz méd.' if mhz else '')
        load = read(Path('/proc/loadavg')).split()[:3]
        lines = [header('CPU', detail), dim(RULE, '50%'),
                 f'{label("USO")} {usage:>3.0f}%  {blocks(usage)}',
                 f'{label("TEMP")} {temp_text(temp)}']
        if len(load) == 3:
            lines.append(f'{label("LOAD")} {"  ".join(load)} {dim("(1/5/15 min)", "75%")}')
        lines += ['', dim('NÚCLEOS')]
        cells = [dim(f'{i:>2}') + ' ' + span(SPARK[min(7, int(v / 100 * 8))], c['accent'])
                 for i, v in enumerate(cores)]
        for i in range(0, len(cells), 6):
            lines.append(' ' + '  '.join(cells[i:i + 6]))
        rows = top({n: t * scale for n, t in per_name.items()}, 4)
        if rows:
            lines += ['', dim('TOP')] + top_lines(rows, lambda v: f'{v:.1f}%')
        lines += footer('btop')
        emit(bar_text(f'CPU {usage:.0f}%', temp), '\n'.join(lines), level(temp), usage)
        time.sleep(interval)


# ---- RAM --------------------------------------------------------------------------------------

def gib(n):
    return n / 2**30


def swap_kind():
    """'ZRAM' se toda a swap ativa é zram; senão 'SWAP'."""
    lines = read(Path('/proc/swaps')).splitlines()[1:]
    return 'ZRAM' if lines and all('/zram' in l.split()[0] for l in lines) else 'SWAP'


def ram_loop(interval):
    while True:
        m = meminfo()
        total = m.get('MemTotal', 0)
        used = total - m.get('MemAvailable', 0)
        pct = 100 * used / total if total else 0
        cache = m.get('Cached', 0) + m.get('Buffers', 0) + m.get('SReclaimable', 0) - m.get('Shmem', 0)
        swap_total = m.get('SwapTotal', 0)
        swap_used = swap_total - m.get('SwapFree', 0)
        per_name = {}
        for name, _, rss in processes().values():
            per_name[name] = per_name.get(name, 0) + rss
        lines = [header('RAM', f'{gib(used):.1f} / {gib(total):.1f} GiB'), dim(RULE, '50%'),
                 f'{label("USO")} {pct:>3.0f}%  {blocks(pct)}',
                 f'{label("CACHE")} {dim(f"{gib(max(cache, 0)):.1f} GiB (liberável)")}']
        if swap_total:
            lines.append(f'{label(swap_kind())} {gib(swap_used):.1f} / {gib(swap_total):.1f} GiB')
        rows = top(per_name, 4)
        if rows:
            lines += ['', dim('TOP')] + top_lines(rows, lambda v: f'{gib(v):.1f} GiB')
        lines += footer('btop')
        emit(f'RAM {gib(used):.1f}G', '\n'.join(lines), 'ok', pct)
        time.sleep(interval)


# ---- GPU --------------------------------------------------------------------------------------

QUERY = ('name,driver_version,utilization.gpu,memory.used,memory.total,temperature.gpu,'
         'fan.speed,power.draw,power.limit,clocks.gr,pstate')


def number(text):
    try:
        return float(text)
    except ValueError:
        return None                 # "[N/A]", "[Not Supported]"


def smi(*args):
    try:
        out = subprocess.run(['nvidia-smi', *args], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout if out.returncode == 0 else None


def gpu_processes():
    """{programa: MiB} da tabela de processos do nvidia-smi (gráficos e de cálculo)."""
    out = {}
    text = smi() or ''
    for line in text.splitlines():
        parts = line.strip('| ').split()
        # | 0  N/A  N/A  1127  G  Hyprland  59MiB |
        if len(parts) >= 7 and parts[3].isdigit() and parts[4] in ('G', 'C', 'C+G') and parts[-1].endswith('MiB'):
            name = os.path.basename(' '.join(parts[5:-1]))
            mib = number(parts[-1][:-3])
            if mib:
                out[name] = out.get(name, 0) + mib
    return out


def gpu_loop(interval):
    if nvidia_awake() is None or not smi('-L'):
        emit('', '', 'none')        # sem NVIDIA: texto vazio esconde o módulo
        return
    while True:
        if nvidia_awake() is False:  # dormindo: não acordar a placa só para ler
            emit(dim('GPU zz'), header('GPU', 'dormindo (economia de energia)'), 'sleep')
            time.sleep(interval)
            continue
        first = (smi(f'--query-gpu={QUERY}', '--format=csv,noheader,nounits') or '').splitlines()
        f = [p.strip() for p in first[0].split(',')] if first else []
        if len(f) < 11:
            emit(dim('GPU ?'), header('GPU', 'nvidia-smi não respondeu'), 'none')
            time.sleep(interval)
            continue
        name, driver = f[0].removeprefix('NVIDIA ').removeprefix('GeForce '), f[1]
        usage, vram, vram_total, temp, fan, power, power_max, mhz = map(number, f[2:10])
        pstate = f[10]
        vram_pct = 100 * vram / vram_total if vram and vram_total else 0
        lines = [header('GPU', f'{name} · driver {driver}'), dim(RULE, '50%'),
                 f'{label("USO")} {usage or 0:>3.0f}%  {blocks(usage)}']
        if vram_total:
            lines.append(f'{label("VRAM")} {gib(vram * 2**20):.1f} / {gib(vram_total * 2**20):.1f} GiB  '
                         f'{blocks(vram_pct, 16)}')
        lines.append(f'{label("TEMP")} {temp_text(temp)}'
                     + (f'   {dim("FAN")} {fan:.0f}%' if fan is not None else ''))
        if power is not None:
            lines.append(f'{label("POWER")} {power:.0f}' + (f' / {power_max:.0f} W' if power_max else ' W'))
        if mhz is not None:
            idle = ', ociosa' if pstate in ('P8', 'P12') else ''
            lines.append(f'{label("CLOCK")} {mhz:.0f} MHz {dim(f"({pstate}{idle})", "75%")}')
        rows = top(gpu_processes(), 4)
        if rows:
            lines += ['', dim('PROCESSOS')] + top_lines(rows, lambda v: f'{v:.0f} MiB', faded=True)
        lines += footer('nvtop')
        t = f'{temp:.0f}°' if temp is not None else '—'
        text = f'GPU {usage or 0:.0f}% ' + (span(t, alpha='60%') if level(temp) == 'ok' else t)
        emit(bar_text(text, temp), '\n'.join(lines), level(temp), usage)
        time.sleep(interval)


def main(argv):
    loops = {'cpu': (cpu_loop, 2), 'ram': (ram_loop, 2), 'gpu': (gpu_loop, 3)}
    if len(argv) < 2 or argv[1] not in loops:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    loop, default = loops[argv[1]]
    interval = float(argv[2]) if len(argv) > 2 else default
    try:
        loop(max(interval, 0.5))
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
