# Noite — inventário "sem Noctalia" (2026-11-28)

Suíte no início: verde (448 testes, 1 skip).

## Plano
1. Varrer o repo por "noctalia" (código, configs, scripts, docs, testes) com arquivo:linha.
2. Ler a sessão real só com leitura: processos, binários, ~/.config/noctalia, hyprland.conf, systemd --user, D-Bus.
3. Ler docs/pendencias.md (anotações da 11B: loginctl, widget de notificações, volume do MÚSICA).
4. Escrever docs/sem-noctalia.md: usos no repo, funções na sessão, substitutos + risco, ordem de migração, tela de status no MENUS.
5. Commit só de docs/sem-noctalia.md (e deste arquivo). Nenhum código alterado.

## Resumo
- Feito: docs/sem-noctalia.md (commit 1dd1a59): usos no repo com arquivo:linha, 27 funções na sessão real, substituto e risco de cada uma, 8 sessões, tela "SEM NOCTALIA" no MENUS. Nenhum código mudou.
- Achados fortes: o Noctalia é o agente de polkit, BlueZ e Wi-Fi; bloqueia no loginctl e antes de suspender; o cachyos-hypr-noctalia traz as variáveis NVIDIA.
- Decisões em aberto: ficaram em docs/sem-noctalia.md §6 (o pedido era commitar só o documento; pendencias.md e este arquivo ficaram de fora do commit).
- Suíte: verde no começo e no fim (448, 1 skip).
- Roteiro manual: ler §2.2 e §3; `pkexec true` deve abrir a janela de senha do Noctalia; `echo $GBM_BACKEND` na sessão confirma se o /etc/profile.d/Hyprland.sh está valendo.
