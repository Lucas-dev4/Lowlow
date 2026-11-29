"""lw editor prepare: deixa o VSCode pronto para C e C++ depois que o lw setup o instala."""
# editor.py — com o VSCode escolhido ([system] editor = "vscode"), instala a extensão clangd (o code do Arch
# busca no Open VSX, que não tem a cpptools da Microsoft) e cria a pasta de exemplo vscode/ dentro dos
# Documentos do usuário (xdg-user-dir DOCUMENTS): hello.c, hello.cpp e um .vscode/ com settings.json e
# tasks.json para compilar e rodar com gcc/g++. As configurações gerais do VSCode não são tocadas.
# Pode rodar quantas vezes quiser: arquivo que já existe fica como está; a extensão instalada é pulada.
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import settings

EXTENSION = 'llvm-vs-code-extensions.vscode-clangd'
# Compila o arquivo aberto: .c com gcc, o resto com g++; o binário fica ao lado, com o mesmo nome.
BUILD = ('case "${fileExtname}" in .c) gcc -std=c17 ;; *) g++ -std=c++20 ;; esac'
         ' -Wall -Wextra -g "${file}" -o "${fileDirname}/${fileBasenameNoExtension}"')
TASKS = {'version': '2.0.0', 'tasks': [
    {'label': 'compilar', 'type': 'shell', 'command': BUILD, 'problemMatcher': ['$gcc'], 'group': 'build'},
    {'label': 'compilar e rodar', 'type': 'shell',
     'command': BUILD + ' && "${fileDirname}/${fileBasenameNoExtension}"',
     'problemMatcher': ['$gcc'], 'group': {'kind': 'build', 'isDefault': True}},
]}
SETTINGS = {
    'clangd.arguments': ['--header-insertion=never'],
    '[c]': {'editor.defaultFormatter': EXTENSION},
    '[cpp]': {'editor.defaultFormatter': EXTENSION},
    'files.exclude': {'**/hello': True},
}
FILES = {
    'hello.c': '#include <stdio.h>\n\nint main(void) {\n    printf("Olá do C!\\n");\n    return 0;\n}\n',
    'hello.cpp': '#include <iostream>\n\nint main() {\n    std::cout << "Olá do C++!\\n";\n    return 0;\n}\n',
    # O clangd lê estas opções para os dois (ele sabe a linguagem pela extensão do arquivo).
    'compile_flags.txt': '-Wall\n-Wextra\n',
    '.vscode/settings.json': json.dumps(SETTINGS, indent=4, ensure_ascii=False) + '\n',
    '.vscode/tasks.json': json.dumps(TASKS, indent=4, ensure_ascii=False) + '\n',
    'LEIA-ME.txt': ('Exemplo de C e C++ do LW. Abra esta pasta no VSCode (code .), abra hello.c ou hello.cpp\n'
                    'e aperte Ctrl+Shift+B: compila com gcc/g++ e roda no terminal do VSCode.\n'
                    'A extensão clangd completa o código e mostra os erros enquanto você digita.\n'),
}


def folder():
    """A pasta do exemplo: vscode/ dentro dos Documentos do usuário."""
    return Path(settings.user_dir('DOCUMENTS'))/'vscode'


def write_new(path, text):
    """Grava só se ainda não existe (temp + rename); devolve True se gravou."""
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix='.lw-', dir=path.parent)
    try:
        with os.fdopen(handle, 'w') as stream:
            stream.write(text)
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return True


def extension(run=subprocess.run):
    """Instala a clangd no VSCode se faltar: 'instalada', 'já estava', ou por que não deu."""
    code = shutil.which('code')
    if not code:
        return 'sem o comando code: instale o VSCode e rode lw editor prepare'
    try:
        listed = run([code, '--list-extensions'], capture_output=True, text=True, timeout=60).stdout
        if EXTENSION in listed.lower().split():
            return 'já estava'
        p = run([code, '--install-extension', EXTENSION], capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        return f'não instalou: {exc}'
    return 'instalada' if p.returncode == 0 else 'não instalou: ' + ((p.stderr or p.stdout).strip()[-200:] or f'code saiu com {p.returncode}')


def prepare(run=subprocess.run):
    """lw editor prepare: com o VSCode escolhido, a extensão clangd e a pasta de exemplo; com outro, nada."""
    chosen = settings.get('system', 'editor')
    if chosen != 'vscode':
        return {'editor': chosen, 'prepared': False, 'lines': []}
    where = folder()
    created = [name for name, text in FILES.items() if write_new(where/name, text)]
    status = extension(run)
    shown = str(where).replace(str(settings.home()), '~', 1)
    return {'editor': chosen, 'prepared': True, 'folder': str(where), 'created': created, 'extension': status,
            'lines': [f'VSCode para C/C++: extensão clangd {status}',
                      f'Pasta de exemplo do VSCode: {shown} (abra com: code {shown})']}
