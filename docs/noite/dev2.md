# Noite — DISPOSITIVOS 2: btop, temperatura/uso ao vivo e saúde dos discos (2026-11-28)

Suíte no início: verde (448 testes, 1 skip).

## Plano
1. `extras/health.py` (novo, só leitura, sem root):
   - `live()`: uso de CPU (duas leituras de /proc/stat, 0,25 s), RAM e swap (/proc/meminfo),
     temperatura da CPU (hwmon coretemp/k10temp/zenpower), GPU (hwmon amdgpu; nvidia-smi só se a placa
     NVIDIA não estiver dormindo em runtime PM) e discos (hwmon nvme/drivetemp), com alertas de limite.
   - `disks()`: lsblk (modelo, série, espaço por partição montada) + o último registro do smartd
     (`-A` attrlog em `/var/lib/smartmontools/`, CSV legível sem root) → saúde, temperatura, desgaste,
     horas; guarda a "linha de base" em `~/.local/share/lw/disks.json` e avisa quando a saúde piora
     ou um contador (setores realocados, pendentes, erros de mídia) cresce; `ack` aceita o estado novo.
   - `check(notify)`: junta os alertas; com `--notify`, manda `notify-send` só dos novos.
   - `btop()`: abre `kitty --class lw-btop -e btop` destacado.
2. `cmd_devices.py`: `lw hw live|disks|ack|check|btop --json`.
3. `module.toml`: dependências `smartctl`/smartmontools, `btop`, `kitty`, `nvidia-smi` (opcionais) e
   config `cpu_temp_limit`, `gpu_temp_limit`, `disk_temp_limit`, `smartd_dir`.
4. `config/hypr/rice-integration.lua`: `window_rule` para a classe `lw-btop` flutuar centralizada
   (só regra; nenhum atalho do Hyprland novo).
5. GUI (`DevicesScreen.qml`): aba HARDWARE ganha o bloco AO VIVO (CPU %, RAM, temperaturas, relido a
   cada 2 s só com a aba aberta) e a linha DISCOS vira uma lista por disco com SMART; tecla `B` e botão
   BTOP; alerta em vermelho. Barra lateral mostra CPU/temperatura.
6. Testes com comandos e /sys falsos em `tests/test_cli_json.py`; README do módulo; pendências; commit.

## Resumo
- Feito: `lw hw live|disks|ack|check|btop` (`extras/health.py`), aba HARDWARE com AO VIVO (CPU/GPU/RAM, temperaturas, núcleos), SAÚDE DOS DISCOS (smartd: saúde, temperatura, desgaste, reserva, horas, espaço), avisos, botão/tecla `b` do btop; regra `lw-btop` flutuante no `rice-integration.lua`; smartmontools/btop/kitty/nvidia-utils no manifesto; README com a ativação do smartd e o timer de aviso.
- Testes: 7 novos em `tests/test_cli_json.py` (sysfs, /proc, smartd, lsblk, systemctl, nvidia-smi, notify-send e kitty falsos). Suíte verde.
- Pendências (docs/pendencias.md): conferir os nomes do NVMe no attrlog com um arquivo real; ativar o smartd e o drivetemp (comandos sudo no README); atalho global do btop fica para você escolher.
- Roteiro manual: 1) `lw hw live --json` e `lw hw disks --json` no terminal; 2) ativar o smartd pelo README, esperar uns segundos, `lw hw disks --json` deve mostrar `health` ≠ "sem dados"; 3) `install.py --apply` + `hyprctl reload`, abrir `lw devices`, `]` até HARDWARE, ver CPU/temperatura mudando a cada 2 s; 4) `b` abre o btop flutuando; 5) linha DISCO mostra os dois discos e o espaço; 6) `lw hw check --notify --json` com `cpu_temp_limit = 30` na config deve mandar uma notificação (e não repetir).
