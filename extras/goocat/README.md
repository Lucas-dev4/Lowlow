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
| clique | ganha carinho |
| dois cliques | dá uma patada |
| segurar | dá o bote |
| scroll | rola |
| botão direito | troca de cor |
| 4 toques em 4 segundos | persegue o cursor por 15 segundos |

Só o corpo do gato recebe o mouse; no resto da borda o clique passa direto.

## Ajustar

Em `~/.config/lw/config.toml` (vale quando o gato abre de novo):

```toml
[system]
cat = "on"       # o padrão; "off" não abre no login nem pede os pacotes
cat_pause = 80   # o padrão: segundos entre uma ação e outra, em média
```

Tamanho, velocidade e o resto são as constantes do começo do `hypr.js`.

## Dependências

```sh
sudo pacman -S --needed gjs gtk4-layer-shell
```

## Licença e créditos

Esta pasta é **GPL-3.0-or-later** (texto em [LICENSE](LICENSE)), como o Goo Shell; a licença MIT do resto do LowLow não vale aqui.

- Do Goo Shell, sem mudanças, commit [`94d11c7`](https://github.com/exoxeph/goo-shell/tree/94d11c7e0ee72f3ab324eedf6212ece74e4341c0/extensions/goocat%40local): `act.js`, `day.js`, `perch.js`, `quirks.js` e `cat/`.
- Do LowLow, dezembro de 2026: `hypr.js`, que faz o papel de `figure.js`, `cat.js` e `life.js` em GTK4 + gtk4-layer-shell e acrescenta a perseguição do mouse, os passeios e o sono animado; e `goocat.py`, que o abre. Escritos com o Claude.
