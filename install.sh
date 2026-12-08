#!/usr/bin/env bash
# Install ai-custom-design once and make it visible to every agent on this Mac/Linux machine.
#
#   bash install.sh          # link into agents that are installed (their config folder exists)
#   bash install.sh --all    # link into every known agent location, installed or not
#
# One real copy lives in ~/.agents/skills/ai-custom-design (the shared Agent Skills location,
# read by Codex and others). Other agents get a symbolic link to it, so updating that
# one copy updates every agent. Claude in the claude.ai / desktop app cannot read local
# folders: upload ai-custom-design.skill there (see README).
set -euo pipefail
NAME=ai-custom-design
SOURCE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CANONICAL="$HOME/.agents/skills/$NAME"
ALL=0; [[ "${1:-}" == "--all" ]] && ALL=1

# agent config folder : its personal skills folder
TARGETS=(
  "$HOME/.claude:$HOME/.claude/skills"          # Claude Code
  "$HOME/.codex:$HOME/.codex/skills"            # older Codex versions
  "$HOME/.copilot:$HOME/.copilot/skills"        # GitHub Copilot / VS Code
  "$HOME/.gemini:$HOME/.gemini/skills"          # Gemini CLI
  "$HOME/.cursor:$HOME/.cursor/skills"          # Cursor
)

[[ -f "$SOURCE/SKILL.md" ]] || { echo "找不到 $SOURCE/SKILL.md，请在技能文件夹内运行"; exit 1; }
stamp=$(date +%Y%m%d%H%M%S)

mkdir -p "$(dirname "$CANONICAL")"
if [[ "$(cd "$SOURCE" && pwd -P)" != "$( [[ -d "$CANONICAL" ]] && cd "$CANONICAL" && pwd -P )" ]]; then
  if [[ -e "$CANONICAL" || -L "$CANONICAL" ]]; then
    mv "$CANONICAL" "$CANONICAL.bak-$stamp"
    echo "旧版本已备份：$CANONICAL.bak-$stamp"
  fi
  mkdir -p "$CANONICAL"
  (cd "$SOURCE" && tar --exclude=.git -cf - .) | (cd "$CANONICAL" && tar -xf -)
fi
echo "✓ 主安装位置：$CANONICAL"

for pair in "${TARGETS[@]}"; do
  home="${pair%%:*}"; dir="${pair#*:}"; link="$dir/$NAME"
  if [[ $ALL -eq 0 && ! -d "$home" ]]; then continue; fi
  mkdir -p "$dir"
  if [[ -L "$link" ]]; then
    rm "$link"
  elif [[ -e "$link" ]]; then
    mv "$link" "$link.bak-$stamp"
    echo "旧版本已备份：$link.bak-$stamp"
  fi
  ln -s "$CANONICAL" "$link"
  echo "✓ 已链接：$link"
done
echo "完成。重新打开各个 AI 工具即可看到 $NAME。Claude 网页/桌面应用请另外上传 $NAME.skill。"
