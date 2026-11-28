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
(preenchido no fim)
