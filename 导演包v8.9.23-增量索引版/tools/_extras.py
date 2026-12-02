#!/usr/bin/env python3
"""可选依赖引导（v8.9.21）：让包内工具用上 extras 环境的库，且不被毒化。

两条通道，按序尝试：
1. 内联：当前解释器能干净导入（导入异常含二进制不兼容，一律捕获，
   不许把宿主工具炸掉）→ 直接用。
2. 委派：找到 extras venv（环境变量 DIRECTOR_EXTRAS_VENV →
   ~/.director_extras/venv → ~/workspace/extras_venv），用它的 python
   以子进程重跑本工具（--worker 标记防递归）。重型二进制库（numpy/
   sklearn/onnxruntime）跨解释器注入会 ABI 冲突，子进程是唯一稳妥法。
两条都不通 → 调用方按「没装」降级，零依赖核心不受影响。
"""
from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path


def _venv_candidates() -> list[Path]:
    if os.environ.get('DIRECTOR_EXTRAS_DISABLE'):
        return []
    out = []
    env = os.environ.get('DIRECTOR_EXTRAS_VENV')
    if env:
        out.append(Path(env).expanduser())
    out.append(Path.home() / '.director_extras' / 'venv')
    out.append(Path.home() / 'workspace' / 'extras_venv')
    return out


def venv_python() -> str | None:
    for venv in _venv_candidates():
        for rel in ('bin/python', 'Scripts/python.exe'):
            py = venv / rel
            if py.is_file():
                return str(py)
    return None


def probe(module: str) -> bool:
    """当前解释器能否干净导入该模块（任何异常都算不能）。"""
    try:
        importlib.import_module(module)
        return True
    except Exception:
        return False


def ensure(module: str):
    try:
        return importlib.import_module(module)
    except Exception:
        return None


def delegate_if_needed(tool_file: str, deps: list[str]) -> int | None:
    """内联可用返回 None（调用方继续）；委派成功返回子进程退出码；
    无可用环境返回 -1（调用方打印降级提示）。--worker 在参数里时
    直接返回 None 防递归。"""
    if '--worker' in sys.argv:
        return None
    if all(probe(d) for d in deps):
        return None
    py = venv_python()
    if py is None:
        return -1
    argv = [py, tool_file, '--worker', *[a for a in sys.argv[1:]]]
    return subprocess.run(argv).returncode


def sanitize_proxy_env() -> None:
    """清掉 NO_PROXY 里的方括号 IPv6 条目：httpx 解析这类条目会直接崩，
    fastembed/huggingface_hub 的下载客户端首当其冲（2026-12-02 实测）。
    在导入 fastembed 前调用。"""
    for key in ('NO_PROXY', 'no_proxy'):
        raw = os.environ.get(key)
        if raw and '[' in raw:
            kept = [x.strip() for x in raw.split(',') if x.strip() and '[' not in x]
            os.environ[key] = ','.join(kept)


# 轻库白名单：纯 python 或自包含扩展（不拖 numpy/pandas），把 extras 的
# site-packages 注入当前进程后可安全 import。重库（sklearn/fastembed/
# ruptures 及其 numpy 栈）不在此列——注入会触发二进制 ABI 冲突，
# 它们只走 delegate_if_needed 的子进程委派。
LIGHT_MODULES = {'jieba', 'rapidfuzz', 'networkx'}


def import_light(module: str):
    """当前进程内导入轻库：直装环境直接导入；没有则注入 extras 的
    site-packages 再试。失败返回 None（调用方按没装降级）。"""
    mod = ensure(module)
    if mod is not None:
        return mod
    if module not in LIGHT_MODULES:
        return None
    import glob as _glob
    for venv in _venv_candidates():
        for sp in sorted(_glob.glob(str(venv / 'lib' / 'python*' / 'site-packages'))):
            if sp not in sys.path:
                sys.path.append(sp)
                mod = ensure(module)
                if mod is not None:
                    return mod
    return None
