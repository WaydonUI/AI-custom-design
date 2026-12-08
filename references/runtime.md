# 模型通用与按需依赖

本技能的流程、提示词和素材不绑定 Codex 或某个模型。支持技能目录的客户端按其规则加载完整目录；其他助手可读取 SKILL.md 及当前阶段所需参考文件，并接收对应素材。路径以实际技能目录和任务目录为准，不使用维护者电脑路径。对话框、图片展示、文件保存和工具调用采用当前客户端支持的方式。

先检查当前环境是否能读图、访问随包素材、处理图片、保存文件和生成图片。优先使用已有工具或运行环境；没有本地执行能力的聊天客户端不能直接在业主设备安装软件，可提供适配当前设备的安装步骤，或继续处理选型、参考图分析和提示词。无法完成的文件制作明确记录为待完成，不把提示词冒称为成品。

## 依赖按实际任务安装

不在首轮要求安装软件，不把 Python、Node.js 或 Figma 列为所有业主的必备环境。只有选定操作确实需要随包脚本时，才检查脚本导入、运行时版本及依赖是否已可用。

| 实际操作 | 随包脚本所需依赖 |
|---|---|
| 本地拼接原型、处理 PNG、制作图标预览 | Python 3.10+、Pillow |
| 预览脚本需要将 SVG 渲染为 PNG | 随包SVG（含导出的单色游戏矢量）已预渲染在 `assets/svg-cache/`，无需额外安装；只有业主自带的新SVG才需要 resvg-py。缺少时脚本会提示安装命令 |
| 运行 .mjs 请求脚本或 workflow.py 的网关调用 | Node.js 18+；workflow.py 本身还需要 Python 与 Pillow |
| 用助手现成生图工具、读参考图或提取提示词 | 不因这些操作安装上述依赖 |

需要本地执行时，在业主设备检查已有 Python/Node.js 及当前环境内的依赖。缺运行时才按实际操作系统使用可用包管理器或官方安装程序安装，并遵守设备权限；缺库才为任务建立虚拟环境并安装所需库。不要在维护者设备安装后声称已为业主安装，也不要把云端运行环境安装说成业主设备安装。已有适用环境直接复用。

Python 已可用时，以实际任务目录为工作目录建立虚拟环境：

```text
python -m venv .venv
```

Windows 使用 `.venv/Scripts/python.exe`，macOS/Linux 使用 `.venv/bin/python` 运行脚本和 pip。例如，原型拼接只安装 `Pillow`；SVG 转 PNG 需要时再安装 `resvg-py`：

```text
<虚拟环境中的python> -m pip install Pillow
<虚拟环境中的python> -m pip install resvg-py
```

上述尖括号需替换为实际解释器路径。安装后用该解释器验证 `from PIL import Image`，渲染业主自带的SVG时验证 `from resvg_py import svg_to_bytes`；Node.js 需要时验证 `node --version`。随后运行本次操作并核对输出，而不是仅确认软件装好。安装失败时说明实际原因，继续完成不依赖该软件的工作。


维护者新增或修改随包SVG后，运行 `python scripts/build_svg_cache.py` 重建预渲染缓存（需要 resvg-py 或 rsvg-convert）；`test_svg_cache.py` 会检查缓存是否齐全。
