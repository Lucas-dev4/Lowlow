# Testes do config/nvim/init.lua: o Neovim abre pela primeira vez num HOME temporário e os plugins
# (vim.pack) têm que carregar na mesma abertura. Sem rede: o git troca o GitHub por repositórios
# falsos locais (url.insteadOf), com o mínimo que o init.lua usa de cada plugin.
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT/'config/nvim/init.lua'

PYWAL = {'lua/pywal/init.lua': 'return { setup = function() vim.g.falso_pywal = true end }\n',
         'lua/pywal/core.lua': 'return { get_colors = function()\n  local c = { foreground = "#eeeeee" }\n'
                               '  for i = 0, 15 do c["color" .. i] = string.format("#%02x%02x%02x", i * 10, i * 10, i * 10) end\n'
                               '  return c\nend }\n'}
WHICH_KEY = {'lua/which-key/init.lua': 'local M = {}\nfunction M.setup(opts) vim.g.falso_wk = opts.preset end\n'
                                       'function M.show(opts) vim.g.falso_wk_aberto = opts.global end\nreturn M\n'}


def nvim_version():
    """(major, minor) do nvim instalado, ou None."""
    if not shutil.which('nvim'):
        return None
    out = subprocess.run(['nvim', '--version'], capture_output=True, text=True).stdout
    found = re.search(r'NVIM v(\d+)\.(\d+)', out)
    return (int(found[1]), int(found[2])) if found else None


