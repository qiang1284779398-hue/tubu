#!/usr/bin/env python3
"""一键安装可选依赖环境（v8.9.21）。

在 ~/.director_extras/venv 建独立虚拟环境，按 extras_requirements.txt
的锁定版本安装 rapidfuzz / jieba / scikit-learn / networkx / ruptures /
fastembed（ONNX 版 bge 向量模型，不依赖 torch——torch 官方 CPU 索引
在部分网络环境不可达，fastembed 走 PyPI 直装、模型文件约 95MB）。
包内工具通过 _extras.py 自动发现这个环境，系统 python 本身不被污染。
不带参数直接运行即可；--path 可改安装位置（改完请设环境变量
DIRECTOR_EXTRAS_VENV 指向它）。

    python3 tools/install_extras.py
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQ = ROOT / 'tools' / 'extras_requirements.txt'


def run(cmd: list[str]) -> None:
    print('+', ' '.join(cmd))
    subprocess.run(cmd, check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description='安装导演包可选依赖环境')
    ap.add_argument('--path', default=str(Path.home() / '.director_extras' / 'venv'))
    args = ap.parse_args()
    venv = Path(args.path).expanduser()
    if not (venv / 'bin' / 'python').exists() and not (venv / 'Scripts' / 'python.exe').exists():
        run([sys.executable, '-m', 'venv', str(venv)])
    py = str(venv / 'bin' / 'python') if (venv / 'bin' / 'python').exists() \
        else str(venv / 'Scripts' / 'python.exe')
    run([py, '-m', 'pip', 'install', '-q', '--upgrade', 'pip'])
    run([py, '-m', 'pip', 'install', '-q', '-r', str(REQ)])
    r = subprocess.run([py, '-c',
                        'import rapidfuzz, jieba, sklearn, networkx, ruptures, fastembed; '
                        'print("extras OK:", rapidfuzz.__version__, jieba.__version__, '
                        'sklearn.__version__, networkx.__version__, ruptures.__version__, '
                        'fastembed.__version__)'],
                       capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip()[-500:])
    return 0 if r.returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
