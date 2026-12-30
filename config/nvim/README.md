# NEOVIM

O editor padrão do LW: Neovim com atalhos de VSCode, cores do wallpaper e um botão de compilar e rodar. Feito para C/C++ e Assembly, mas serve para qualquer linguagem.

Abre com `nvim arquivo`, pelo "Abrir no Neovim" do Nemo ou pelo `Ctrl+T` → `nvim` no terminal. No `lw setup`, a tecla `e` escolhe entre Neovim e VSCode.

## O que faz

Um `init.lua` só, sem distro, para o Neovim 0.12 ou mais novo. Os plugins vêm pelo `vim.pack`, o gerenciador que já vem no Neovim, e são só dois: `pywal.nvim` (as cores do wallpaper, que o LW escreve em `~/.cache/wal/colors-wal.vim`) e `which-key.nvim` (o mapa de atalhos). Na primeira abertura ele baixa os dois e já carrega, sem precisar fechar e reabrir. Abrir um arquivo já entra no modo de inserção, e o arquivo salva sozinho (ao sair do modo de inserção, ao trocar de janela e 300 ms depois de parar de digitar). A barra de baixo não usa plugin: mostra o modo, a branch, o arquivo, erros e avisos, se a indentação é TAB ou espaço, o tipo do arquivo e a posição. Trocar o wallpaper troca as cores na hora, também com o Neovim aberto. O resto vem do próprio Neovim, sem plugin: o clangd (completar e erros enquanto digita), o gdb pelo termdebug (depurar com F5), a busca de arquivos (`Ctrl+P`) e os atalhos de código (`fori` + `Tab`).

As cores do código usam a paleta inteira do wallpaper: o pywal.nvim sozinho pinta quase tudo com a mesma cor, então o `init.lua` dá uma cor para cada papel. Palavras de controle (`if`, `for`, `return`) ficam em color5, definições de função em color4, chamadas de função em color12, tipos em color3, strings em color2, números e constantes num laranja (mistura de color1 com color3), `#include`/macros em color6, campos de struct em color13, parâmetros em color11 itálico e comentários em color8 itálico. Quando a linguagem tem parser do treesitter (o C já vem com o Neovim), ele liga sozinho e separa campo, parâmetro e chamada; sem parser, vale a sintaxe antiga com as mesmas cores. No C++ (que não tem parser aqui) o `init.lua` ensina à sintaxe antiga os tipos da biblioteca padrão (`vector`, `string`, `map`, `unique_ptr`…, em lilás, mistura de color4 com color5, para não confundir com `int`), o `std::` e as chamadas `nome(`.

## Telas

### CÓDIGO

O arquivo aberto, à esquerda. TAB real de 4 colunas, a convenção de C e Assembly. `.asm`/`.nasm` abrem como NASM (x86-64) e `.s`/`.S` como GAS (ARM). O `.h` segue o par: com `b.cpp` ao lado é C++, com `b.c` (ou sem par) é C. O Neovim sozinho abriria todo `.h` como C++.

`:Org` (ou `Espaço`, `o`) organiza os espaços do arquivo; com uma seleção, `:'<,'>Org` (ou `Espaço`, `o` na seleção) organiza só aquele trecho. Em todo arquivo ele tira os espaços do fim das linhas e esvazia as linhas só de espaço (no Markdown os espaços do fim ficam, porque lá são quebra de linha). Por linguagem:

- **C e parecidos** (C++, Java, JS…): reindenta pela regra da linguagem com TAB e cola `if`, `for`, `while` e `switch` no parêntese (`for (` vira `for(`). Strings, comentários e linhas `#if` não mudam.
- **Assembly** (NASM e GAS): monta colunas sem reindentar. Rótulos (também `msg db …`) e `section`/`global`/`%define` ficam na margem, instruções com 1 TAB, operandos numa coluna e comentários do fim da linha alinhados em cada bloco de código. Um `;` dentro de aspas não conta como comentário.
- **Outros**: cada nível de indentação vira um TAB.

