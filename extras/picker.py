"""lw game pick: escolhe um jogo do backlog pelo tempo que a pessoa tem ("Escolhe pra mim" de JOGOS)."""
# picker.py — o sorteio. Entram os jogos em "quero jogar" e "jogando" que ainda têm o que jogar; cada um
# ganha um peso pelo que falta para zerar, pela duração típica das sessões e por ser favorito. Só lê o
# games.json. O motivo (why) diz só o que os dados mostram: sem dado, não inventa.
import random
import statistics

import games

# Quanto tempo a pessoa tem: horas que cabem nele (None: sem pressa).
TIMES = {'short': 1.0, 'evening': 4.0, 'any': None}
REAL_SESSION = 5*60     # abaixo disso (s) é abrir e fechar, não uma sessão


def hours_text(hours):
    """Horas por extenso: "40 min", "3 h"."""
    return f'{max(5, round(hours*12)*5)} min' if hours < 0.96 else f'{round(hours)} h'


def left(game):
    """Horas que faltam para zerar; None sem estimativa ou se já passou dela."""
    est = game.get('est_hours')
    if not est:
        return None
    done = game.get('progress') or 0
    rest = est*(1 - done/100) if done else est - max(game.get('hours') or 0, game.get('hours_source') or 0)
    return rest if rest > 0 else None


def typical(game):
    """Duração típica (mediana, em horas) das sessões de verdade; None com menos de duas."""
    times = [s['end'] - s['start'] for s in game.get('sessions') or [] if s.get('end') and s['end'] - s['start'] >= REAL_SESSION]
    return statistics.median(times)/3600 if len(times) >= 2 else None


def weigh(game, time):
    """(peso no sorteio, motivos) de um jogo para esse tempo."""
    room, rest, usual = TIMES[time], left(game), typical(game)
    weight, why = 1.0, []
    if rest is not None:
        if room and rest <= room*1.25:
            weight *= 4
        elif not room and rest >= 10:
            weight *= 2
        # A estimativa é a média de quem zerou: por isso "pela média" e "talvez".
        lack = 'falta' if hours_text(rest) == '1 h' else 'faltam'
        why.append(f'pela média, {lack} {hours_text(rest)} para zerar' + (': talvez dê hoje' if room and rest <= room*1.25 else ''))
    if usual is not None:
        if room and usual <= room:
            weight *= 3 if time == 'short' else 2
        elif room and usual > room*1.5:
            weight *= 0.3
        why.append(f'suas sessões costumam durar {hours_text(usual)}')
    if game.get('fav'):
        weight *= 2
        why.append('é um dos seus favoritos')
    if max(game.get('hours') or 0, game.get('hours_source') or 0) < 0.1:
        weight *= 1.5 if not room else 1
        why.append('você ainda não começou')
    return weight, why or ['está em "' + {'want': 'quero jogar', 'playing': 'jogando'}[game['status']] + '"']


def pick(time='any', skip=(), rng=random):
    """Sorteia um jogo. `skip`: os que já saíram; quando todos saíram, começa de novo."""
    if time not in TIMES:
        raise ValueError('tempo inválido: ' + time)
    pool = [g for g in games.load()['games'] if g.get('status') in ('want', 'playing') and not g.get('missing') and (g.get('progress') or 0) < 100]
    if not pool:
        raise ValueError('nenhum jogo em "quero jogar" ou "jogando" para escolher')
    fresh = [g for g in pool if g['id'] not in skip]
    again = not fresh
    # Recomeçando, só não repete o que acabou de sair.
    fresh = fresh or [g for g in pool if g['id'] != skip[-1]] or pool
    weighed = [weigh(g, time) for g in fresh]
    at = rng.choices(range(len(fresh)), weights=[w for w, _ in weighed])[0]
    return {'id': fresh[at]['id'], 'title': fresh[at]['title'], 'why': weighed[at][1], 'time': time, 'pool': len(pool), 'again': again}
