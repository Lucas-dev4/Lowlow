# Testes de linhas do "lw doctor" (extras/doctor.py) que não dependem da sessão: a da NVIDIA e as dicas.
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'extras'))
import doctor  # noqa: E402


class Nvidia(unittest.TestCase):
    def verdict(self, **facts):
        base = {'only_nvidia': True, 'mine': '', 'hyprland': True, 'live': '', 'package': False}
        return doctor.nvidia_verdict(**dict(base, **facts))[0]

    def test_without_nvidia_the_conditional_block_is_ok(self):
        # O install.py grava o bloco no uwsm/env com o mesmo if do /sys/module: sem NVIDIA, ele não exporta.
        self.assertEqual(self.verdict(only_nvidia=False, mine='~/.config/uwsm/env'), 'OK')
        self.assertEqual(self.verdict(only_nvidia=False, mine='~/.config/uwsm/env', package=True), 'OK')
        self.assertEqual(self.verdict(only_nvidia=False), 'OK')

    def test_with_only_nvidia_it_still_complains(self):
        self.assertEqual(self.verdict(mine='~/.config/uwsm/env'), 'FAIL')
        self.assertEqual(self.verdict(mine='~/.config/uwsm/env', live='nvidia-drm'), 'OK')
        self.assertEqual(self.verdict(package=True), 'WARN')
        self.assertEqual(self.verdict(), 'FAIL')

    def test_the_block_and_the_doctor_use_the_same_test(self):
        source = (ROOT/'scripts/install.py').read_text()
        self.assertIn('[ -d /sys/module/nvidia ] && [ ! -d /sys/module/i915 ] && [ ! -d /sys/module/amdgpu ]', source)
        text = (ROOT/'extras/doctor.py').read_text()
        self.assertIn("(SYS_MODULE/'nvidia').is_dir() and not (SYS_MODULE/'i915').is_dir() and not (SYS_MODULE/'amdgpu').is_dir()", text)


class Hints(unittest.TestCase):
    def test_no_hint_uses_the_old_rice_name(self):
        self.assertNotIn('rice sync', (ROOT/'extras/doctor.py').read_text())
        self.assertIn('rode lw sync', (ROOT/'extras/doctor.py').read_text())


if __name__ == '__main__':
    unittest.main()