Tudo volta com um `Ctrl+Z` só. No fim aparece quantas linhas mudaram, ou "nada a mudar".

**Exemplo:** quero arrumar um arquivo colado da internet: `Esc`, `Espaço`, `o`. Em NASM, `mov   rax,1    ; write` vira `<TAB>mov     rax,1  ; write`, alinhado com as linhas de cima e de baixo.

Blocos dobram como no VSCode: funções, `if`, `for`, `while`, `struct` e qualquer `{ }` encolhem até a primeira linha, que fica com as cores do código e a contagem no fim (`int soma(int *v, int n) {  ··· 6 linhas }`). Ao lado do número da linha, `▾` marca um bloco aberto e `▸` um fechado; clicar troca. `Ctrl+Shift+[` encolhe e `Ctrl+Shift+]` abre o bloco do cursor (`Alt+[` e `Alt+]` fazem o mesmo, para teclado ABNT2); `Espaço`, `z` encolhe tudo e `Espaço`, `Z` abre tudo. O arquivo sempre abre com tudo aberto. Em C, C++ e parecidos quem decide os blocos são as `{ }` (as de strings e comentários não contam); com a `{` sozinha na linha de baixo, o bloco começa na linha de cima, então a seta fica no `for(...)`, no `if`, no `else` e na assinatura, e dobrado aparece `for(...) {  ··· 5 linhas }`. Em Assembly cada rótulo dobra até o próximo (`.loop:` dobra dentro da função); nas outras linguagens decide o treesitter ou a indentação.

Arquivo novo já abre com um modelo, e o cursor no lugar de escrever: `.c` com `<stdio.h>` e o `main` (ou só `#include "b.h"`, se o `b.h` já existe), `.cpp` com `<bits/stdc++.h>`, `#define int long long`, `signed main()` e a entrada rápida (`sync_with_stdio(false)` e `cin.tie(NULL)`), `.h`/`.hpp` com a guarda `#ifndef B_H`, `.asm` com `section .text` e `_start` saindo pelo `exit`. No `.c` e no `.cpp`, a `{` e a `}` do `main` ficam cada uma na sua linha. Se nada for digitado, o arquivo não é criado.

### FERRAMENTAS DE C

Para trabalhos com vários arquivos (`main.c` + `b.c` + `b.h`):

- **`Ctrl+R` junta os arquivos.** O programa é o arquivo com `main` mais os fontes que ele usa: `#include "b.h"` traz o `b.c` da mesma pasta (em C++, `.cpp`/`.cc`/`.cxx`), e o que o `b.c` e o `b.h` incluem entra em cadeia. Exercícios soltos na mesma pasta ficam de fora. Funciona de qualquer arquivo: no `b.c` ele acha o arquivo com `main` que inclui o `b.h`, e as caixas de entrada e saída usadas são as dele.
- **Erros no código.** Erros e avisos do compilador deixam um `●` discreto na lateral da linha e entram na contagem da barra de baixo; a mensagem só aparece quando você quer. `Alt+E` mostra: a mensagem no fim de cada linha com erro (sublinhada) e, embaixo do código, a lista das linhas com erro (`b.c:11  erro   ‘x’ não foi declarado…`), onde `Enter` ou duplo clique leva até a linha, mesmo no `b.h`. `Alt+E` de novo esconde tudo e volta só ao `●`. A escolha vale para as próximas compilações. `Alt+Shift+E` vai direto para o próximo erro. Somem na próxima compilação sem erro. O gcc não tem tradução para português do Brasil, então o `init.lua` traduz as mensagens mais comuns (no painel e nas marcações: `‘vis’ não foi declarado neste escopo`, `esperava ‘;’ antes de ‘return’`…); o que está entre ‘ ’ é o seu código e não muda, e mensagem sem tradução fica em inglês (a tabela é a `GCC_PT`).
- **`:Alterna`** (`Alt+H`, `Espaço`, `h`): troca entre `b.c` e `b.h` (`.cpp` e `.hpp`); se o par não existe, pergunta se cria.
- **`:Prototipos`** (`Espaço`, `p`): lê as funções do `.c` pelo treesitter e deixa o `.h` igual: corrige declaração com assinatura diferente, acrescenta as que faltam antes do `#endif` e deixa de fora as `static` e o `main`. Nunca apaga: uma declaração do `.h` sem função no `.c` só é avisada (pode estar em outro arquivo). Volta com `Ctrl+Z` no `.h`. Só C.
- **`:Asm`** (`Espaço`, `a`): abre à direita o Assembly que o gcc gera para o arquivo, em sintaxe Intel (a do NASM), sem as diretivas internas. As instruções da linha do cursor ficam destacadas e o asm se atualiza ao salvar. `:Asm` usa `-O0`; `:Asm 2` usa `-O2`, para comparar. `q` fecha.
- **`:Memoria`** (`Espaço`, `v`): compila sem otimização e roda uma vez com a caixa de entrada, procurando vazamento de `malloc`, acesso fora do vetor, uso depois do `free` e `free` duplo, com o arquivo e a linha de cada erro. Usa o valgrind quando ele funciona; no CachyOS ele não inicia (o glibc vem sem os símbolos que ele exige), e o `:Memoria` usa o sanitizer de endereço do gcc, que acha os mesmos erros.

