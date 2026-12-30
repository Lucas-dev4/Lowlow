# Testes do config/nvim/init.lua: o Neovim abre pela primeira vez num HOME temporário e os plugins
# (vim.pack) têm que carregar na mesma abertura. Sem rede: o git troca o GitHub por repositórios
# falsos locais (url.insteadOf), com o mínimo que o init.lua usa de cada plugin.
import hashlib
import http.client
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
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

    # ---- Ferramentas: :Org, casos, vários arquivos, erros, :Prototipos, dobras --------

    def write(self, name, text):
        path = self.home/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def boxes(self, file, inp, out=None):
        """Caixas de entrada e de saída esperada do arquivo, onde o init.lua as guarda."""
        folder = self.home/'.local/state/nvim/rice-run'
        folder.mkdir(parents=True, exist_ok=True)
        base = folder/f'{file.name}-{hashlib.sha256(str(file).encode()).hexdigest()[:12]}'
        Path(f'{base}.in').write_text(inp)
        if out is not None:
            Path(f'{base}.out').write_text(out)

    def open(self, file, lua, timeout=60):
        """Abre o arquivo (headless), roda o lua e devolve o que ele escreveu."""
        p = subprocess.run(['nvim', '--headless', str(file), '-c', 'lua io.stdout:write(' + lua + ')', '-c', 'qa!'],
                           capture_output=True, text=True, env=self.env(), cwd=self.home, timeout=timeout)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def panel(self, file, lhs, until, before=''):
        """Aperta a tecla e devolve o painel de saída quando o texto aparecer."""
        return self.open(file, '(function() %s vim.fn.maparg("%s", "n", false, true).callback(); local t = ""; '
                         'vim.wait(20000, function() for _, b in ipairs(vim.api.nvim_list_bufs()) do '
                         'if vim.api.nvim_buf_get_name(b):match("%%[saida%%]$") then '
                         't = table.concat(vim.api.nvim_buf_get_lines(b, 0, -1, false), "\\n") end end '
                         'return t:find("%s", 1, true) ~= nil end); return t end)()' % (before, lhs, until))

    def test_org_glues_if_and_for_and_leaves_strings_alone(self):
        file = self.write('org.c', 'int main()\n{\n    if (x) { for (;;) {} }   \n    char *s = "if (a)";\n}\n')
        out = self.open(file, '(function() vim.cmd("Org"); '
                        'return table.concat(vim.api.nvim_buf_get_lines(0, 0, -1, false), "\\n") end)()')
        self.assertEqual(out, 'int main()\n{\n\tif(x) { for(;;) {} }\n\tchar *s = "if (a)";\n}')

    def test_org_puts_nasm_in_columns(self):
        file = self.write('org.asm', 'section .text\n_start:\nmov   rax,1    ; write\n  syscall ; chama\n')
        out = self.open(file, '(function() vim.cmd("Org"); '
                        'return table.concat(vim.api.nvim_buf_get_lines(0, 0, -1, false), "\\n") end)()')
        self.assertEqual(out, 'section .text\n_start:\n\tmov     rax,1  ; write\n\tsyscall        ; chama')

    def test_cases_show_time_and_memory_and_stop_at_the_limit(self):
        file = self.write('soma.py', 'a, b = map(int, input().split())\nif a == 0:\n    while True: pass\nprint(a + b)\n')
        self.boxes(file, '3 4\n---\n1 1\n---\n0 0\n', '7\n---\n3\n---\n0\n')
        out = self.panel(file, '<C-R>', 'casos certos', before='vim.cmd("Limite 0.5");')
        self.assertIn('(3 casos, limite de 0.5 s cada)', out)
        self.assertRegex(out, r'caso 1: OK  \(\d+\.\d\d s, [\d.]+ MB\)')
        self.assertRegex(out, r'caso 2: ERRO  \(\d+\.\d\d s, [\d.]+ MB; - esperado, \+ obtido\)\n  @@ -1 \+1 @@\n  -3\n  \+2')
        self.assertIn('caso 3: ERRO  passou do limite de 0.5 s', out)
        self.assertIn('[ FAIL ] 1/3 casos certos', out)

    def test_the_limit_is_kept_per_file(self):
        file = self.write('lim.py', 'print(1)\n')
        self.open(file, '(function() vim.cmd("Limite 2"); return "" end)()')
        out = self.open(file, '(function() local m; vim.notify = function(s) m = s end; vim.cmd("Limite"); return m end)()')
        self.assertIn('Limite de lim.py: 2 s por caso', out)

    @unittest.skipUnless(shutil.which('gcc'), 'precisa do gcc')
    def test_ctrl_r_joins_only_the_sources_that_main_includes(self):
        self.write('proj/b.h', '#ifndef B_H\n#define B_H\nint dobro(int x);\n#endif\n')
        self.write('proj/b.c', '#include "b.h"\nint dobro(int x) { return 2 * x; }\n')
        self.write('proj/solto.c', '#include <stdio.h>\nint main() { return 0; }\n')
        main = self.write('proj/main.c', '#include <stdio.h>\n#include "b.h"\nint main()\n{\n\tprintf("%d\\n", dobro(21));\n\treturn 0;\n}\n')
        out = self.panel(main, '<C-R>', 'saiu com')
        self.assertIn('main.c b.c -o', out)
        self.assertNotIn('solto.c', out)
        self.assertRegex(out, r'\n42\n\n\[ OK \] saiu com 0 em \d+\.\d\d s')

    @unittest.skipUnless(shutil.which('gcc'), 'precisa do gcc')
    def test_gcc_errors_in_portuguese_and_the_alt_e_list(self):
        file = self.write('erro.c', '#include <stdio.h>\nint main()\n{\n\tprintf("%d\\n", vis);\n\treturn 0;\n}\n')
        out = self.open(file, '(function() vim.lsp.enable({ "clangd_c", "clangd_cpp" }, false); '
                        'vim.fn.maparg("<C-R>", "n", false, true).callback(); '
                        'vim.wait(20000, function() return #vim.fn.getqflist() > 0 end); '
                        'vim.fn.maparg("<A-e>", "n", false, true).callback(); '
                        'for _, b in ipairs(vim.api.nvim_list_bufs()) do if vim.api.nvim_buf_get_name(b):match("%[erros%]$") then '
                        'return table.concat(vim.api.nvim_buf_get_lines(b, 0, -1, false), "\\n") end end return "" end)()')
        self.assertIn('erro.c:4  erro   ‘vis’ não foi declarado', out)

    @unittest.skipUnless(shutil.which('gcc'), 'precisa do gcc')
    def test_prototipos_fixes_and_adds_declarations_in_the_header(self):
        self.write('pr/lista.h', '#ifndef LISTA_H\n#define LISTA_H\n\nint soma(int a);\n\n#endif\n')
        c = self.write('pr/lista.c', '#include "lista.h"\nint soma(int a, int b) { return a + b; }\n'
                       'static int escondida(void) { return 0; }\nvoid limpa(int *v) { v[0] = 0; }\n')
        self.open(c, '(function() vim.cmd("Prototipos"); return "" end)()')
        self.assertEqual((self.home/'pr/lista.h').read_text(),
                         '#ifndef LISTA_H\n#define LISTA_H\n\nint soma(int a, int b);\n\nvoid limpa(int *v);\n\n#endif\n')

    def test_a_brace_on_its_own_line_folds_from_the_for_line(self):
        file = self.write('dobra.c', 'int main()\n{\n\tfor(;;)\n\t{\n\t\tx++;\n\t}\n}\n')
        out = self.open(file, 'table.concat(vim.tbl_map(rice_brace_fold, { 1, 3, 4, 5, 7 }), " ")')
        self.assertEqual(out, '>1 >2 2 2 1')

    def test_a_header_follows_its_pair(self):
        self.write('par/a.c', 'int main() { return 0; }\n')
        self.write('par/b.cpp', 'int main() { return 0; }\n')
        self.write('par/a.h', '')
        self.write('par/b.h', '')
        out = self.open(self.home/'par/a.h', '(function() vim.cmd("edit par/b.h"); '
                        'return vim.bo[vim.fn.bufnr("par/a.h")].filetype .. " " .. vim.bo.filetype end)()')
        self.assertEqual(out, 'c cpp')

    # ---- Novidades: atalhos de código, procurar, clangd, depurar ------------------------

    def test_fori_and_tab_becomes_a_for_in_the_template_style(self):
        file = self.write('snip.c', 'int main()\n{\n\tfori\n}\n')
        out = self.open(file, '(function() vim.lsp.enable({ "clangd_c", "clangd_cpp" }, false); vim.cmd.stopinsert(); '
                        'vim.api.nvim_win_set_cursor(0, { 3, 0 }); '
                        'vim.api.nvim_feedkeys(vim.keycode("A<Tab>"), "xt", false); '
                        'return table.concat(vim.api.nvim_buf_get_lines(0, 0, -1, false), "\\n") end)()')
        # Os campos (Tab de um para o outro) só dá para conferir digitando num terminal de verdade.
        self.assertEqual(out, 'int main()\n{\n\tfor(int i = 0; i < n; i++)\n\t{\n\t\t\n\t}\n}')

    def test_ctrl_p_finds_by_scattered_letters_and_alt_f_lists_the_lines(self):
        (self.home/'busca/.git').mkdir(parents=True)
        self.write('busca/src/soma.c', 'int soma(int a, int b) { return a + b; }\n')
        main = self.write('busca/main.c', 'int soma(int a, int b);\nint main() { return soma(1, 2); }\n')
        out = self.open(main, '(function() local list = rice_find("somc"); '
                        'vim.ui.input = function(_, cb) cb("soma(") end; '
                        'vim.fn.maparg("<A-f>", "n", false, true).callback(); '
                        'vim.wait(5000, function() return vim.bo.filetype == "qf" end); '
                        'local ll = vim.fn.getloclist(vim.fn.win_getid(vim.fn.winnr("#")), { title = 1, items = 1 }); '
                        'return list[1] .. " | " .. ll.title .. " | " .. vim.bo.filetype end)()')
        self.assertEqual(out, 'busca/src/soma.c | Procurar: soma(  (3) | qf')

    @unittest.skipUnless(shutil.which('clangd'), 'precisa do clangd')
    def test_clangd_marks_errors_while_typing_in_portuguese(self):
        file = self.write('lsp.c', '#include <stdio.h>\nint main()\n{\n\tprintf("%d\\n", y);\n\treturn 0;\n}\n')
        out = self.open(file, '(function() vim.wait(15000, function() return #vim.diagnostic.get(0) > 0 end); '
                        'local d = vim.diagnostic.get(0)[1]; local before = vim.diagnostic.config().virtual_text; '
                        'vim.fn.maparg("<A-e>", "n", false, true).callback(); '
                        'return tostring(before) .. " | " .. vim.diagnostic.config().virtual_text.format(d) end)()')
        self.assertEqual(out, 'false | ‘y’ não foi declarado')

    @unittest.skipUnless(shutil.which('gdb') and shutil.which('gcc'), 'precisa do gdb e do gcc')
    def test_f9_and_f5_stop_at_the_line_with_the_input_box_values(self):
        file = self.write('dbg/d.c', '#include <stdio.h>\nint main()\n{\n\tint a, b;\n\tscanf("%d %d", &a, &b);\n'
                          '\tint s = a + b;\n\tprintf("%d\\n", s);\n\treturn 0;\n}\n')
        self.boxes(file, '2 3\n')
        out = self.open(file, '(function() vim.api.nvim_win_set_cursor(0, { 6, 0 }); '
                        'vim.fn.maparg("<F9>", "n", false, true).callback(); '
                        'vim.fn.maparg("<F5>", "n", false, true).callback(); '
                        'local function vars() for _, b in ipairs(vim.api.nvim_list_bufs()) do '
                        'if vim.api.nvim_buf_get_name(b):match("Termdebug%-variables") then '
                        'return table.concat(vim.api.nvim_buf_get_lines(b, 0, -1, false), "\\n") end end return "" end; '
                        'vim.wait(20000, function() return vars():find("b%s+3") ~= nil end); '
                        'local p = vim.fn.sign_getplaced(vim.fn.bufnr("d.c"), { group = "TermDebug" })[1]; local pc; '
                        'for _, s in ipairs(p.signs) do if s.name == "debugPC" then pc = s.lnum end end; '
                        'return vars() .. "\\n## " .. tostring(pc) end)()', timeout=90)
        self.assertRegex(out, r'int\s+a\s+2\nint\s+b\s+3')
        self.assertTrue(out.endswith('## 6'), out)

    # ---- Questões pelo Competitive Companion ---------------------------------------------

    def start(self, port, *argv):
        """Um nvim headless que fica aberto, escutando questões; devolve (processo, socket)."""
        sock = self.home/f'nvim-{len(list(self.home.glob("nvim-*")))}.sock'
        env = dict(self.env(), LW_QUESTAO_PORTA=str(port))
        p = subprocess.Popen(['nvim', '--headless', '--listen', str(sock), *map(str, argv)], env=env, cwd=self.home,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.until(lambda: sock.exists() and self.remote(sock, 'exists("*nvim_exec2") && v:vim_did_enter') == '1')
        return p, sock

    def until(self, check, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            value = check()
            if value:
                return value
            time.sleep(.05)
        self.fail('não aconteceu a tempo')

    def remote(self, sock, expr):
        return subprocess.run(['nvim', '--server', str(sock), '--remote-expr', expr], capture_output=True, text=True,
                              env=self.env(), timeout=20).stdout.strip()

    def port(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            return s.getsockname()[1]

    def post(self, port, body, kind='application/json', method='POST'):
        """Manda como a extensão; devolve o status HTTP."""
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        try:
            conn.request(method, '/', data, {'Content-Type': kind})
            return conn.getresponse().status
        finally:
            conn.close()

    def problem(self, **changes):
        return dict({'name': 'A. Watermelon', 'group': 'Codeforces - Beta Round 4', 'interactive': False,
                     'url': 'https://codeforces.com/problemset/problem/4/A', 'memoryLimit': 64, 'timeLimit': 1500,
                     'tests': [{'input': '8\n', 'output': 'YES\n'}, {'input': '3\n', 'output': 'NO\n'}],
                     'input': {'type': 'stdin'}, 'batch': {'id': 'x', 'size': 1}}, **changes)

    def box(self, file, ext):
        name = f'{file.name}-{hashlib.sha256(str(file).encode()).hexdigest()[:12]}.{ext}'
        return (self.home/'.local/state/nvim/rice-run'/name).read_text()

    def shown(self, sock, file):
        self.until(lambda: self.remote(sock, 'expand("%:p")') == str(file))

    def test_a_problem_from_the_browser_opens_with_examples_and_limit(self):
        port = self.port()
        _, sock = self.start(port)
        self.assertEqual(self.post(port, self.problem()), 200)
        file = self.home/'Vscode/Codeforces/4A.cpp'
        self.shown(sock, file)
        text = file.read_text()
        self.assertTrue(text.startswith('// A. Watermelon\n// https://codeforces.com/problemset/problem/4/A\n\n#include <bits/stdc++.h>\n'), text)
        self.assertEqual((self.box(file, 'in'), self.box(file, 'out'), self.box(file, 'limite')),
                         ('8\n---\n3\n', 'YES\n---\nNO\n', '1.5\n'))
        # O cursor fica na linha vazia do main, e a coluna da direita abre.
        self.until(lambda: self.remote(sock, 'line(".")') == '13')
        self.assertEqual(self.remote(sock, 'winnr("$")'), '3')
        # De novo: o código e as caixas de quem já mexeu ficam.
        file.write_text('// meu\n')
        self.boxes(file, '5\n', 'NO\n')
        self.post(port, self.problem(url='https://codeforces.com/contest/4/problem/A'))
        self.post(port, self.problem(name='outra', url='https://cses.fi/problemset/task/1068', group='CSES - Intro'))
        self.shown(sock, self.home/'Vscode/CSES/outra.cpp')
        self.assertEqual((file.read_text(), self.box(file, 'in')), ('// meu\n', '5\n'))

    def test_a_whole_contest_creates_all_and_opens_the_first(self):
        port = self.port()
        _, sock = self.start(port)
        for letter in 'ABC':
            self.post(port, self.problem(url=f'https://codeforces.com/contest/9/problem/{letter}', batch={'id': 'b', 'size': 3}))
        folder = self.home/'Vscode/Codeforces'
        self.until(lambda: (folder/'9C.cpp').exists())
        self.shown(sock, folder/'9A.cpp')
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ['9A.cpp', '9B.cpp', '9C.cpp'])

    def test_names_never_leave_the_folder_and_bad_requests_are_refused(self):
        port = self.port()
        _, sock = self.start(port)
        self.assertEqual(self.post(port, self.problem(), kind='text/plain'), 403)   # o que um site conseguiria mandar
        self.assertEqual(self.post(port, b'', method='OPTIONS'), 403)
        for bad in (b'{quebrado', self.problem(url='file:///etc/passwd'), self.problem(name=7), [1]):
            self.assertEqual(self.post(port, bad), 200)
        self.post(port, self.problem(name='../../fora\\\n#include "x"', url='https://exemplo.com/a', group='../.. - x'))
        self.until(lambda: (self.home/'Vscode').exists() and list((self.home/'Vscode').rglob('*.cpp')))
        made = list((self.home/'Vscode').rglob('*.cpp'))
        self.assertEqual([p.relative_to(self.home).as_posix() for p in made], ['Vscode/questao/fora_include_x.cpp'])
        self.assertEqual(made[0].read_text().splitlines()[1], '// https://exemplo.com/a')

    def test_the_last_focused_nvim_gets_it_and_another_takes_over_the_port(self):
        port = self.port()
        first, one = self.start(port)
        _, two = self.start(port)       # abriu por último: é o do foco, mas a porta é do primeiro
        self.post(port, self.problem())
        self.shown(two, self.home/'Vscode/Codeforces/4A.cpp')
        self.assertEqual(self.remote(one, 'expand("%:p")'), '')
        first.kill()
        first.wait()
        def sent():
            try:
                return self.post(port, self.problem(url='https://codeforces.com/contest/5/problem/B')) == 200
            except OSError:
                return False
        self.until(sent)
        self.shown(two, self.home/'Vscode/Codeforces/5B.cpp')

    @unittest.skipUnless(shutil.which('g++'), 'precisa do g++')
    def test_ctrl_r_checks_the_examples_that_came_from_the_browser(self):
        port = self.port()
        _, sock = self.start(port)
        self.post(port, self.problem())
        file = self.home/'Vscode/Codeforces/4A.cpp'
        self.shown(sock, file)
        file.write_text('#include <iostream>\nint main() { int n; std::cin >> n; std::cout << (n > 2 && n % 2 == 0 ? "YES" : "NO"); }\n')
        out = self.panel(file, '<C-R>', 'casos certos')
        self.assertIn('[ OK ] 2/2 casos certos', out)
        self.assertIn('limite de 1.5 s', out)

    # ---- :Enviar -------------------------------------------------------------------------

    SOLUTION = ('// A. Watermelon\n// https://codeforces.com/contest/4/problem/A\n#include <iostream>\n'
                'int main() { int n; std::cin >> n; std::cout << (n > 2 && n % 2 == 0 ? "YES" : "NO"); }\n')

    def codeforces(self, answers):
        """API falsa: cada pedido leva a próxima resposta (a última repete)."""
        test = self
        test.asked = []
        class Api(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                test.asked.append(self.path)
                body = json.dumps(answers.pop(0) if len(answers) > 1 else answers[0]).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Api)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        os.environ['LW_CODEFORCES_API'] = f'http://127.0.0.1:{server.server_port}'
        self.addCleanup(os.environ.pop, 'LW_CODEFORCES_API')

    def solution(self, text=None, out='YES\n---\nNO\n', handle='fulano'):
        file = self.write('Vscode/Codeforces/4A.cpp', text or self.SOLUTION)
        self.boxes(file, '8\n---\n3\n', out)
        if handle:
            (self.home/'.local/state/nvim/rice-codeforces').write_text(handle + '\n')
        return file

    def fetch(self, port, headers=None):
        """Pergunta por um envio, como a cph-submit; devolve (status, JSON)."""
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        try:
            conn.request('GET', '/getSubmit', headers={'cph-submit': 'true'} if headers is None else headers)
            answer = conn.getresponse()
            return answer.status, json.loads(answer.read() or 'null')
        finally:
            conn.close()

    def output(self, sock):
        """O texto do painel de saída."""
        return self.remote(sock, "luaeval('(function() for _, b in ipairs(vim.api.nvim_list_bufs()) do "
                                 'if vim.api.nvim_buf_get_name(b):match("%[saida%]$") then '
                                 'return table.concat(vim.api.nvim_buf_get_lines(b, 0, -1, false), "\\n") end end '
                                 "return \"\" end)()')")

    def sent(self, port):
        return self.until(lambda: (lambda d: d if not d['empty'] else None)(self.fetch(port)[1]), 25)

    @staticmethod
    def result(number, **changes):
        return dict({'id': number, 'creationTimeSeconds': 1, 'problem': {'contestId': 4, 'index': 'A'}}, **changes)

    @unittest.skipUnless(shutil.which('g++'), 'precisa do g++')
    def test_enviar_checks_the_examples_hands_the_code_once_and_shows_the_verdict(self):
        old = self.result(10, verdict='OK', passedTestCount=9)
        self.codeforces([{'status': 'OK', 'result': [old]}, {'status': 'OK', 'result': [self.result(11, verdict='TESTING'), old]},
                         {'status': 'OK', 'result': [self.result(11, verdict='WRONG_ANSWER', passedTestCount=4,
                                                                 timeConsumedMillis=46, memoryConsumedBytes=1048576), old]}])
        port, file = self.port(), self.solution()
        self.start(port)                      # o dono da porta é outro nvim
        _, sock = self.start(port, file)
        self.assertEqual(self.fetch(port), (200, {'empty': True}))
        self.remote(sock, 'execute("Enviar")')
        got = self.sent(port)
        self.assertEqual(got, {'empty': False, 'problemName': 'A. Watermelon', 'languageId': 89, 'sourceCode': self.SOLUTION,
                               'url': 'https://codeforces.com/contest/4/problem/A'})
        self.assertEqual(self.fetch(port)[1], {'empty': True})
        out = self.until(lambda: (lambda t: t if 'Wrong' in t else None)(self.output(sock)), 25)
        self.assertIn('[ OK ] 2/2 casos certos', out)
        self.assertIn('[ FAIL ] Wrong answer no teste 5  (46 ms, 1.0 MB)', out)
        self.assertIn('handle=fulano', self.asked[0])
        # O mesmo código de novo: avisa antes, porque o site recusaria.
        self.remote(sock, r'luaeval("(function() vim.fn.confirm = function(m) vim.g.pergunta = m return 1 end end)()")')
        self.remote(sock, 'execute("Enviar")')
        self.assertIn('já enviou exatamente este código', self.remote(sock, 'g:pergunta'))
        self.assertEqual(self.fetch(port)[1], {'empty': True})

    @unittest.skipUnless(shutil.which('g++'), 'precisa do g++')
    def test_enviar_sends_nothing_with_a_wrong_example_or_a_compile_error(self):
        self.codeforces([{'status': 'OK', 'result': []}])
        port, file = self.port(), self.solution(out='NO\n---\nNO\n')
        _, sock = self.start(port, file)
        self.remote(sock, r'luaeval("(function() vim.fn.confirm = function(m) vim.g.pergunta = m return 1 end end)()")')
        self.remote(sock, 'execute("Enviar")')
        self.until(lambda: 'nada foi enviado' in self.output(sock), 25)
        self.assertEqual(self.remote(sock, 'g:pergunta'), 'Só 1 de 2 exemplos certos. Enviar mesmo assim?')
        self.remote(sock, 'execute("call setline(4, \'int main() { return x; }\')")')
        self.remote(sock, 'execute("Enviar")')
        self.until(lambda: 'FAIL' in self.output(sock) and 'casos certos' not in self.output(sock), 25)
        self.assertEqual(self.fetch(port)[1], {'empty': True})
        self.assertEqual(self.asked, [])

    @unittest.skipUnless(shutil.which('g++'), 'precisa do g++')
    def test_a_bad_username_is_said_and_nothing_is_sent(self):
        self.codeforces([{'status': 'FAILED', 'comment': 'handle: User with handle fulano not found'}])
        port, file = self.port(), self.solution(handle=None)
        saved = self.home/'.local/state/nvim/rice-codeforces'
        _, sock = self.start(port, file)
        self.remote(sock, r'luaeval("(function() vim.ui.input = function(_, f) f(vim.g.resposta) end end)()")')
        for answer, why in (('eu@exemplo.com', 'não é um nome de usuário'), ('fulano', 'o usuário fulano não existe')):
            self.remote(sock, f'execute("let g:resposta = \'{answer}\'")')
            self.remote(sock, 'execute("Enviar")')
            self.until(lambda: why in self.output(sock), 25)
            self.assertEqual(self.fetch(port)[1], {'empty': True})
            self.assertFalse(saved.exists())
        self.remote(sock, 'execute("EnviarUsuario https://codeforces.com/profile/Beltrano_1")')
        self.assertEqual(saved.read_text(), 'Beltrano_1\n')

    def test_only_the_extension_reads_the_code_and_an_old_submission_never_leaves(self):
        port = self.port()
        self.start(port)
        pending = self.home/'.local/state/nvim/rice-enviar.json'
        pending.write_text('{"empty":false}')
        self.assertEqual(self.fetch(port, headers={})[0], 403)      # um site não consegue pôr o cabeçalho
        self.assertTrue(pending.exists())
        os.utime(pending, (time.time() - 60,) * 2)
        self.assertEqual(self.fetch(port)[1], {'empty': True})
        self.assertFalse(pending.exists())

    @unittest.skipUnless(shutil.which('g++'), 'precisa do g++')
    def test_enviar_gives_up_without_firefox_and_the_manual_way_copies_and_opens(self):
        self.codeforces([{'status': 'OK', 'result': []}])
        port, file = self.port(), self.solution()
        _, sock = self.start(port, file)
        self.remote(sock, 'execute("Enviar")')
        self.until(lambda: 'o Firefox não respondeu' in self.output(sock), 30)
        self.assertEqual(self.fetch(port)[1], {'empty': True})
        self.remote(sock, r'luaeval("(function() vim.ui.open = function(u) vim.g.aberto = u end; '
                          r'vim.fn.setreg = function(r, t) vim.g.copiado = r .. t end end)()")')
        self.remote(sock, 'execute("Enviar!")')
        self.until(lambda: 'código copiado' in self.output(sock), 25)
        self.assertEqual(self.remote(sock, 'g:aberto'), 'https://codeforces.com/contest/4/submit')
        self.assertTrue(self.remote(sock, 'g:copiado').startswith('+// A. Watermelon'))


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
