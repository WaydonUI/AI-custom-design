# 图标交付质量门槛

彩色图标必须来自真实图片生成引擎。模型可以编写提示词、生成灰色规范语义模板、分切实际生图原图、去背和等比缩放；不得用SVG渐变、Canvas、Pillow、程序绘图或拼贴徽章替代彩色成品。既有AI页面里的彩色图标可等比提取，但仍需原图和引擎来源证明。

## 用户网关检查

任何生成入口都先检查本轮强制提问和真实回答：generationQuestion须有新的id、固定问题text和实际presented=true，generationMethod.questionId须匹配且有提问后的真实sourceUtterance。团队默认、历史方式、已有工具授权或--run不能代替本轮回答。未回答时保留准备材料并等待，不提交生图。新增范围、单图重绘及重生成建立新的问题记录。

选择网关路线后默认立即执行 `node <技能目录>/scripts/bridge.mjs gateway-status`，通过用户设备上的配置查询其账户模型列表。地址与凭证成对读取：完整的COMPANY_AI环境变量、完整的ANTHROPIC环境变量、用户.claude/settings.json中的完整配置、旧shared-gateway.json地址与shared-gateway.key的成对兼容配置。不能把某处的地址与另一处的凭证混用；旧key单独存在时不猜测网关地址。

`companyImage`在每个真实生图请求之前查询当前用户网关的/model/info；不支持该接口时才查询/v1/models。所选模型必须在账户可用图片模型中。查询失败或没有可用引擎时不会提交图片请求，不自动重试已提交请求，也不本地绘制代替。页面或图标纯提示词流程不因此变成收费请求。

完整游戏类型任务在无引擎时自动提供“图标待生成”文件夹：完整四段提示词、4×4灰色语义模板、已有画风参考、生成状态和第三方平台使用说明。状态为awaiting-owner-generation，不能写彩色成品已完成。用户回传第三方生图后再核对来源、分切和验收。

## 提示词与来源校验

第三方图片生成平台只生成PNG。可复制的图标生图提示词不写SVG、可编辑路径、viewBox或矢量文件导出要求；参考素材中的SVG先渲染成PNG再上传。13类游戏SVG仍由AI或技术人员使用本地矢量工具制作，说明独立保存到 制作说明/游戏类型SVG制作说明.md，不放入AI生图提示词、不追加到任何生图批次正文。

运行 `python <技能目录>/scripts/prompt_guard.py <提示词文件或交付目录>`。每批生图提示词及独立本地矢量说明四段齐全且有正文，标题顺序正确；整合版重复内嵌负面块或复制独立负面全文时校验失败；生图正文包含SVG或可编辑路径要求时校验失败；本地文件链接存在，批次数量、位置与文件名一致。检查明确的777、VS与全禁数字/字母冲突；可复制正文包含内部字段、回执、像素检查或验收误差时不通过。切图命名在批次清单校验，提示词只核对功能、位置、状态及尺寸，不要求重复文件名。校验器不能替代实际看图判断画风。

`task_delivery.py package`生成提示词后执行校验，写提示词校验.json，失败不会标记finalDelivery完成。报告记录提示词与引用文件的SHA256；修改后重新读取实际文件校验。

彩色成品登记generationEvidence。网关路线记录route=gateway、receipt、source及sourceFingerprint，回执中的imageSha256必须绑定原图，modelCheck必须来自user-gateway。第三方平台回传使用route=owner-platform，并记录实际平台、原图、指纹及用户真实来源说明，不伪造API回执。本地绘制或无来源的彩色图不能通过audit/package。除彩色游戏组外，其他明确的彩色模块写入colorIconModules。

## Codex自动检查

运行 `python <技能目录>/scripts/install_codex_hooks.py` 安装用户级hooks.json，保留已有Hook。首次使用按Codex提示审阅并信任脚本，安装器不代替用户写信任哈希。其他客户端按其生命周期事件接入同一校验器。

- UserPromptSubmit：建立本回合开始时间和检查状态。
- PostToolUse：跟踪本回合更新的实际图标提示词及彩色游戏PNG，及时反馈问题。
- Stop：检查本次交付链接和已记录输出，读取实际文件；不合规时返回decision=block，让模型修正。

Hook不扫描所有历史任务，不因只读取旧提示词而拦截，也不把本技能文档当成交付提示词。连续三次失败后要求明确报告“交付校验未通过”，不能宣称成品完成。Stop检查是交付防漏措施；部分客户端工具路径可能不触发Hook，正式package入口仍执行同一门槛。Hook配置支持范围以[Codex官方说明](https://developers.openai.com/codex/hooks)为准。
