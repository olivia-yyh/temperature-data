#!/bin/bash
# GitHub 仓库内的一键采集入口（三个脚本均与本文件同目录）
set -euo pipefail
cd "$(dirname "$0")"
python3 fetch_temperature.py
python3 fetch_extra_temps.py
python3 build_unified.py
