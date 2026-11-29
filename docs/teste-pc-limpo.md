# Teste num PC limpo com o instalar.sh

Roteiro curto para um CachyOS recém-instalado com a edição **Hyprland**. Leva uns 15 minutos. Anote o que quebrar (comando, saída, print) e traga numa sessão "corrija o que quebrou no PC limpo: <erros>". O roteiro longo, com a lista do que é específico da máquina do autor, está em [teste-vm.md](teste-vm.md).

## Antes

- Entre no Hyprland com o seu usuário (de preferência um nome que não seja `lucas`, para pegar caminho fixo).
- Internet ligada. Não rode nada como root.
- Confira que a branch padrão do GitHub tem o `instalar.sh` (senão, depois do clone: `git -C ~/lowlow switch <branch>`).

## 1. Instalar (5 min)

Num kitty:

```sh
git clone https://github.com/Lucas-dev4/lowlow ~/lowlow && ~/lowlow/instalar.sh
```

Tem que acontecer, em ordem:

| Passo | Tem que aparecer |
|---|---|
| Conferindo o sistema | `[ OK ] sistema: cachyos` e `[ OK ] Hyprland instalado` |
| Pacotes mínimos | `[ OK ]` ou `falta` para git, python, lua, fish; se faltar algo, `Comando: sudo pacman -S --needed …` e `Instalar agora? [s/N]` |
| (responda `s`) | o pacman pede a senha e instala; nada de pacote "não encontrado" |
| Instalando os arquivos | lista de `novo`/`muda`, `Backup: backups/install-…`, passos `OK`/`AVISO` |
| Comando lw no PATH | `já está no PATH` (CachyOS) ou `linha adicionada em ~/.profile` |
| Módulos | abre a tela `LW SETUP` |
| Falta fazer à mão | o comando do greeter, o aviso do cliamp, "saia e entre de novo" |

No `lw setup`: deixe os módulos que quiser, `i` para instalar as dependências marcadas, confirme, `q` para sair. O `instalar.sh` termina com `[ OK ] LowLow instalado`.

## 2. Rodar de novo (1 min)

```sh
~/lowlow/instalar.sh
```

Tem que dizer `Já está tudo instalado; nada a mudar.`, **não** pedir pacman nem senha, e não duplicar a linha no `~/.profile`:

```sh
grep -c LowLow ~/.profile
```

(0 ou 1, nunca 2.)

## 3. Recusar a instalação (opcional)

Só dá para ver se no passo 1 faltava algum pacote mínimo (não desinstale nada para forçar: o fish é o shell padrão do CachyOS). Nesse caso, numa segunda máquina ou antes do passo 1, responda `n`: tem que sair com `nada foi instalado`, sem chamar o pacman e sem criar o `~/.local/bin/lw`.

## 4. Sessão (5 min)

1. Saia do Hyprland e entre de novo.
2. A Waybar sobe e o LW abre com `Super+BackSpace`.
3. `lw doctor` num terminal novo: anote todo `[ FAIL ]`. `[ WARN ]` de módulo desligado ou de pacote opcional é esperado.
4. `Super+M` (MÚSICA) e `Super+G` (JOGOS), se estiverem ligados.
5. Troque o wallpaper pela tela WALLPAPERS: as cores do LW, do kitty e da barra mudam.

## 5. Tela de login (manual, opcional)

```sh
python3 ~/lowlow/scripts/install.py --greeter | sudo install -m 644 /dev/stdin /var/lib/noctalia-greeter/greeter.toml
```

Saia da sessão: o greeter aparece com o seu usuário. Se der problema, pelo TTY (`Ctrl+Alt+F3`): `sudo sh /var/backups/rice-greeter/restore.sh`.

## Desfazer

```sh
lw backups list
```

```sh
python3 ~/lowlow/scripts/restore.py ~/lowlow/backups/NOME --apply
```

O `~/.profile` antigo fica em `~/lowlow/backups/instalar-*/profile`.