@unittest.skipUnless((nvim_version() or (0, 0)) >= (0, 12) and shutil.which('git'), 'precisa do nvim 0.12+ e do git')
class FirstOpen(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        (self.home/'.config/nvim').mkdir(parents=True)
        shutil.copy(INIT, self.home/'.config/nvim/init.lua')
        (self.home/'.cache/wal').mkdir(parents=True)
        (self.home/'.cache/wal/colors-wal.vim').write_text("let g:color1 = '#ff0000'\n")
        self.repos = self.home/'repos'
        self.repo('AlphaTechnolog/pywal.nvim', PYWAL)
        self.repo('folke/which-key.nvim', WHICH_KEY, tag='v3.0.0')
        self.git_config(self.repos)

    def git(self, *argv, cwd):
        subprocess.run(['git', '-c', 'user.name=teste', '-c', 'user.email=teste@teste', *argv], cwd=cwd,
                       check=True, capture_output=True, env=self.env())

    def repo(self, name, files, tag=None):
        folder = self.repos/name
        for path, text in files.items():
            (folder/path).parent.mkdir(parents=True, exist_ok=True)
            (folder/path).write_text(text)
        self.git('init', '-q', '-b', 'main', cwd=folder)
        self.git('add', '.', cwd=folder)
        self.git('commit', '-q', '-m', 'falso', cwd=folder)
        if tag:
            self.git('tag', tag, cwd=folder)

    def git_config(self, base):
        (self.home/'.gitconfig').write_text(f'[url "file://{base}/"]\n\tinsteadOf = https://github.com/\n'
                                            '[protocol "file"]\n\tallow = always\n')

    def env(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('XDG_', 'NVIM', 'GIT_'))}
        return dict(env, HOME=str(self.home), GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=str(self.home/'.gitconfig'))

    def nvim(self, lua):
        """Abre o nvim uma vez (headless), roda o lua no fim e devolve o que ele escreveu."""
        p = subprocess.run(['nvim', '--headless', '-c', 'lua io.stdout:write(' + lua + ')', '-c', 'qa!'],
                           capture_output=True, text=True, env=self.env(), cwd=self.home, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_the_first_open_installs_and_loads_the_plugins(self):
        out = self.nvim('vim.inspect({ package.loaded["which-key"] ~= nil, package.loaded.pywal ~= nil, '
                        'vim.g.falso_wk, vim.g.falso_pywal, #vim.pack.get() })')
        self.assertEqual(out, '{ true, true, "modern", true, 2 }')
        lock = (self.home/'.config/nvim/nvim-pack-lock.json').read_text()
        self.assertIn('which-key.nvim', lock)
        self.assertIn('pywal.nvim', lock)
        for name in ('pywal.nvim', 'which-key.nvim'):
            self.assertTrue((self.home/'.local/share/nvim/site/pack/core/opt'/name).is_dir())

    def test_f1_and_space_open_the_key_map(self):
        out = self.nvim('(vim.fn.maparg("<F1>", "i", false, true).callback() or "") .. tostring(vim.g.falso_wk_aberto) '
                        '.. " | " .. vim.fn.maparg(" r", "n", false, true).desc')
        self.assertEqual(out, 'true | Compilar e rodar (Ctrl+R)')

    def test_the_second_open_does_not_download_again(self):
        self.nvim('""')
        shutil.rmtree(self.repos)
        out = self.nvim('vim.inspect({ package.loaded["which-key"] ~= nil, vim.g.falso_wk })')
        self.assertEqual(out, '{ true, "modern" }')

    def test_without_network_it_opens_with_the_builtin_theme(self):
        self.git_config(self.home/'nao-existe')
        out = self.nvim('vim.inspect({ package.loaded["which-key"] ~= nil, vim.g.colors_name, '
                        'vim.fn.maparg("<F1>", "n") })')
        self.assertEqual(out, '{ false, "habamax", "<Cmd>verbose map<CR>" }')

    def test_lw_update_and_the_old_name_that_warns(self):
        out = self.nvim('vim.inspect({ vim.fn.exists(":LwUpdate"), vim.fn.exists(":RiceUpdate"), '
                        'vim.fn.maparg(" u", "n") })')
        self.assertEqual(out, '{ 2, 2, "<Cmd>LwUpdate<CR>" }')
        # O antigo avisa antes de chamar o vim.pack.update (trocado aqui para não abrir nada).
        out = self.nvim('(function() local msg; vim.notify = function(m) msg = m end; vim.pack.update = function() end; '
                        'vim.cmd("RiceUpdate"); return msg end)()')
        self.assertEqual(out, ':RiceUpdate agora é :LwUpdate')

    def template(self, name):
        return self.nvim('(function() vim.cmd("edit %s"); '
                         'return table.concat(vim.api.nvim_buf_get_lines(0, 0, -1, false), "\\n") end)()' % name)

    def test_new_c_and_cpp_files_have_each_brace_on_its_own_line(self):
        self.assertEqual(self.template('novo.cpp'),
                         '#include <bits/stdc++.h>\nusing namespace std;\n#define int long long\n\n'
                         'signed main()\n{\n\tios_base::sync_with_stdio(false);\n\tcin.tie(NULL);\n\n'
                         '\t\n\treturn 0;\n}')
        self.assertEqual(self.template('novo.c'), '#include <stdio.h>\n\nint main()\n{\n\t\n\treturn 0;\n}')

    def test_the_number_column_keeps_its_width_from_9_to_10_lines(self):
        out = self.nvim('(function() local function width(n) '
                        'vim.api.nvim_buf_set_lines(0, 0, -1, false, vim.fn["repeat"]({ "x" }, n)); vim.cmd("redraw"); '
                        'return vim.fn.getwininfo(vim.api.nvim_get_current_win())[1].textoff end; '
                        'return width(9) .. " " .. width(10) .. " " .. width(100) end)()')
        self.assertEqual(len(set(out.split())), 1, out)

    def test_the_status_line_has_no_plugin(self):
        out = self.nvim('vim.api.nvim_eval_statusline(vim.o.statusline, {}).str')
        self.assertIn('NORMAL', out)
        self.assertRegex(out, r'TAB \| - \| \d+% \| \d+:\d+')

    def board(self, name, text='', ini='[env:esp32dev]\nmonitor_port = /dev/null\nupload_port = /dev/null\n'):
        """Projeto PlatformIO com um pio falso, que exige terminal no serial como o de verdade."""
        (self.home/'proj/src').mkdir(parents=True, exist_ok=True)
        (self.home/'proj/platformio.ini').write_text(ini)
        (self.home/'proj/src'/name).write_text(text)
        (self.home/'bin').mkdir(exist_ok=True)
        pio = self.home/'bin/pio'
        pio.write_text('#!/bin/sh\necho "pio: $* em $(basename "$PWD")"\n'
                       'case "$*" in *monitor*) test -t 0 || exit 9; '
                       'printf "\\033[32mtemp\\033[0m\\000: "; sleep 0.2; printf "25\\r\\nsem fim";; esac\n')
        pio.chmod(0o755)
        return self.home/'proj/src'/name

    def run_key(self, file, lhs, until):
        env = self.env()
        env['PATH'] = f"{self.home/'bin'}:{env['PATH']}"
        lua = ('(function() vim.fn.maparg("%s", "n", false, true).callback(); local t = ""; vim.wait(5000, function() '
               'for _, b in ipairs(vim.api.nvim_list_bufs()) do if vim.api.nvim_buf_get_name(b):match("%%[saida%%]$") then '
               't = table.concat(vim.api.nvim_buf_get_lines(b, 0, -1, false), "\\n") end end '
               'return t:find("%s", 1, true) ~= nil end); '
               'return t .. "\\n## " .. vim.api.nvim_eval_statusline(vim.o.statusline, {}).str end)()' % (lhs, until))
        p = subprocess.run(['nvim', '--headless', str(file), '-c', 'lua io.stdout:write(' + lua + ')', '-c', 'qa!'],
                           capture_output=True, text=True, env=env, cwd=self.home, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_ctrl_r_in_a_board_project_uploads_and_opens_the_serial(self):
        out = self.run_key(self.board('main.cpp'), '<C-R>', 'serial fechado')
        self.assertIn('pio: run -t upload em proj\n', out)
        self.assertIn('pio: device monitor -b 115200 em proj\n', out)
        self.assertIn('\ntemp: 25\nsem fim\n', out)
        self.assertIn('PLACA', out.split('## ')[1])

    def test_the_space_menu_only_builds_or_only_opens_the_serial(self):
        file = self.board('main.ino', ini='[env:x]\nmonitor_speed = 9600\nmonitor_port = /dev/null\n')
        out = self.run_key(file, ' b', '[ OK ]')
        self.assertIn('pio: run em proj', out)
        self.assertNotIn('monitor', out)
        out = self.run_key(file, ' m', 'serial fechado')
        self.assertIn('pio: device monitor em proj', out)
        self.assertNotIn('pio: run', out)

    def test_python_inside_a_board_project_still_runs_as_python(self):
        out = self.run_key(self.board('gera.py', 'print(6 * 7)\n'), '<C-R>', '[ OK ]')
        self.assertIn('\n42\n', out)
        self.assertNotIn('pio', out.split('## ')[0])
        self.assertNotIn('PLACA', out)


class Files(unittest.TestCase):
    def test_no_lazy_and_the_lockfile_pins_both_plugins(self):
        text = INIT.read_text()
        self.assertNotIn('lazy', text.lower().replace('lazy-loading', ''))
        self.assertIn('vim.pack.add', text)
        lock = (ROOT/'config/nvim/nvim-pack-lock.json').read_text()
        self.assertEqual(sorted(re.findall(r'"([\w.-]+\.nvim)": \{', lock)), ['pywal.nvim', 'which-key.nvim'])
        self.assertFalse((ROOT/'config/nvim/lazy-lock.json').exists())


if __name__ == '__main__':
    unittest.main()
