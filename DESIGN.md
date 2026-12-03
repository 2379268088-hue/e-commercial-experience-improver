# Design System: E-commercial experience improver (JD Red-White Edition)

## 1. Visual Theme & Atmosphere
高密度、强秩序感的电商商家诊断工作台，融合京东主站红白高辨识度检索条与京麦商家后台的高效数据排布。整体氛围干净、果断、零废话，如同大促作战室里的商品质检仪表台：浅瓷灰底板（`#F5F6F8`）托起纯白结构化面片（`#FFFFFF`），1px 精密结构分割线替代浮夸投影，唯一的视觉重心落在克制校色后的京东深绯红（`#C82219`）上，用来驱动体检主入口、致命拦截警示与底部确定性审批动作。
- **Density:** 7 / 10 (Daily App Balanced to Cockpit Dense，高信息密度且留有清晰分组呼吸感，全部指标采用等宽数字)
- **Variance:** 6 / 10 (Offset Asymmetric，打破三等分均质卡片，采用左重右轻评分概览与双栏真实视角对照)
- **Motion:** 4 / 10 (Fluid CSS Operate Mode，160ms-220ms 状态反馈过渡、骨架流光加载与巡检呼吸脉冲，不拖慢运营操作节奏)

## 2. Color Palette & Roles
单一主强调色严格控制在饱和度 80% 以内，兼顾京东红白品牌识别与 WCAG AA 4.5:1 以上文本对比度：
- **Porcelain Canvas** (`#F5F6F8`) : 工作台底层画布背景，衬托纯白数据容器并降低长时间审阅的眩光感
- **Pure Surface** (`#FFFFFF`) : 主业务容器、左右视角对照窗与结构化修复卡片底色
- **Subtle Slate Panel** (`#FAFAFB`) : 代码编辑器底栏、表头、抽屉次级分组与只读日志背景
- **Charcoal Ink** (`#18191C`) : 一级标题、核心得分与主商品名称（禁用纯黑 `#000000`）
- **Graphite Body** (`#4E535E`) : 正文说明、问题诊断文案与表单标签（白底对比度 > 7.5:1）
- **Steel Metadata** (`#636873`) : 时间戳、哈希摘要、辅助提示文本（白底与灰底对比度均 ≥ 5.0:1）
- **Structural Hairline** (`#E3E6EB`) : 面板外框与表格行分割线，单次声明层级（不叠加宽模糊阴影）
- **JD Calibrated Crimson** (`#C82219`, HSL `3°, 78%, 44%`) : 唯一主强调色，用于京东式 2px 红框体检输入栏、主按钮填充、激活态标签指示条、键盘 `:focus-visible` 焦点环与确定性审批主按钮（配纯白文字 `#FFFFFF` 对比度达 5.55:1）
- **Crimson Tint Surface** (`#FDF2F1` 配 `#F5CFCB` 边框与 `#A31912` 文本) : 高危反爬拦截标签、已勾选待审批高亮底色
- **Semantic Verification States** (仅用于检测结果状态徽章，不作装饰色) :
  - **Verified Forest** (`#146C43` 文本 / `#ECF7F1` 底色) : 协议就绪、Agent 成功召回、IPI 护栏通过
  - **Caution Ochre** (`#945600` 文本 / `#FEF6E6` 底色) : 字段部分缺失、降级回退提示

## 3. Typography Rules
- **Sans UI & CJK Stack:** `'Rubik', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', system-ui, sans-serif` : 标题紧字距（`-0.02em`），依靠字重（600/700）与颜色层次建立秩序，不使用流体 `clamp()` 放大后台标题
- **Monospace Data & Patch Stack:** `'JetBrains Mono', 'SFMono-Regular', Menlo, Consolas, monospace` : 强制开启 `font-variant-numeric: tabular-nums`，用于所有评分、客单价、HTTP 状态码、延迟毫秒数、`prompt_hash` 与 `JSON-LD` / WAF 规则编辑器
- **Role Scale (Fixed Operate Ramp):**
  - 页面主标题 `h1`: `1.25rem` (`20px`), `font-weight: 700`, `line-height: 1.35`
  - 模块标题 `h2`: `1.0625rem` (`17px`), `font-weight: 700`, `line-height: 1.4`
  - 卡片标题 `h3`: `0.9375rem` (`15px`), `font-weight: 600`, `line-height: 1.45`
  - 正文与代码项: `0.875rem` (`14px`) 至 `1rem` (`16px`), 正文行宽控制在 `65ch` 以内，`line-height: 1.6`
  - 状态徽章与表头: `0.75rem` (`12px`), `font-weight: 600`
- **Banned:** 禁用 `Inter`，禁用任何衬线体（`Times New Roman`、`Georgia` 等），禁用标题上方装饰性眉标（Eyebrow/Kicker）与 `SYSTEM // 2026` 斜杠标签。

