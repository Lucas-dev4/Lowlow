# Testes do picker.py ("Escolhe pra mim"): quem entra no sorteio, os pesos por tempo e os motivos.
import random
import sys
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'extras'))
import picker  # noqa: E402


def game(gid, status='playing', **fields):
    return {'id': gid, 'title': gid.upper(), 'status': status, 'progress': 0, 'hours': 5, 'est_hours': None, 'sessions': [], **fields}


def sessions(*minutes):
    return [{'start': i*100000, 'end': i*100000 + m*60} for i, m in enumerate(minutes)]


class Picker(unittest.TestCase):
    def pick(self, library, *args, seed=1, **kw):
        with patch.object(picker.games, 'load', lambda: {'games': library}):
            return picker.pick(*args, rng=random.Random(seed), **kw)

    def share(self, library, time):
        """De 400 sorteios, quantos de cada."""
        return Counter(self.pick(library, time, seed=i)['id'] for i in range(400))

    def test_only_games_with_something_left_to_play(self):
        library = [game('a', 'done'), game('b', 'dropped'), game('c', missing=True), game('d', progress=100), game('e', 'want')]
        self.assertEqual(set(self.share(library, 'any')), {'e'})
        with self.assertRaisesRegex(ValueError, 'nenhum jogo'):
            self.pick(library[:4])
        with self.assertRaises(ValueError):
            self.pick(library, 'ontem')

    def test_what_is_left(self):
        self.assertEqual(picker.left(game('a', est_hours=20)), 15)
        self.assertEqual(picker.left(game('a', est_hours=20, hours_source=18)), 2)
        self.assertEqual(picker.left(game('a', est_hours=20, progress=75, hours=1)), 5)     # o progresso vale mais que as horas
        self.assertIsNone(picker.left(game('a', est_hours=20, hours=50)))
        self.assertIsNone(picker.left(game('a')))

    def test_the_usual_session_ignores_open_and_close(self):
        self.assertEqual(picker.typical(game('a', sessions=sessions(1, 2, 30, 60, 90))), 1)
        self.assertIsNone(picker.typical(game('a', sessions=sessions(1, 60))))

    def test_the_time_changes_the_odds(self):
        library = [game('curto', sessions=sessions(30, 40)), game('longo', sessions=sessions(180, 200)), game('fim', est_hours=8)]
        short, evening = self.share(library, 'short'), self.share(library, 'evening')
        self.assertGreater(short['curto'], 4*short['longo'])
        self.assertGreater(evening['fim'], evening['curto'])
        self.assertGreater(evening['longo'], short['longo'])
        self.assertTrue(all(short[g] for g in ('curto', 'longo', 'fim')))       # nenhum fica impossível

    def test_favorites_weigh_double(self):
        got = self.share([game('a', fav=True), game('b')], 'any')
        self.assertGreater(got['a'], 1.5*got['b'])

    def test_the_reasons_say_only_what_is_known(self):
        why = lambda g, time='any': picker.weigh(g, time)[1]
        self.assertEqual(why(game('a')), ['está em "jogando"'])
        self.assertEqual(why(game('a', 'want', hours=0)), ['você ainda não começou'])
        self.assertEqual(why(game('a', est_hours=8), 'evening'), ['pela média, faltam 3 h para zerar: talvez dê hoje'])
        self.assertEqual(why(game('a', est_hours=5.5), 'short'), ['pela média, faltam 30 min para zerar: talvez dê hoje'])
        self.assertEqual(why(game('a', est_hours=8)), ['pela média, faltam 3 h para zerar'])
        self.assertEqual(why(game('a', est_hours=6)), ['pela média, falta 1 h para zerar'])
        self.assertEqual(why(game('a', fav=True, sessions=sessions(40, 40))), ['suas sessões costumam durar 40 min', 'é um dos seus favoritos'])

    def test_duo_takes_only_games_for_two_even_finished(self):
        library = [game('a'), game('b', duo=True), game('c', 'done', duo=True, progress=100, est_hours=9), game('d', 'dropped', duo=True)]
        got = Counter(self.pick(library, 'any', duo=True, seed=i)['id'] for i in range(200))
        self.assertEqual(set(got), {'b', 'c'})
        self.assertEqual(self.pick([library[2]], duo=True)['why'], ['dá para dois no mesmo PC, e você já zerou'])
        self.assertEqual(self.pick([game('x', duo=True, igdb={'local': 4})], duo=True)['why'], ['até 4 jogam no mesmo PC'])
        self.assertEqual(self.pick([game('x', duo=True)])['why'], ['está em "jogando"'])
        with self.assertRaisesRegex(ValueError, 'a dois'):
            self.pick(library[:1], duo=True)

    def test_another_one_never_repeats_until_all_came_out(self):
        library = [game('a'), game('b'), game('c')]
        out = []
        for i in range(3):
            got = self.pick(library, 'any', out, seed=i)
            self.assertFalse(got['again'])
            out.append(got['id'])
        self.assertEqual(sorted(out), ['a', 'b', 'c'])
        for i in range(20):
            got = self.pick(library, 'any', out, seed=i)
            self.assertTrue(got['again'])
            self.assertNotEqual(got['id'], out[-1])
        self.assertEqual(self.pick([game('a')], 'any', ['a'])['id'], 'a')


if __name__ == '__main__':
    unittest.main()
