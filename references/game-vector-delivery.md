# 游戏类型矢量设计与交付

第三方图片生成平台只生成PNG。可复制的图标生图提示词不写SVG、可编辑路径、viewBox或矢量文件导出要求；参考素材中的SVG先渲染成PNG再上传。13类游戏SVG仍由AI或技术人员使用本地矢量工具制作，说明独立保存到 制作说明/游戏类型SVG制作说明.md，不放入AI生图提示词、不追加到任何生图批次正文。

只要本次制作包含游戏类型图标，13类矢量图标必须设计并交付，不因首页使用彩色图标而省略。只在成稿中有独立的彩色游戏图标设计，或业主明确要求制作该版本时，记录 `gameIconStyle: "color"`。单色或仅底板带色时填 `monochrome`；尚未确认彩色设计时也按单色交付。单色方案只交付13类SVG和矢量制作说明，游戏类型的PNG切图、位图生成批次及模板、总览彩色组一并省略。

13类为：热门、棋牌、捕鱼、真人、电子、体育、电竞、斗鸡、彩票、试玩、区块链、最近、收藏。矢量图与彩色图按同一类别和文件主名对应，分别使用SVG和PNG后缀。

## 原生矢量与配色

以 `assets/game-icon-spec/vectors/` 的13枚原生SVG为形状依据，保留路径、内部负形、fill-rule、clip-rule、蒙版和比例。按已确认首页的分类图标色设计；深色版式没有矢量颜色参考时，提供白色面性方案。不要用嵌入PNG的SVG代替矢量，也不要把彩色3D插画机械描摹成碎片路径。

原规范画布为101×76。导出使用统一等比变换居中装入100×76，不横向压缩，不重新解释777、VS、扑克牌花色、彩票球数字或时钟指针。蒙版中的白色和黑色用于裁切，不能跟着主题色改色。

彩票源SVG含一块全不透明白色矩形几何蒙版；部分Windows缩略图渲染器会把它显示成白色底板。导出时将这一已识别的蒙版转为等价的 `defs/clipPath`，保留原矩形路径、坐标和外层等比变换，并用 `clip-path` 引用。转换只作用于该全不透明几何蒙版，半透明、渐变、黑白复合或复杂亮度蒙版仍保留原结构。验收不只看resvg预览：出现缩略图问题时，还要用实际Windows缩略图或Edge检查兼容稿，并记录缓存刷新限制。

## 本地脚本

执行不调用生图网关。默认白色，可按已确认六位HEX改色：

```powershell
python <技能目录>/scripts/game_type_vectors.py <任务目录>/AI定制生成-交付包/游戏类型 --color '#FFFFFF' --preview <任务工作目录>/游戏类型检查.png --report <任务工作目录>/vectors-result.json
```

脚本导出并验证13枚透明SVG。预览上行为必需的矢量，下行为本次实际交付的彩色PNG；以类别ID和文件主名匹配，不复用旧色彩图中的错位展示位置。没有彩色PNG时不展示彩色行；`--no-color` 可明确只显示矢量。

可导入接口：

```python
from game_type_vectors import export_game_vectors, build_game_preview, validate_game_vectors
game_type_vectors = export_game_vectors(game_dir, color="#FFFFFF")
build_game_preview(game_dir, preview_path, include_color=True)
checks = validate_game_vectors(game_dir)
```

旧版或外部矢量可用 `normalize_svg_compatibility(source_path, output_path)` 复制到任务目录并修复已知彩票蒙版兼容问题；没有已知蒙版的文件按原字节复制，不改色、不缩放，也不转换复杂半透明蒙版。`workflow.py` 在已有 `gameTypeVectors` 路径时同样执行该检查，避免旧mask重新进入交付。

`export_game_vectors` 返回类型ID到绝对SVG路径的映射，可写入任务单 `gameTypeVectors`。

## 交付验收

- SVG清单完整覆盖13类，画布为100×76，`viewBox="0 0 100 76"`。
- SVG不包含 `image` 或 `foreignObject`，各图保留规范路径和填充规则。
- 原有复杂蒙版结构不变；已识别的全不透明矩形蒙版可转换为等价clipPath，路径和裁切范围一致。渲染有有效图形、透明背景和透明角点。
- 逐枚观察777、VS、花色、彩票球数字、时钟指针以及图形负形，保证小尺寸可辨认。
- 总清单、JSON命名表、游戏类型模块提示词和工作目录检查图/交付总览同时记录矢量版本；PNG和SVG分别统计。

原图、验证报告和过程数据保留在任务工作目录；本模块提示词或矢量制作说明汇总在一个文件内。