**Exemplo:** mudei os parâmetros de `inserir` no `b.c`: `Espaço`, `p` corrige o `b.h`; `Ctrl+R` compila `main.c` + `b.c`; deu erro no `b.h`: `Alt+E` abre a lista e `Enter` me leva até a linha.

### COMPLETAR E ERROS ENQUANTO DIGITA

Em C e C++ o clangd (pacote `clang`) liga sozinho. Sem `compile_commands.json`, ele usa os mesmos padrões do `Ctrl+R` (C23 e C++20), então o `bits/stdc++.h` e o `bool` do C23 funcionam.

- **Completar.** O menu abre ao digitar letras, `.`, `->` e `::`, sem nada escolhido. `Tab` aceita o primeiro item; as setas escolhem outro e `Enter` aceita o escolhido. Sem escolha, o `Enter` fecha o menu e quebra a linha, então `return` + `Enter` não trava. Função entra como `printf(` com o cursor dentro. `Ctrl+Espaço` abre o menu à força.
- **Erros enquanto digita.** Seguem a mesma regra dos erros da compilação: só o `●` na lateral e a contagem na barra; `Alt+E` mostra as mensagens no fim da linha, traduzidas como as do gcc (`‘y’ não foi declarado`). Quando o mesmo erro vem do clangd e do `Ctrl+R`, aparece uma vez só e conta uma vez na barra. Sem compilação com erro, `Alt+Shift+E` anda pelos erros do clangd.
- **Navegar.** `F12` vai para a definição, também no `b.h` ou no `b.c`. `Shift+F12` lista onde o nome é usado, embaixo do código (`Enter` vai, `q` fecha). `F2` renomeia em todos os arquivos. `Alt+K` mostra a documentação e `Ctrl+.` aplica a correção que o clangd sugere.

Num projeto de placa (PLACA) o clangd fica desligado: sem o `compile_commands.json` ele não acharia o `Arduino.h` e marcaria tudo como erro. Para ligar, gere o arquivo uma vez na pasta do projeto:

```sh
pio run -t compiledb
```

**Exemplo:** digito `vector<int> v(3);`, Enter, `v.pu` e `Tab`: vira `v.push_back(` com o cursor dentro.

### DEPURAR

Com o gdb, pelo termdebug que vem com o Neovim, para C, C++ e NASM. `F9` marca a linha (um `◆` vermelho na lateral; `F9` de novo desmarca). `F5` compila sem otimização e sem sanitizer, fecha a coluna de entrada e saída e abre o gdb com o programa. O teclado do programa vem da caixa de entrada (o primeiro caso), como no `Ctrl+R`. O programa para na primeira linha marcada e a linha atual fica destacada. Uma janela mostra as variáveis locais; `K` num nome mostra o valor.

