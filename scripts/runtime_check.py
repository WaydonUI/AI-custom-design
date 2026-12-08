"""Readable checks for optional runtimes used only by some routes."""
import shutil
import subprocess
from functools import lru_cache

NODE_HELP = ('workflow.py 组合页面提示词、公司网关生图和读图分析需要 Node.js 18 或以上版本{detail}。'
             '请从 https://nodejs.org 安装 LTS 版本后重试。')


@lru_cache(maxsize=None)
def require_node():
    executable = shutil.which('node')
    if not executable:
        raise RuntimeError(NODE_HELP.format(detail='，本机没有找到 node'))
    try:
        version = subprocess.run([executable, '--version'], capture_output=True, text=True, timeout=10).stdout.strip()
        major = int(version.lstrip('v').split('.')[0])
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise RuntimeError(NODE_HELP.format(detail='，无法读取本机 node 版本')) from None
    if major < 18:
        raise RuntimeError(NODE_HELP.format(detail=f'，本机是 {version}'))
    return version
