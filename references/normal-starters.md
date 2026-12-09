# 四套默认原型与H5参考布局

默认先生成提示词，再询问生成方式。没有H5手机端布局时分别结合A–D四套，不先让业主选版；有H5布局时直接使用该布局，跳过四套。画风、配色来自业主素材，布局和几何来自对应原型。

## 最新默认模板缓存

优先使用assets/default-starters/index.json及A–D的PNG/JSON，来自本次更新后的四个Figma原型，宽750px且高度不超过1750px。A/B热门推荐保留当前方形图标，底部平台使用T1（67906:20685）；C第一行竖卡、第二第三行T5方形平台（67906:20853）；D沿用原稿。四套均有置顶按钮。具体卡面、模块间距和坐标从对应JSON读取，不混用旧模块拼接的尺寸。此缓存是灰色布局模板，不包含某个业主的画风或配色。

当前默认Banner提示词规格：A/D为750×340px，B/C为710×210px。缓存图仅提供初始布局，Banner输出尺寸以该规则或业主最新指定值为准，不自动修改缓存或源稿。

A模板顶部栏的币种菜单固定右对齐，距右侧20px；菜单按钮和Logo保留左侧。750×90px顶栏中，币种菜单位于x=580、y=23，尺寸150×44px，图形和比例保持原样。A.png已等尺寸迁移原币种菜单，A.json的layoutOverrides记录业主要求和来源；该记录不代表重新编辑过Figma源稿。写A首页提示词时明确左侧菜单＋Logo、右侧币种菜单，不再将币种紧邻Logo排列。

A–D四套已登录底部导航提示词统一为：首页、优惠、存款、提现、我的，顺序固定；模块正文与登录状态说明保持一致。该要求覆盖缓存图的旧底部入口，未登录入口沿用原有要求，缓存PNG/JSON与Figma不自动修改。

## 四套默认原型

| 选择 | 页面结构 |
|---|---|
| [A](https://www.figma.com/design/rXSM0ZWfi1HNssfYeEaeE4/?node-id=65827-133784) | 顶栏、Banner、公告、账户栏、大页签、游戏和平台分区、插画彩金池、凸起底栏 |
| [B](https://www.figma.com/design/rXSM0ZWfi1HNssfYeEaeE4/?node-id=65827-134194) | 顶栏、Banner、推广横幅、横条彩金池、公告、分类入口、游戏和平台分区、凸起底栏 |
| [C](https://www.figma.com/design/rXSM0ZWfi1HNssfYeEaeE4/?node-id=65827-134442) | 居中 Logo、Banner、公告、搜索、胶囊页签、横滑竖版游戏、两个方形平台分区、APP 下载、平铺底栏 |
| [D](https://www.figma.com/design/rXSM0ZWfi1HNssfYeEaeE4/?node-id=65827-134742) | 图标组顶栏、Banner、公告、账户栏、94 px 分类栏与 596 px 游戏及平台区、平铺底栏 |

使用默认缓存直接结合画风生成提示词；仅业主明确要求重新拼接模块时，AI按参考图或配色匹配Banner、游戏与平台模块编号，写selection.banner/game/platform，保留各默认原型的模块顺序与结构。未指定模块无需询问；记录ai-adapted，不伪造initialSelection或starterSelection。使用reference-direct模式执行：

```powershell
# 无selection.starter时先输出A–D全高布局及几何：
python -X utf8 scripts/compose_starters.py --job 任务单.json
# 分别准备各套两态原型，不需要业主先选定；这些重新拼接结果须另行检查并调整到9:21以内，不能替代已更新的默认缓存：
python -X utf8 scripts/compose_starters.py --job 任务单.json --starter A
python -X utf8 scripts/compose_starters.py --job 任务单.json --starter B
python -X utf8 scripts/compose_starters.py --job 任务单.json --starter C
python -X utf8 scripts/compose_starters.py --job 任务单.json --starter D
```

四套提示词分别使用对应PNG/JSON中的实际模块与卡面几何。C的横滑区保留横滑结构，D的94px分类栏与596px内容区保留其实际卡片排版，不能把A的几何复制到B/C/D。侧栏如有需要由AI匹配S1–S4并在任务单记录，先生成两态展开原型及提示词，不等待侧栏选型。

输出提示词/A-首页.md、B-首页.md、C-首页.md、D-首页.md，每个文件含完整未登录与已登录分节及所用原型/参考素材路径。展示四套差异和可复制文本后，再询问生成方式。不会在这一阶段自动生图，也不先筛掉三套。

## 业主提供H5手机端布局

确认参考内容可辨识竖向H5客户端模块顺序、主要内容区、卡片构图；仅竖长或带手机外框不足以判断。记录referenceLayout=h5，直接沿用业主布局，selection.starter可记custom。画风图可以与布局图分别提供。

无需等级、Banner、卡片或原型选择。按参考布局准备750px宽原型及实际几何，游戏卡与平台卡按[本类素材规范](card-geometry.md#业主布局的卡面尺寸匹配)自动匹配；参考卡有截断时先按[截断卡片规则](card-geometry.md#截断卡片处理)自行判断完整卡形，不使用残片比例，分别写入两态提示词，分别记录公告容器／可见行数、外置名称上间距／行高／下间距和模块边界。生成画布与内容交付高度分开，详见[页面布局与验收](page-layout.md)。整理材质、字体、图标方向与11色，输出提示词/自定义-首页.md，包含两态分节与适用侧栏提示词。截图取色标为估算，另一态用示例账户，不伪造个人数据。

常规模块可按customLayout.order拼接；超出模块能力的布局另行绘制原型，不修改内部Figma原组件。仅分析截图时不编造几何，先完成原型量测。准备并展示提示词后询问生成方式，再引导业主生成。

## 按需调整

业主提出布局意见时直接修改对应提示词，不重新选模板或强制重做原型。只改指定方案，未涉及方案继续有效；要求四套都改时分别改A–D提示词。最新业主要求优先于初始原型，调整参数标为设计目标，与源图实测几何分开。展示更新提示词后继续当前生成引导。仅业主另行要求更新原型时才同步PNG/JSON。业主主动要求传统选型时可用manual-selection及原确认钩子，不加回默认入口。