Parado: `F10` passa pela linha, `F11` entra na função, `Shift+F11` sai dela, `F5` segue até a próxima marca e `Shift+F5` encerra. No fim, o gdb fecha e a coluna de entrada e saída volta. Se não compilar, os erros aparecem como no `Ctrl+R`. Na janela do gdb dá para digitar os comandos dele (`print v[3]`).

**Exemplo:** o resultado sai errado: `F9` na linha da conta, `F5`; a janela de variáveis mostra `a = 2`, `b = 3`, que vieram da caixa de entrada; `F10` e vejo o valor novo de `s`.

### PROCURAR

A pasta procurada é a do projeto (a que tem `.git`, `platformio.ini`, `Makefile`…); sem nada disso, a do arquivo.

- **`Ctrl+P`** procura um arquivo pelo nome: escreve `:find ` e a lista filtra enquanto você digita, com as letras fora de ordem (`somc` acha `src/soma.c`). `Enter` abre.
- **`Ctrl+Shift+F`** (ou `Alt+F`) procura um texto em todos os arquivos (palavra do cursor como sugestão). As linhas encontradas aparecem embaixo do código: `Enter` vai até a linha, `q` fecha. Usa o `ripgrep` (`fd` no `Ctrl+P`); sem eles, o `grep` e uma busca mais lenta.

**Exemplo:** onde mais eu chamo `inserir(`? `Ctrl+Shift+F`, `inserir(`, `Enter`.

### ATALHOS DE CÓDIGO

Uma palavra curta + `Tab`, no começo da linha ou depois de um espaço, vira um bloco pronto, no estilo dos modelos (`for(` colado e `{ }` em linhas próprias). `Tab` pula para o próximo campo e `Shift+Tab` volta.

| Palavra | Vira | Onde |
|---|---|---|
| `fori` / `forr` | `for(int i = 0; i < n; i++)` / o mesmo de trás para a frente | C, C++ |
| `wh`, `ifs`, `ife` | `while(…)`, `if(…)`, `if(…) … else …` | C, C++ |
| `sw` | `switch` com um `case` e o `default` | C, C++ |
| `st` | `typedef struct Nome { … } Nome;` | C, C++ |
| `fn` | função `int nome(void) { … }` | C, C++ |
| `pf` / `sf` | `printf("%d\n", x);` / `scanf("%d", &x);` | C, C++ |
| `fa` | `for(auto &x : v)` | C++ |
| `vi` / `rv` | `vector<int> v(n);` / lê o vetor com `cin` | C++ |
| `co` / `ci` | `cout << x << '\n';` / `cin >> x;` | C++ |
| `sys` / `exit` | chamada de sistema `write` / `exit(0)` | NASM |

A lista fica na tabela `SNIPPETS` do `init.lua`.

**Exemplo:** `fori`, `Tab`, `k`, `Tab`, `num`, `Tab`, `s++;` dá `for(int k = 0; k < num; k++)` com `s++;` dentro do bloco.

### ENTRADA e SAÍDA

Arquivos que o `Ctrl+R` sabe rodar (C, C++, NASM, ARM, Python, Lua, shell) abrem com uma coluna à direita: a entrada do programa em cima e a saída embaixo. Não é um terminal: o que o programa lê vem da caixa de entrada, que fica guardada por arquivo. Com vários casos separados por uma linha `---` e a saída esperada preenchida (`Alt+O`), o `Ctrl+R` confere caso por caso e mostra a diferença. Os casos são só os das caixas: arquivos como `a1.in`/`a1.out` na pasta não são usados.

