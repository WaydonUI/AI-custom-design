# 固定模块导出与快速拼接

默认按[主流程](../SKILL.md)：有H5手机端布局直接生成自定义提示词，无H5布局分别结合A–D四套默认原型生成四套提示词；展示后询问生成方式，再引导生图。业主布局意见直接改提示词，不重新选型或强制更新原型。下文选型/逐轮确认仅供主动要求的manual-selection模式；素材规格和拼接方法可直接使用。

普通定制首轮走[四款起始原型或自定义布局](normal-starters.md)，由 `compose_starters.py` 输出候选及选定版式的完整两态。下列 `compose_template.py` 命令用于独立模块缓存及旧版单模板任务单。

业主已确定：模块固定，先导出，选中后直接拼接。模板确认默认不逐模块调用Figma、不重新画卡片、不生图。

`assets/template-modules/index.json`登记独立PNG、源节点和实际尺寸。游戏分区直接复用Figma页`65826:371840`的`WF/游戏分区`（section `65826:452498`）既有模块。平台分区使用同页新建的`WF/平台分区`，按T1–T6分别缓存，来源另见`platform-source.json`。卡片选型编号与分区布局编号分别记录。

Demo的`prototype/js/customtpl.js`中`realPage()`按布局配置过滤隐藏块、按顺序加入固定模块，顶部和底部单独放置；`ct-modules.js`的`CT_MODS.mod()`读取预制模块。选中只是切换编号与排列，不在每次选择时重新创建组件。

技能使用相同原则：读本地索引 → 读取所选模块PNG → 累加实际高度与20px间距 → 拼接750px宽完整模板 → 同步geometry。模块保持原尺寸；导出全高，底栏只出现一次。游戏菜单G4的横向组合须保持左分类与右游戏区关系，不将它当成上下模块。

```powershell
python -X utf8 <技能目录>/scripts/compose_template.py --job <任务单.json>
```

任务单`selection`记录banner、game、platform，以及已沿用的topbar、midnav、gameMenu、gameZone、bottomnav。`game`和`platform`是卡片样式；`gameZone`是已存在游戏分区的源节点，不用卡片编号覆盖布局字段。新任务未确定其他布局时以明确标记为建议的现成组合供确认，已有任务沿用当前组合。

补充事项选择搜索栏时，将 `search` 加入 `additionalModules`。使用 `selection.search` 记录 S1 全宽输入框或 S2 全宽输入框（右侧放大镜），沿用默认样式时使用 S1。业主调整搜索栏时展示[搜索栏选项](../assets/core-layouts/native/search-options.png)。

「热门推荐」标题使用游戏类型组的热门火焰（517:15093），「游戏平台」使用电子／777（517:15100）。两个标题图标直接放在页面底色上。游戏名称相对卡面水平居中，图文横卡的说明与按钮在文字列内居中，单列横幅的文案沿横幅中轴排列。平台名称所在内容行与底部分割线间距 20px，分割线后按页面模块间距拼接。T1、T4 顶部侧栏按钮两态均使用左对齐的三条横线，每条宽 40px、高 6px，线间净距 8px。

C6 单列横幅按平台 T2 左图卡的 520∶203 等比缩放。勾选置顶按钮时将 `back-to-top` 加入 `additionalModules`，`selection.backToTopStyle`记录`round`或`horizontal`，未指定款式时先用圆形预览。按钮悬浮在两态首页右下方，距右边和底部导航各20px。原型使用Figma选型板`65827:16805`（600×172），其中[圆形款](../assets/core-layouts/native/65827-16801.png)为`65827:16801`（92×92，上箭头与短横线，无“置顶”文字），[欧美横排款](../assets/core-layouts/native/67961-125283.png)为`67961:125283`（115×56，左侧火箭，右侧18px「顶部」）。[两款对照图](../assets/core-layouts/native/back-to-top-options.png)供选择，不把整张选型板嵌入首页。选中按钮默认仅随页面显示，不自动导出切图；明确要求时用`backToTopExport=true`与`backToTopFile`，图案等比置入100×100透明画布并归入独立`置顶按钮/`。G3 上排五类和下排三类均取自游戏类型规范组 517:15091。使用本文件的 WF/游戏类型图标组件集（67946:119412），将完整 100×76 画框等比缩放至约 65.79×50px，在图槽内双向居中，保留矢量周围原始留白。50px 指画框高度。

平台T1–T6使用`platform-T1`至`platform-T6`原生模块；两态共享同一公共平台分区。710 px 平台模块展示一排，T1/T4/T5 各四张，T2/T3 各一张，T6 并排两张。T6 保持 495∶246 的比例，名称居中，分割线与卡片行间隔 20px。游戏区从 `game-style-source.json` 读取所选灰阶原型。

| 游戏样式 | 默认每排 | 可选原型 |
|---|---|---|
| G1 欧美版 | 3 张 | 3 张小卡 |
| G2 经典版 | 4 张 | 3 张 |
| G3 竖版 | 4 张 | 3 张 |
| G4 方版 | 4 张 | 3 张 |
| G5 圆版 | 4 张 | 3 张 |
| G6 横版 | 3 张 | 2 张 |

指定每排张数时设置 `selection.gameCols`。欧美两款均为三列。小号卡面按 160∶213 等比铺满 710 px 或 596 px 内容区，每排卡间距 20 px。选择小卡时将 `selection.gameZone` 设为 `67954:20467`。已指定的独立 `gameZone` 优先。欧美版文字在卡内，竖版文字在卡底。可查看[默认游戏卡片原型](../assets/game-style-prototypes.png)和[经典三列原型](../assets/template-modules/67952-20473.png)。素材尺寸保留在选型任务单，用于后续正式卡面生产，不把灰阶图片区当作后台上传素材尺寸。首页提示词从实测卡面获取宽高与比例、位置、横纵间距、列行数和标题结构，不以整列宽度代替卡面宽度。无法量测时先补测，见[卡片几何](card-geometry.md)。

导出缓存由内部维护者在新增模块或源稿更新时刷新。业主使用时不要求 Figma 连接；业主改布局或缓存无法表达所需布局时，使用参考图设计并直接提取生成提示词，见[自定义布局](normal-starters.md#自定义布局)。内部维护时固定模块缺失可补导出；本地拼接PNG用于模板确认，不冒称可编辑Figma整页。

`compose_template.py --cache-board <原生模块导出板.png> --manifest <导出坐标.json>`用于首次缓存；`--platform-sheet <平台section导出.png> --platform-manifest <平台坐标.json>`补平台缓存。原始导出和源节点元数据保留，模板确认日常执行只用`--job`。

596px 侧栏内容区使用独立的[游戏分区组件集](https://www.figma.com/design/rXSM0ZWfi1HNssfYeEaeE4/?node-id=67966-21725)和[平台分区组件集](https://www.figma.com/design/rXSM0ZWfi1HNssfYeEaeE4/?node-id=67966-22075)。按[窄版模块索引](../assets/template-modules/card-layouts-596.json)中的 wideSourceId 匹配宽版布局，读取对应的原生 596px PNG。窄版平台 T1/T4/T5 每排三张，两处间距各 20 px，三张卡等分余下的 556 px，每张约 185.33 px，首尾贴齐内容区。T6 每排两张，卡宽 288 px。这四款卡间距均为 20 px。