## 4. Component Stylings
- **JD Command Scan Bar (京东式红框体检栏):** 顶部核心操作区采用标志性 `2px solid #C82219` 一体化检索框，左侧内置站点平台徽章与显式关联 `<label>`，右侧无缝衔接 `#C82219` 实心主操作按钮（`min-height: 44px`），点击产生 `translateY(1px)` 扎实按压反馈，无外发光阴影。
- ** Panels & Patch Cards:** 统一采用 `10px` 利落圆角与 `1px solid #E3E6EB` 实线边框，不使用圆润气泡大圆角，也不混用宽阴影与细边框。高密度列表内部使用 `border-top: 1px solid #ECEEF2` 分割。
- **Side-by-Side Viewport Inspector (双栏真实视角对照窗):** 左栏还原「人类买家看到的商品详情页」并标出图片锁死参数与弹窗阻断点；右栏展示「购物 Agent 实际解析到的 HTTP / JSON-LD 结构树」及置信度诊断，支持一键切换「应用补丁前 / 应用补丁后」实时对比。
- **Editable Patch Cards (可编辑可回退补丁卡):** 每张卡片包含严重度徽章、影响面说明、可编辑等宽代码/字段文本框、修改态提示、`回退默认补丁` 按钮与 `纳入导出审批` 复选按钮（触控热区 ≥ `44px × 44px`）。
- **Sticky Deterministic Approval Bar (底部确定性审批条):** 固定于视口底部，白底配顶部 `2px solid #C82219` 警示线与柔和向上的分层阴影（`0 -6px 20px rgba(24, 25, 28, 0.06)`），实时汇总已勾选补丁数、只读安全承诺与一键导出动作。
- **Loading & Empty States:** 扫描过程采用与布局等高的横向流光骨架屏（Skeletal Shimmer）与四阶段进度条，禁用旋转菊花圈；筛选结果为空时展示结构化引导状态并提供一键重置筛选按钮。

## 5. Layout Principles
- **Grid-First Asymmetric Workbench:** 最大内容容器宽度 `1360px` 居中，左右留白严格对称（桌面端 `24px`，移动端 `16px`）。
- **Zero 3-Column Equal Cards:** 评分总览区采用 `5fr 7fr` 不对称双栏（左侧综合就绪度与 4 维度进度条，右侧 4 大购物 Agent 实时逛店矩阵）；视角对照区采用 `1fr 1fr` 等高双窗对照；补丁区采用左筛选导航 + 右侧纵向补丁流。
- **Focus Not Obscured:** 全局设置 `scroll-padding-top: 88px` 与 `scroll-padding-bottom: 108px`，主内容底部预留充足安全内边距，确保键盘 `Tab` 聚焦任意控件时绝不被顶栏或底部确定性审批条遮挡。
- **Responsive Collapse (< 768px):** 所有双栏网格在 `768px` 以下严格折叠为单列纵向流，消除任何横向溢出滚动条（`overflow-x: clip`），底部审批条自适应折行并保持按钮全宽可触达。

## 6. Motion & Interaction
- **Operate-Speed Transitions:** 交互控件颜色、边框与位移过渡控制在 `160ms cubic-bezier(0.22, 1, 0.36, 1)`，干脆利落。
- **Authoring & Micro-Loops:** 后台静默巡检开启时保留轻量级綠色就绪呼吸点（`opacity` 与 `transform: scale()` 硬件加速驱动，周期 `2.8s`，并提供暂停或关闭巡检开关）；切换店铺或运行体检时补丁卡片按 `40ms` 阶梯轻盈显现。
- **Reduced Motion:** 严格监听 `@media (prefers-reduced-motion: reduce)`，开启系统减弱动态效果时关闭所有位移动画、流光与脉冲循环。

## 7. Anti-Patterns (Banned)
- 严禁出现任何 Emoji 字符（全部图标使用统一 `1.75px` 描边的内联 SVG，装饰性图标加 `aria-hidden="true"`）
- 严禁使用紫色/蓝紫霓虹渐变、发光按钮阴影、毛玻璃乱用或渐变艺术字
- 严禁使用纯黑 `#000000` 与低于 `4.5:1` 对比度的浅灰正文
- 严禁使用三列等宽图标功能卡模板或居中巨字营销首屏（打开页面首屏即进入可操作的商家体检工作台）
- 严禁编造虚假的平台 SLA 数字（如 `99.99% UPTIME`），引用的行业基准数据严格注明 `Shopify BFCM 2026` 与 `Forter` 情报来源，模拟店铺样本明确标注为演示沙箱样本
- 严禁在未经过底部确定性审批条确认前自动触发补丁下载或写操作