Cada caso mostra o tempo e o pico de memória do programa, como num juiz online (`caso 1: OK  (0.31 s, 12 MB)`), e para no limite de tempo: 10 s, ou o que você escolher para aquele arquivo com `:Limite 1` (vale `:Limite 0.5`; `:Limite` sozinho mostra o atual e `:Limite 0` volta ao padrão). Quem passa do limite aparece como `caso 3: ERRO  passou do limite de 1 s`. A execução comum (sem casos) também termina com o tempo e a memória, só do programa, sem contar a compilação. Em C++ o `Ctrl+R` liga o sanitizer, que deixa o programa mais lento e com mais memória; o tempo serve para comparar versões, não como o tempo exato do juiz. A memória vem do `/proc` enquanto o programa roda (precisa do `python3`); um programa que acaba em menos de 1 ms fica sem ela.

**Exemplo:** quero testar um exercício com dois exemplos e limite de 1 s: abro `a.cpp`, `:Limite 1`, escrevo `3 4`, uma linha `---` e `10 20` na entrada; `Alt+O`, escrevo `7`, `---`, `30`; `Ctrl+R`. A saída mostra `caso 1: OK  (0.00 s, 3.1 MB)` e `caso 2: OK  (…)`.

### QUESTÕES DO CODEFORCES

