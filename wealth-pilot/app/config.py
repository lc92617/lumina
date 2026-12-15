"""app 配置入口：仅 re-export 根 config.py 的唯一真相源。

所有环境变量读取、连接端点与凭据都定义在根 config.py，本文件不重复读取，
避免同一变量出现两个来源。业务代码可用 `from app.config import X` 或
`import config` 两种方式，取到的是同一份值。
"""
import sys
from pathlib import Path

root_dir = str(Path(__file__).resolve().parent.parent)
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

from config import *  # noqa: F401,F403
