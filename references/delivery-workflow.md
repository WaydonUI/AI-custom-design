# 确认、清单、局部修改与模块交付

本页用于参考图提取后确认、无另一态参考图的续作、图标全清单、确认状态保存、单图修改与最终交付。脚本只处理确定性的本地操作；语义和画风判断仍须查看实际成品。

## 先提示词，再生成引导

交付消息使用[主流程的固定提供格式](../SKILL.md#提示词与模板固定提供格式)：三列「方案｜模板原图｜提示词」，每套两条真实文件链接，表格下紧接带画风参考图链接的加粗9:21生成备注。

表格与生成备注后，还要提供主流程固定文案：网关生图告知所选模板，由AI生成未登录与已登录页面，A/D另生成两态侧边栏；其他平台复制该模板对应提示词，分别生成未登录与已登录页面，选择A/D时也生成对应的未登录与已登录侧边栏。文案只出现在交付消息，不混入生图提示词正文。

默认使用reference-direct。保存designInput原始输入与真实请求，AI补齐项记录decisionSources，不伪造initialSelection、starterSelection或referencePrompt确认。

有H5手机端布局时直接沿用，保存promptVariants.custom；没有H5布局时分别结合A–D四套，保存四个promptVariants文件。每个方案包含完整布局、风格、11角色色与两态分节，几何来自对应原型。提示词保存后，同轮交付对应模板预览、每套独立原图链接和画风参考图，并备注“请使用9:21竖版比例生成，并上传对应模板图和画风参考图”。提示词与模板均展示后才记录promptsPresented=true及templateDelivery对应关系，然后按 [SKILL.md](../SKILL.md#提示词完成后询问生成方式) 强制提问「你希望怎样生成？」并列出三项编号选项，等待本轮真实回复。历史方式、明确生成指令、团队默认和已授权路线都不能跳过此步；独立图标、续作、局部修改及重生成也适用。

每轮新建generationQuestion.id，展示固定问题和三个选项后记录text及presented=true；将本轮真实回复记录到generationMethod.sourceUtterance，并用questionId绑定本轮问题。记录mode、platform及本轮明确范围。助手生成时填写promptVariant与对应原型/提示词；业主平台生成时提供适配操作步骤，等待回传后验收；仅保存时停在待生成。执行入口先检查本轮提问与回答，旧questionId不通过；reference-direct页面另检查完整提示词已准备/展示，不要求分析稿或示例账户提案确认。

业主布局调整直接按其意思改提示词，记录原始要求和版本，网关任务用layoutOverridePrompt标明最新调整优先于初始原型。不重新选A–D或强制更新原型，不自动重发已完成请求。只改受影响方案，其余继续有效。确实确认成品或样张时才用confirm记录实际回复与文件哈希。

无另一态参考图时可用account-default补示例账户，直接写入已登录提示词，标明示例；入口、状态和尺寸仍需核对。侧栏需要时由AI适配，不追加样式选型。

## 页面版本与实际验收

当前layoutSpec驱动提示词与布局要求，旧版及原话留revisions，不反复追加相同或相反约束。第一态通过成图检查后作为另一态的主要画风依据，stateBase绑定图片哈希并列出保持区域。移动素材先检查遮挡，原位置需清理；受遮挡主体不能用邻近像素复制或文字残片伪装恢复。

新直接结合任务pageLayoutReviewRequired为true；pageReviews登记最终图片实测文件，pageLayoutTargets按状态／方案保存对应规格。audit及package核对当前图片哈希、实际尺寸、边界间距、卡片数量及视觉观察；坐标目标自检不能代替成图测量。见[页面布局与验收](page-layout.md)。

## 可选手动选型

仅业主主动要求比较等级或版式时使用workflowMode=manual-selection，选择实际需要的项目；使用固定原型脚本时记录customizationLevel及selection.banner/game/platform，再用task_delivery.py confirm --field initialSelection记录真实选择。起始原型的真实选择另记starterSelection。传统钩子要求这些字段，不能以风格确认代替选择。

```powershell
python <技能目录>/scripts/task_delivery.py confirm job.json --field initialSelection --utterance "业主实际选择回复"
python <技能目录>/scripts/task_delivery.py confirm job.json --field starterSelection --utterance "业主实际原型选择回复"
python <技能目录>/scripts/selection_hook.py job.json --stage page
```

## 完整清单与范围

两态成品与适用侧栏决定入口清单。游戏彩色按本次范围，游戏矢量13类必交；消息四枚独立登记在 message 下。中部与侧栏按实际模块启用，底栏按两态首页的入口并集逐项交付 idle 与 active。[任务单字段与 C 版示例](icon-delivery.md#范围与任务单)说明 visible 默认值、明确要求规范全量时的 spec 路径及排除项。

```powershell
python <技能目录>/scripts/task_delivery.py inventory job.json
python <技能目录>/scripts/workflow.py icons job.json --stage remaining
# 已选网关、已授权制作并核对清单后执行两阶段
python <技能目录>/scripts/workflow.py icons job.json --stage sample --run
python <技能目录>/scripts/workflow.py icons job.json --stage remaining --run
```

`icons.sidebar` 与 `iconStyleReferences.sidebar`、单枚 `homepageIconReferences.sidebar-<id>-default` 配套。没有侧栏入口清单时，不得宣布侧栏图标已完成。

样张确认绑定实际文件内容；单图改动后，其余样张的逐项确认保持有效。默认询问页面有无修改时已说明无修改将继续制作页面配套图标；收到无修改回复后记录iconsBatchAuthorized=true及实际scopeAuthorization，连续两阶段，不伪造样张确认。使用requiredIconKeys记录本次功能及状态，交付审查逐项核对。

## 图标制作与验收

定稿中已有图形优先提取，排除文字、促销标和按钮底板，保留镂空与比例；可复用已经核对的透明PNG。需要新状态时保留轮廓，仅按规则改色。缺少的平面图形借用同语义规范SVG识别功能，再按页面的描边、填充和镂空制作；需要立体画风或用户明确重绘时才生图。

画风参考只提供色彩、材质、线宽和光效。每个游戏类别使用自己的语义参考，不能用捕鱼主体作为其他类别的放大图或已生成范例。不同类别之间不沿用主体提示词；原图局部决定已有形状，规范轮廓补齐缺项。

验收需查看原尺寸和放大预览：搜索为放大镜，投注记录为单据，中部优惠为优惠券，已读信封打开并露出信纸，未读信封闭合。游戏类型按各类别的必需图形核对；其他类别不能混入鲨鱼、鱼尾等捕鱼主体。反白镂空要真正透明，不残留灰底或棋盘格。

`workflow.py` 生成后将项目写入 `deliveryItems`，记录路径、内容哈希、版本、模块、功能、状态、尺寸和提示词路径。外部成品可使用以下入口登记：

```powershell
python <技能目录>/scripts/task_delivery.py register job.json --key "sidebar:tasks:default" --module sidebar --label "任务" --asset "侧边栏/icon_sidebar_tasks.png"
# 查看实际文件并核对后记录，不预先或批量假设通过：
python <技能目录>/scripts/task_delivery.py review job.json --key "sidebar:tasks:default" --note "清单与勾选清楚，透明边缘和原比例已核对"
python <技能目录>/scripts/task_delivery.py confirm job.json --key "sidebar:tasks:default" --utterance "可以"
```

范围由两态入口清单核对，PNG尺寸与透明背景由 audit 检查。实际看图后可在 review 中用 `--aspect semantic`、`--aspect style`、`--aspect geometry` 分别记录功能、画风与主体比例，同一次检查可指定多项。三项已一并查看时可用一条完整说明。记录绑定当前文件指纹，并保存PNG画布和非透明主体边界。

结构检查不能替代语义/视觉检查。外部平台回传图读取文件像素核对实际比例；局部状态修改只替换已授权区域，其他区域和图标、文字比例保持不变。用户确认、实际视觉检查和脚本透明尺寸检查分别记录。每次确认绑定版本，变动后不能沿用旧确认；不相关模块的确认继续有效。用户明确选择保留现稿并跳过某项建议修复时，记录所保留的差异并继续，不反复索取同一修复确认；该回复只跳过明确指向的修复项，不等于确认未选择的侧栏样式或全部后续新设计。

## 单图修改

用户要求“重新生成任务图标”等，按最近讨论的模块定位；同名且上下文不足时只问对应模块。明确后不重生成全套。

```powershell
python <技能目录>/scripts/task_delivery.py redraw job.json --key "sidebar:tasks:default"
# 用已有修复PNG替换时，不调用网关：
python <技能目录>/scripts/task_delivery.py replace job.json --key "sidebar:tasks:default" --asset "修改稿/任务.png"
```

只有用户实际授权重绘且已确认网关路线时执行 `redraw`。每次新请求使用新的 `revisions/` 目录，保存旧图、旧记录、实际提示词、原图和回执。结果不明或去背失败时保留记录，不自动重发。局部修改只重置该图标的版本、确认与验收状态。

展示新版并核对后，运行 `package` 更新成品、模块汇总提示词、预览和最终清单。旧稿保留在工作记录中，不混入交付。

## 缓存

`source.json` v2 将固定设计来源、按组参考和单图来源分开。进入全量阶段可增加消息等新分组和新项目，已有项目继续复用；已有来源改变时停止复用，提示新目录或单图修改。已有回执与原图可继续本地去背，不重复计费。

旧版纯哈希缓存没有足够的来源信息，保留原目录，将已确认PNG作为 `asset` 复用到新目录；不要删除提交标记后盲目重发。

## 最终交付

第三方图片生成平台只生成PNG。可复制的图标生图提示词不写SVG、可编辑路径、viewBox或矢量文件导出要求；参考素材中的SVG先渲染成PNG再上传。13类游戏SVG仍由AI或技术人员使用本地矢量工具制作，说明独立保存到 制作说明/游戏类型SVG制作说明.md，不放入AI生图提示词、不追加到任何生图批次正文。

网关生成、业主平台生成及原图提取均交付PNG生图提示词；本地纯矢量制作交付独立SVG制作说明，不混入图片平台提示词。交付的是[可独立复制的分批重生成提示词](icon-prompt-delivery.md)，批数随当前模块、功能和状态计算；实际内部调用文字留在工作目录。没有promptFile的图标也不能只写制作方式后省略提示词。

交付根目录默认 `AI定制生成-交付包`。图标模块按需使用同级目录：`消息图标`、`中部导航`、`底部导航`、`游戏类型`、`侧边栏`，侧栏不能嵌在中部导航。未制作的模块不建空目录。

提示词按实际模块分别汇总，最多为：首页、侧边栏、消息图标、中部导航图标、底部导航图标、游戏类型图标、侧边栏图标。一个模块一个Markdown，同一模块的登录状态、选中状态、分批生成在文件内分节。图标每批写准确数量、比例、布局、风格、逐枚功能/状态/尺寸/文件名和可独立复制的重生成提示词，附本批参考图；提取/矢量项另外注明实际制作方式，不冒称生图。

原始单次提示词、原图、回执、费用和旧版留在任务工作目录；交付不放逐枚提示词文件，不把后台参数或费用混入可复制文本。必要矢量源和制作记录放参考资料目录。

```powershell
python <技能目录>/scripts/task_delivery.py audit job.json --structural-only
# 完成逐项实际语义/视觉检查后：
python <技能目录>/scripts/task_delivery.py audit job.json
python <技能目录>/scripts/task_delivery.py package job.json
```

`package` 核对登记项目与可见入口、哈希版本、图标尺寸、透明背景、13类纯矢量、11色和检查状态；通过后写模块提示词、唯一`图标总览.png`、`切图命名对照.json`和列明11角色色值的`交付说明.md`；分模块检查图留在工作目录，不随包交付。不要在交付完成后再索取相同确认。进度按阶段沟通，避免持续播报每几枚图标的数量；实际完整交付后提醒发送TG群。