Um clique no Firefox e a questão abre pronta no Neovim. Precisa da extensão [Competitive Companion](https://addons.mozilla.org/firefox/addon/competitive-companion/), sem configurar nada nela. Com o Neovim aberto, entre na questão e clique no `+` verde da extensão:

- cria e abre `~/Vscode/Codeforces/4A.cpp` com o modelo, o nome e o link da questão no topo;
- põe os exemplos nas caixas de entrada e de saída esperada, separados por `---`;
- ajusta o `:Limite` para o da questão.

Aí é escrever e apertar `Ctrl+R`. `:Questao` abre a página da questão no navegador. Outros sites que a extensão lê (AtCoder, CSES…) vão cada um para a sua pasta em `~/Vscode`.

Clicar de novo numa questão que já existe só abre o arquivo: o código e as caixas já preenchidas não mudam. Na página de um contest, a extensão manda todas as questões; ele cria todas e abre a primeira. Com vários Neovim abertos, a questão vai para o último que você usou. O Neovim só escuta o próprio PC (porta 27121) e não executa nada do que chega.

**Exemplo:** abro a 4A no Firefox, clico no `+`, leio `caso 1: OK` depois de escrever a solução e apertar `Ctrl+R`, e mando com `:Enviar`.

**Enviar.** `:Enviar` confere os exemplos e, se todos passam, manda a solução para o Codeforces pelo Firefox, onde você já está logado. Precisa do Firefox aberto e da extensão [cph-submit](https://addons.mozilla.org/firefox/addon/cph-submit/), que abre a página, preenche e envia sozinha. O resultado aparece na saída, com o tempo e a memória: `[ OK ] Accepted  (46 ms, 0.7 MB)`. Na primeira vez ele pergunta o seu usuário do Codeforces, o nome que aparece no site e não o e-mail, só para consultar o resultado na API pública (vazio envia sem mostrar o resultado). `:EnviarUsuario nome` troca.

Com exemplo errado, sem exemplos ou com um código igual a um que você já mandou por aqui, ele pergunta antes; se não compilar, nada sai. O envio vale de verdade: num contest, resposta errada conta penalidade. Se o Firefox não buscar o código em uns 12 s, o envio é cancelado e não sai depois. `:Enviar!` é o plano B: copia o código e abre a página de envio, para você colar. C++ vai como G++20, C como C11 e Python como PyPy 3.

### PLACA

Arquivos C, C++ e `.ino` numa pasta com `platformio.ini` (ESP32, Arduino) entram neste modo sozinhos: a barra de baixo mostra `PLACA` e a porta USB. O `Ctrl+R` compila, grava na placa e deixa o serial aberto na saída; `Ctrl+R` de novo grava outra vez, e `q` na saída fecha o serial. Sem placa ligada, ele só compila e avisa. No menu do `Espaço`, `b` só compila e `m` só abre o serial. O serial aqui é só leitura.

**Exemplo:** quero começar um projeto de ESP32: no terminal, dentro de uma pasta vazia, rodo o comando abaixo, abro `nvim src/main.cpp`, escrevo o código e aperto `Ctrl+R`.

```sh
pio project init -b esp32dev -O framework=arduino -O monitor_speed=115200
```

### MAPA DE ATALHOS

`F1` mostra todos os atalhos do modo atual, cada um com a descrição. No modo normal, `Espaço` abre um menu curto com o que é mais usado (salvar, rodar, organizar, cores, atualizar plugins).

**Exemplo:** esqueci como abrir a saída esperada: `F1`, e na lista está `Alt+O  Caixa de saída esperada do Ctrl+R`.

## Atalhos

| Tecla | Onde | Faz |
|---|---|---|
| `F1` | qualquer modo | mapa de atalhos |
| `Espaço` | modo normal | menu: `s` salvar, `q` sair, `o` organizar, `r` rodar, `b` compilar para a placa, `m` serial da placa, `i` entrada, `e` saída esperada, `l` limite de tempo, `1` `2` `3` código/entrada/saída, `t` terminal, `c` cores, `u` atualizar plugins, `h` .c/.h, `p` protótipos, `a` asm, `v` memória, `d` depurar, `f` procurar arquivo, `/` procurar texto, `z`/`Z` encolher/abrir tudo, `?` todos os atalhos |
| `Ctrl+S` / `Ctrl+Q` | qualquer modo | salva / sai (pergunta se algo não foi salvo) |
| `Ctrl+Z` / `Ctrl+Y` | qualquer modo | desfaz / refaz |
| `Ctrl+C` / `Ctrl+X` / `Ctrl+V` | qualquer modo | copia / recorta (sem seleção, a linha inteira) / cola, pelo clipboard do sistema |
| `Ctrl+A` | qualquer modo | seleciona tudo |
| `Ctrl+/` | qualquer modo | comenta ou descomenta a linha ou a seleção |
| `Shift+setas` | qualquer modo | seleciona; seta sem Shift cancela |
| `Alt+↑` / `Alt+↓` | código | move a linha ou a seleção |
| `o` | modo normal | volta para a inserção (não abre linha nova) |
| `Ctrl+R` | qualquer modo | compila e roda o arquivo (no modo PLACA, grava e abre o serial) |
| `Alt+I` / `Alt+O` | qualquer modo | abre, troca ou fecha a caixa de entrada / de saída esperada |
| `Alt+←` / `Alt+→` | qualquer modo | vai para o código / para a entrada |
| `Alt+↑` / `Alt+↓` | coluna da direita | vai para a entrada / para a saída |
| `q` | saída | fecha a saída e para o programa |
| `Ctrl+T` | qualquer modo | abre um Kitty separado em `~/Vscode` |
| `Alt+E` | qualquer modo | mostra / esconde as mensagens de erro no código e a lista dos erros (escondidas, fica só o `●` na lateral) |
| `Alt+Shift+E` | qualquer modo | vai para o próximo erro |
| `Alt+H` | qualquer modo | troca entre `.c` e `.h` |
| `Ctrl+Shift+[` / `Ctrl+Shift+]` | código | encolhe / abre o bloco do cursor (também `Alt+[` / `Alt+]`) |
| `Tab` | inserção | atalho de código (`fori`…), aceita o item do menu de completar, pula para o próximo campo ou TAB |
| `Ctrl+Espaço` | inserção, C/C++ | abre o menu de completar |
| `F12` / `Shift+F12` | C/C++ | vai para a definição / lista onde o nome é usado |
| `F2` | C/C++ | renomeia em todos os arquivos |
| `Alt+K` / `Ctrl+.` | C/C++ | documentação do nome / correção sugerida |
| `F9` | código | marca / desmarca a linha para o depurador |
| `F5` / `Shift+F5` | qualquer modo | depura (ou continua até a próxima marca) / encerra |
| `F10` / `F11` / `Shift+F11` | depurando | passa pela linha / entra na função / sai da função |
| `Ctrl+P` | qualquer modo | procura arquivo pelo nome |
| `Ctrl+Shift+F` | qualquer modo | procura texto no projeto (também `Alt+F`) |
| clique em `▾`/`▸` | código | encolhe / abre o bloco |

## Comandos `lw`

O `lw` só guarda qual editor o `lw setup` instala, em `[system] editor`:

```sh
lw editor get --json
```

```json
{"ok": true, "action": "editor get", "data": {"editor": "neovim", "name": "Neovim",
 "choices": [{"id": "neovim", "name": "Neovim"}, {"id": "vscode", "name": "VSCode"}]}, "warnings": []}
```

```sh
lw editor set vscode --json
```

Dentro do Neovim:

- `:Org` organiza os espaços do arquivo inteiro; `:'<,'>Org`, só da seleção.
- `:RiceTheme` recarrega as cores do wallpaper.
- `:Alterna`, `:Prototipos`, `:Asm [nível]`, e `:Memoria`: veja FERRAMENTAS DE C.
- `:Limite [segundos]` mostra ou muda o limite de tempo de cada caso do arquivo: veja ENTRADA e SAÍDA.
- `:Questao` abre no navegador a questão do arquivo e `:Enviar` manda a solução (`:Enviar!` copia e abre a página): veja QUESTÕES DO CODEFORCES.
- `:LwUpdate` procura atualizações dos plugins e mostra o que muda; `:w` confirma, `:q` desiste. O nome antigo, `:RiceUpdate`, ainda funciona e avisa do novo.

## Dependências

Obrigatórias (o `git` é o que o `vim.pack` usa para baixar os plugins):

```sh
sudo pacman -S --needed neovim git
```

Opcionais: o que some sem cada uma.

```sh
sudo pacman -S --needed base-devel wl-clipboard nasm aarch64-linux-gnu-gcc qemu-user python lua clang gdb fd ripgrep
```

`base-devel` (o `gcc`/`g++` do `Ctrl+R` em C e C++), `wl-clipboard` (`Ctrl+C`/`Ctrl+V` com os outros programas), `nasm` (Assembly x86-64), `aarch64-linux-gnu-gcc` e `qemu-user` (Assembly ARM), `python` e `lua` (rodar esses arquivos; o `python` também mede o tempo e a memória dos casos), `clang` (o clangd: completar e erros enquanto digita), `gdb` (depurar com F5), `fd` e `ripgrep` (`Ctrl+P` e `Ctrl+Shift+F` mais rápidos). O modo PLACA pede `platformio-core` e o usuário no grupo `uucp`. O `Ctrl+T` usa o `kitty`, que já é do SISTEMA.

## Problemas comuns

**Na primeira abertura apareceu "Não consegui instalar os plugins".** Faltou internet ou o `git`. O Neovim abre assim mesmo, com o tema embutido e sem o mapa de atalhos (o `F1` mostra a lista simples). Na próxima abertura com internet ele baixa e carrega.

**Apareceu "Este init.lua pede o Neovim 0.12 ou mais novo".** O `vim.pack` só existe a partir do 0.12. Veja a versão e atualize:

```sh
nvim --version
```

```sh
sudo pacman -S neovim
```

**As cores não seguem o wallpaper.** Falta o arquivo que o LW escreve, ou o plugin. Rode o `lw sync` e, no Neovim aberto, `:RiceTheme`:

```sh
lw sync
```

**Quero voltar um plugin para a versão do repositório.** As versões ficam em `~/.config/nvim/nvim-pack-lock.json`. Reinstale o arquivo do projeto e peça ao `vim.pack` para seguir o lockfile:

```sh
python3 scripts/install.py --apply
```

```sh
nvim --headless -c 'lua vim.pack.update(nil, { target = "lockfile", force = true })' -c 'qa'
```

**`unknown type name 'bool'` (ou `'true' undeclared`) no `Ctrl+R`.** O `Ctrl+R` compila C com `-std=c23`, onde `bool`, `true` e `false` já são da linguagem; esse erro vem de um padrão antigo (até C17 eles pedem `#include <stdbool.h>`). Se o trabalho for corrigido num compilador antigo, ponha o `#include <stdbool.h>` mesmo assim: ele funciona em qualquer padrão, inclusive no C23. C++ compila com `-std=c++20`.

**`referência não definida` para uma função do `b.c` no `Ctrl+R`.** O `b.c` só entra se algum arquivo do programa tiver `#include "b.h"`, e o `b.h` e o `b.c` precisam ter o mesmo nome e estar juntos (`src/b.h` traz o `src/b.c`). Ponha o `#include` ou compile no terminal (`gcc -std=c23 main.c b.c -o prog`).

**`nenhum arquivo com main usa este`.** O arquivo aberto não tem `main`, e nenhum arquivo da pasta com `main` inclui o `.h` dele. Ponha o `#include "b.h"` no arquivo com `main`, ou abra esse arquivo e aperte `Ctrl+R` lá.

**O `Ctrl+Shift+[` não encolhe.** O teclado ABNT2 não tem o `[` no mesmo lugar, e alguns terminais não mandam a tecla. Use `Alt+[` / `Alt+]`, ou clique no `▾`.

**`Ctrl+/` não comenta.** Alguns terminais não mandam essa tecla. No Kitty funciona; em outro, use `gcc` no modo normal.

**O completar e os erros enquanto digita não aparecem.** Falta o clangd (`sudo pacman -S clang`), ou o arquivo é de um projeto de placa sem `compile_commands.json` (veja COMPLETAR E ERROS ENQUANTO DIGITA). Para ver se ele ligou: `:checkhealth vim.lsp`.

**O clangd acusa erro que o `Ctrl+R` não acusa.** Ele só conhece os padrões (C23 e C++20) e os arquivos da pasta. Para opções próprias, ponha um `compile_flags.txt` na pasta do projeto, com uma opção por linha (ex.: `-std=c17`).

**Cliquei no `+` e nada abriu.** O Neovim precisa estar aberto antes do clique. Veja se ele está com a porta (tem que aparecer `nvim`; se for outro programa, como o VSCode com o CPH, feche-o):

```sh
ss -ltnp | grep 27121
```

**O `:Enviar` diz que o Codeforces não registrou o envio.** Olhe a aba que o Firefox abriu: o código pode ser igual a um já enviado ("Você já enviou exatamente o mesmo código antes"), faltar o login ou ter um captcha. O motivo só aparece na página; a API não conta. `:Enviar!` faz o envio à mão. Se o usuário salvo é de outra pessoa, troque com `:EnviarUsuario nome`.

**O código passa no site e estoura o limite aqui.** O `Ctrl+R` em C++ usa o sanitizer, que é mais lento que o juiz. `:Limite 5` dá mais folga.

**Os casos não mostram a memória.** O medidor usa o `python3`; sem ele, só o tempo aparece. Programas que acabam em menos de 1 ms também ficam sem a memória.

**Sobrou `~/.local/share/nvim/lazy/` (ou `~/.config/nvim/lazy-lock.json`).** São do gerenciador antigo e não é mais lido. Pode apagar quando quiser; o LW não apaga.

## Onde fica

- Config: `config/nvim/init.lua`, instalada em `~/.config/nvim/init.lua` pelo `scripts/install.py`
- Versões dos plugins: `config/nvim/nvim-pack-lock.json` → `~/.config/nvim/nvim-pack-lock.json`
- Plugins baixados: `~/.local/share/nvim/site/pack/core/opt/`
- Cores: `~/.cache/wal/colors-wal.vim`, escrito pelo tema do LW (`extras/theme/`)
- Entradas, saídas esperadas e limites do `Ctrl+R` (`.in`, `.out`, `.limite`): `~/.local/state/nvim/rice-run/`; binários e a entrada do F5: `~/.cache/nvim/rice-run/`
- Escolha do editor: `[system] editor` em `~/.config/lw/config.toml` (padrão `"neovim"`)
