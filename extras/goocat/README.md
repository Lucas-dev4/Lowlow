# O gato

Um gatinho que mora na borda de baixo da tela: anda, se lava, brinca, dorme de noite e corre atrás do mouse se você cutucar demais.

O gato **não é meu**: é o GooCat, do [Goo Shell](https://github.com/exoxeph/goo-shell), feito por [exoxeph](https://github.com/exoxeph) para o GNOME Shell. O desenho, as poses, os movimentos e a rotina são dele. Aqui tem só a adaptação para o Hyprland.

## Usar

Ele abre sozinho no login. À mão:

```sh
goocat
```

`goocat snow` abre o branco, `goocat awake` ignora a hora de dormir e `goocat stop` fecha. Para o terminal não ficar preso: `goocat & disown`.

| Mouse | Ele |
|---|---|
| clique | ganha carinho e solta corações |
| dois cliques | dá uma patada |
| segurar | dá o bote |
| scroll | rola |
| botão direito | troca de cor |
| 4 toques em 4 segundos | persegue o cursor por 15 segundos |

Só o corpo do gato recebe o mouse; no resto da borda o clique passa direto.

## O que ele faz sozinho

De tempos em tempos, acordado, ele escolhe uma coisa:

| Nome | O que é |
|---|---|
| `novelo` | cai um novelo e ele corre atrás, dá patadas e um bote; clique no novelo para jogar longe |
| `vagalume` | segue um vaga-lume com os olhos e pula nele |
| `corrida` | dispara de um lado para o outro da tela e fica tonto |
| `chama` | olha para você, mia e chama com a pata |
| `danca` | balança com a música, quando algum player está tocando (qualquer um com MPRIS) |
| `comida` | come na tigela, de manhã e no fim da tarde |
| `paozinho` | amassa pãozinho antes de deitar |

Fora isso ele passeia, se lava, se espreguiça e dorme. Para ver todas em seguida, sem esperar:

```sh
goocat show
```

Ou só uma, pelo nome: `goocat novelo`.

## Ajustar

Em `~/.config/lw/config.toml` (vale quando o gato abre de novo):

```toml
[system]
cat = "on"       # o padrão; "off" não abre no login nem pede os pacotes
cat_pause = 80   # o padrão: segundos entre uma ação e outra, em média
```

Tamanho, velocidade, a chance de brincar (`PLAY`) e o resto são as constantes do começo do `hypr.js`.

## Dependências

```sh
sudo pacman -S --needed gjs gtk4-layer-shell
```

## Licença e créditos

Esta pasta é **GPL-3.0-or-later** (texto em [LICENSE](LICENSE)), como o Goo Shell; a licença MIT do resto do LowLow não vale aqui.

- Do Goo Shell, sem mudanças, commit [`94d11c7`](https://github.com/exoxeph/goo-shell/tree/94d11c7e0ee72f3ab324eedf6212ece74e4341c0/extensions/goocat%40local): `act.js`, `day.js`, `perch.js`, `quirks.js` e `cat/`.
- Do LowLow, dezembro de 2026: `hypr.js`, que faz o papel de `figure.js`, `cat.js` e `life.js` em GTK4 + gtk4-layer-shell e acrescenta a perseguição do mouse, os passeios, as brincadeiras e o sono animado; `coisas.js`, que desenha o novelo, a tigela, os corações e as notas; e `goocat.py`, que o abre. Escritos com o Claude.
