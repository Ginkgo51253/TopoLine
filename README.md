# 拓扑工具 · TopoLine v1.3.1

在单个静态多边形表面画引导线，闭合后预览四边面，最后把可见区域生成一个独立模型。原模型的顶点、变换和修改器保持不变。

## 开始使用

解压 `TopoLine_v1.3.1.zip` 后，按下表选择一个脚本。两端的窗口标题都显示版本号。草图格式仍为版本 1。

| 宿主 | 将离线包里的文件拖入建模视口 | 另一种打开方式 |
| --- | --- | --- |
| 3ds Max | `TopoLine_Max.ms` | 脚本 → 运行脚本 |
| Maya | `TopoLine_Maya.py` | 在 Python 脚本编辑器中运行整个文件 |

从源码使用时，先在仓库根目录用 Python 3 运行 `python build.py`。脚本和 ZIP 位于 `交付物/`。每个宿主只需对应的单个脚本。等待主界面就绪后运行，再次运行会唤起同一面板。更新前请先导出草图，旧版没有导出功能时请先生成需要保留的网格。关闭旧面板后再运行新脚本。关闭会清空草图。

1. 选择一个可编辑的多边形对象。Max 支持 Editable Poly 或 Editable Mesh，Maya 需要无输入历史的 polygon mesh。若对象带修改器或历史，请先制作独立副本，在副本上处理。
2. 点 **加载模型**，按钮变绿表示加载成功。也可以直接点 **开始编辑** 自动加载。编辑时该按钮变成橙色的 **退出编辑**，点击退出后恢复灰色。在模型上**单击第一个角**，再依次单击另外三个角，点回起点或按 Enter。默认铺出 8 × 8 个四边面。
3. 在 **点线** 中单击已有顶点起笔，单击画出相邻区域的外沿，落到另一个已有顶点或边上。新线和原有引导线围成一圈就自动铺面。按住 Shift 左拖使用当前笔刷，初始为松弛。
4. 进入 **笔刷**，选择蓝色按钮调整网格，或选橙色按钮调整、绘制引导点线。在视口按住 Shift 左键刷动，松手提交。Ctrl+Z 撤销整笔。
5. 在 **区域** 中选行，双击名称改名。显隐控制预览和生成，锁定保护已完成的区域。按住 Ctrl 选中共边的区域，点 **合并**，保留原有面、笔刷结果和内部引导边。镜像以模型包围盒中心为基准，选择世界轴。点 **设置铺设规则** 只改变选区密度，重新铺面可能覆盖手工调整。
6. 点 **生成模型**。所有可见区域合成一个独立的 `TopoMesh` 对象，隐藏区不生成。不同分区默认独立，明确焊接过的共用点会保留。需要连续接缝时请确认合并共边区域。

## 在任意页编辑

开始编辑后，七个页签共用同一个视口。切换页签可查看参数，无需切回点线页。面板上方的提示会随选区、当前工具和按键变化。按 Esc 可退出专用工具。普通点线模式下，未起线时单击空白可清空选择。

**设置 → 渲染面**　默认勾选。如果在 Max 中转动视角或编辑时卡顿，打开「导出」右侧的「设置」，取消勾选即可关闭所有区域的预览填色。网格线、引导点线和选面标记仍然可见，铺面、选面和生成模型照常工作。重新勾选即可恢复。Max 和 Maya 分别记住此设置，切换草图、导入和撤销都不会改变它。

**设置 → 边长不对齐的自动过渡需要人工确认**　默认勾选。取消勾选后，**边连接** 和 **点线** 手动接线遇到两侧段数不一致时不再弹出「自适应过渡」确认窗口，直接确认并执行。区域合并确认仍单独弹出，操作依然可以一次 Ctrl+Z 撤销。Max 和 Maya 分别记住此设置，切换草图、导入和撤销都不会改变它。

**设置 → 顶点吸附合并需要人工确认**　默认勾选。取消勾选后，拖动合并、顶点笔刷吸附、伸出到独立点和边缘复制吸附到靠近的顶点时直接合并，不再弹窗。连接到已有区域顶点或边界边插点时仍会单独确认。Max 和 Maya 分别记住此设置，切换草图、导入和撤销都不会改变它。

**设置 → 环选边拐角阈值**　默认 45°（可设 1°–180°）。`Ctrl+左键双击` 边加选整条边链、或 `D+中键` 追踪整条边链时，优先保持同边界类型直行，转角超过此角度即停止。Max 和 Maya 分别记住此设置。

**预览颜色**　蓝色是已铺面，紫色是选中区域，灰蓝色是锁定区域。点线位于填色上方，模型可挡住背面的拓扑。转动视角检查轮廓和凹陷。隐藏区域会同时隐藏填色、网格和独有引导线。填色只用于编辑，不改变原模型材质和生成网格。Maya 请使用 Viewport 2.0，开启定位器显示。若临时绘制组件加载失败，日志会提示退回曲线预览，此时没有填色。

- **无选区时单击表面或旧点起线，单击引导边插点并直接起线**。起线后单击续画，有选区时单击空白清空选择。**Ctrl+左键** 加选点/边/面（优先级 点 > 边 > 面），**Ctrl+左双击** 在边上选整条边链、在面内选所属区域，**Ctrl+右键** 减选当前类型。空白拖框批量选点线面，按 **F** 在命中类型间轮换（`点 → 边 → 面 → 区域`，切到「区域」自动选中全部框中面所属区域，便于直接 **Ctrl+H** 合并）。选好后按住 **E** 左拖伸出，按住 **D** 左拖复制边缘。松开左键提交，下一次可继续拖出。
- 选中面或区域后，**Ctrl+A** 全选当前类型；选中多个区域后可按 **Ctrl+H** 合并。从已选面或区域内部左拖，公共顶点跟随移动，并逐点贴回原模型。
- 按 **Delete** 删除当前点线、局部面或整区。删面保留邻面仍在用的网格边和顶点，删除后的孔洞会保存在草图和生成结果中。整区删除含最后一面，须确认，同时清理其他区域未使用的引导点及关联线。锁定区域受保护。局部面仅支持选择、移动、删除。
- 重铺可能补回手动删除的面。工具会列出受影响的区域，选择取消可保留原来的孔洞。二选一确认框按 **Y** 确认，按 **C** 或 Esc 取消。持续按住按键不会确认下一框。顶点合并框的 C 表示保持分开。
- **Esc** 取消本次拖动、笔刷或高级工具预览，恢复操作前的选区。画线时只停在最后一个已落下的点，不补闭合边。已确认的结果按 Ctrl+Z 撤销，Ctrl+Y 重做。退出编辑后视口键位归还宿主。
- 套环、焊接、边连接、自动松弛需要在高级页明确点选。此时按工具提示操作，Esc 退出专用状态。仅打开高级页仍然可以画线。

## 使用笔刷

按住 **B**，移向需要的笔刷后松开。停在中心松开不切换，Esc 或右键取消。也可按 Shift+1 至 Shift+5 依次选择松弛、密度、拖拽、推拉、顶点。按住 Shift 预览，Shift 左拖使用。到 **笔刷** 页调整参数。一次选一种笔刷，下方显示对应参数。前三种蓝色笔刷调整已铺网格，允许外轮廓上的中间顶点自由贴面移动。引导点、区域共边、合并后的内部引导边和折痕固定，面数保持不变。橙色笔刷编辑引导点线，可以改变分区。

| 笔刷 | 适用场景与操作 |
| --- | --- |
| 松弛 | 在间距不匀的地方刷动，顶点逐渐靠近相邻顶点的平均位置。Shift+1 切回松弛 |
| 密度 | 局部加密时选「向内收缩」，疏开时选「向外扩张」。按住 Shift+右拖可临时反向 |
| 拖拽 | 沿笔迹持续带动当前范围内的网格顶点。转弯时方向跟随鼠标，移出范围的点保留已经产生的位移 |
| 推拉 | 选择「推离」或「吸引」调整关键点，Shift+右拖临时反向。松手时优先让原网格跟随变形。可能翻面时才尝试重铺对应区域，覆盖手工调整会在控制台提示 |
| 顶点 | 单击放一点，左拖按世界距离等距布点并连线，松手结束。起点和终点可吸附旧点或引导边，默认闭合后自动铺面。需要保留纯线框时取消勾选 |

前四种笔刷各自记忆尺寸和强度。默认半径为模型包围盒最长边的 5%，强度为 0.3。用 `[`、`]` 或 **Shift+滚轮** 缩小、放大范围。顶点笔刷的间距默认 1，采用 Max 系统单位或 Maya 加载时的线性单位。尾段短于间距的 30% 时，将最后一个自动点移至松手位置。例如间距 1、直线全长 3.1，三段依次长 1、1、1.1。单笔最多约 4096 点，超限时请增大间距。

**连续刷动**　快速划过时，笔刷沿路径补刷。松弛、密度和推拉在按住左键停留时也会继续生效，移出模型即暂停。拖拽需要实际移动，顶点笔刷按距离布点，停留不会堆点。网格局部将要翻面时自动减小本次力度，仍不安全则跳过该次影响，保留已刷出的结果。

笔画中按 Esc 或右键可取消。松手后按 Ctrl+Z 撤销，Ctrl+Y 重做。修改仅作用于草图，已生成的模型保持原样。插点、分区和更改规则可能触发重新铺面。普通区域重算可能丢失笔刷调整，过渡区域重算时保留原布线。精修前可先导出草图。

## 合并靠近的顶点

拖动单个引导点靠近另一点，或用 **顶点笔刷** 画回起点、接到已有点，松手时若距离可见目标点小于 9 个视口像素，会高亮目标并询问一次。顶点笔刷需开启「吸附顶点」。平移整条边、成组移动和途中经过其他点都不会弹窗。

- **合并顶点** 保留绿色目标点的位置，把相连的引导线接到它上面。重合的边只保留一条。顶点笔刷仍按「闭合后自动铺面」开关处理闭环。
- **保持分开** 是默认选择。松手位置合法时保留独立点，不吸到目标点或相邻边。若拖动会造成非法交叉或退化，则恢复拖动前状态。

单点合并可能重铺关联区域。锁定、隐藏或合并后会破坏轮廓的点受到保护。一次 Ctrl+Z 可把移动、连线和合并一起撤销。

## 高级工具

在 **高级** 查看或调整参数。Ctrl 单击点或边进行加减选，拖框批量选择。伸出和边缘复制在任意页均可使用。拖动时右键或 Esc 取消，松手后 Ctrl+Z 一次撤销整次创建并恢复原选区。

**白色点线** 表示手动选区，**浅蓝色点线** 表示可继续伸出、复制或放环的位置。要接着做，直接继续原操作。单击、Ctrl 单击或框选会开始新选区。Esc 结束连续操作并保留选区。单击模型外空白处清空选择。确认焊接、边连接或自动松弛后会清空点线选择，Ctrl+Z 可恢复操作前的选区。

### 伸出

1. 选 A、B，按住 E 向 A → B 的方向左拖。可以从视口其他位置起拖。第一段移动决定从哪端伸出，反向则从 A 端开始。拖得越远，生成的组数越多。
2. 选 A、C 且中间已有 B 时，一组包含两段。生成 A–B–C–D–E 后，工具选中 C、E 并高亮 C–D–E，继续拖动仍按两段一组。两点之间有多条同样短的路径时，将途经点也选上。
3. **最大转角** 默认 0°，沿末段方向贴面前进，遇到凸/凹折痕（如 90° 硬边、锐角棱边）会自动折面继续等距延伸（约 150° 以上反向薄壁仍受保护不穿透）。调高后逐段跟随鼠标轨迹，每段转角上限可设为 0–180°。**吸附范围** 默认是单段间距的 30%。
4. 遇到另一块区域时先看绿色目标。可以复用旧点时确认接线，否则确认在边界插点。插点可能重铺相关区域并覆盖手工网格调整。默认取消整次伸出。靠近独立点可直接吸附。关闭 **闭合后自动铺面** 可保留新围成的线框。

### 边缘复制

选一条相连的开放链或一圈空闲边界，按 **D+左键** 向外拖出；按 **D+中键** 会扩展为整条连续自由边链后拖出。**无选中边时**，按 **D+左键** 可直接拖动光标下的单条自由边，按 **D+中键** 可直接拖动整条连续自由边链。松开鼠标立即确认放置；仍按住 D 时移到其他自由边可直接起拖，松开 D 后自动清除临时续接边高亮（保留手动选区和拖出排数滑条重算）。**拖出排数** 默认 1，可设 1–128。拖动距离决定总宽度。单段独立线拉一排得到一个四边面，已有 8 段的区域边拉 3 排得到 24 个四边面。一次拉出的网格组成一个区域，自动选中新边缘，可以直接再拉。

**轴吸附** 默认选「智能」。接近 X、Y 或 Z 世界轴（约 22° 内）时自动吸附并显示红、绿、蓝辅助线；故意偏离轴向（超过约 32°）时自动平滑切换为自由贴面拖动。也可手动选择「关」或固定 X、Y、Z 轴。横向手抖不影响固定轴拖出距离，轴正对视线时请先转动视口。开放边仍逐点贴回模型。

套环预览出现橙色点，放环后自动切到边缘复制时，会选中截面法线对应的世界轴。例如 Z 截面会选 Z 轴，每一排都沿真实截面布点并维持原有 X 或 Y 中面对齐。可直接继续按 D 拖动。没有橙色点时，自动切换会选「关」。可随时手动改轴或关闭吸附。

遇到开口、分叉或不能继续保持对称的位置，工具提示并停在本次同方向上一次有效的预览。松手提交该预览，没有有效预览则不创建。按 Esc 或右键取消，Ctrl+Z 一次撤销整次拖出。切换到其他工具后重新选择闭环时，会重新判断该环是否满足对齐条件。

请只选一层。框住新旧两排、选到内部共边、分叉或待铺面边时，请重新选边。不同次拉出的区域可按需在区域页合并，生成时沿用原有分区规则。

### 套环连续操作

1. 编辑状态下按 **`R`**（或点 **高级 → 套环**）进入套环会话。在手臂、手指或管件上悬停检查黄色预览；**智能** 自动估计截面，**连续截面** 参考上一圈走向，**X / Y / Z 截面** 固定世界轴作为截面法线，粉色点表示未找到闭合环。
2. 单击放置第一个套环（选 **手动方向** 时按下左键沿管身拖出方向再松手）。放好后仍留在套环会话中，**不会**自动切换到边缘复制，也不立即写入区域列表。
3. 已有活动环后，在非手动模式下可直接交替操作：
   - **左键拖动**：直接从当前活动环伸出边缘并构造四边面带（命中镜像优化时自动轴吸附并逐排贴面）；松手后新边缘成为活动环，可立即调整 **拖出排数** 实时重算本段。
   - **左键单击**：在鼠标位置放置下一圈套环，并按 **拖出排数** 自动与上一环连接构造面带（悬停时实时预览连接结果）。
   - **Backspace / Ctrl+Z**：在会话内回退上一环/上一段面带，不退出套环。
4. **右键 / Esc / Enter / 再次按 R / 点「完成套环」**：放弃当前未确认的鼠标预览，保留所有已确认的套环并退出套环。多段面带自动合并为单个区域并保留中间套环引导边；仅放 1 个环时保留为闭合引导线。整次会话可用 Ctrl+Z 一步撤销。
5. 套环面板新增 **拖出排数**（默认 1，范围 1–128），与边缘复制共用同一参数；独立 **D + 左拖** 边缘复制功能保持不变。

**镜像优化** 默认开启，适合头部、躯干和规则管件。选择 **X / Y / Z 截面** 或让 **智能** 找到接近世界轴的截面。工具检查经过模型包围盒中心的另外两个世界轴中面。预览中，橙色点表示与对称面对齐的顶点。例如用 Z 截面在正圆柱上放 12 点环，四个橙色点分别落在 X、Y 中面上，沿同一圈移动鼠标不会转动排布。

偶数点可对齐一个中面，点数为 4 的倍数时可同时对齐两个。近似对称时，两侧沿实际轮廓分别等距布点。奇数点、未找到合适对称面或取消勾选时，按原方式从鼠标位置起排。**连续截面** 和 **手动方向** 不使用此开关。开关只影响后续放环，Ctrl+Z 可撤销一次放环。

高级工具参数随草图保存，旧文件使用默认值。遇到分叉、薄壁、开口和急弯时请检查背面和预览。工具不会自动封盖或桥接独立环。放环和随后拖出网格各自可以撤销。仅修改草图，原模型和已生成的对象保持原样。

### 焊接工具

消除两个端点或两片网格之间的缝隙。也可直接选中 **2 个点或 2 条线段**后按 **W** 切到焊接工具并查看预览（选区不符或计算失败会弹窗提示），确认后**再按 W** 执行焊接。或手动选 **高级 → 焊接工具**，依次单击两条引导边的中段，第一条为蓝色 A，第二条为白色 B，无需按 Ctrl。只有 A 时无法提交。两边已共用一个角点时只配对剩余点。焊两个点时依次点两个端点。点和边不能混选，选错时单击空白重新开始。

点击 **设置 A 组** 或 **设置 B 组** 会打开一个非模态独立窗口，列出当前组的全部点与边。窗口保持打开期间可直接在视口中继续点选或框选，列表实时更新；点 **确认选择** 写入本组，点 **取消** 还原打开前的选区。

1. 检查黄色配对虚线。两组散点须等量，每组最多 256 点。相连的链按顺序匹配。闭合环可用 **偏移** 调整起点，必要时勾选 **反转匹配**。
2. 默认取中点并贴回模型表面。选择 **保留 A 组** 或 **保留 B 组** 可固定一侧。最大距离用当前模型单位，设为 0 表示不限。
3. **焊接边后合并区域** 默认勾选。勾选后两片网格共边时按下面的提示确认合并；取消勾选仍会对齐并焊接共边顶点，但保留两个独立区域。仅焊接一个角点时分区仍独立，生成时共用该顶点。已有网格的接缝需要相同分段，操作会保护原有网格，拒绝折叠、轮廓退化和非法连接。
4. 点 **确认焊接** 或再按 **W**。焊接后可继续选下一对。按 Esc 或右键退出，Ctrl+Z 一次撤销本次焊接及合并。若提示两侧段数不同，先统一边界段数，或预留间隙后用边连接做过渡。

### 边连接

保留两侧边界，在空隙中铺出四边形。可连接两条开放链或两个闭合环。按已有网格的实际段数匹配。一条引导边上有 8 格，就按 8 段计算。也可直接选中 **2 条线段**后按 **C** 切到边连接并查看预览（选区不符或计算失败会弹窗提示），**再按 C** 确认连接。

- **直接连接**　单击一侧并 Ctrl 加选另一侧。多段时可用 **设置 A 组** / **设置 B 组** 打开独立窗口查看与调整两组选区，选好后直接预览。
- **拖拽连接**　选中起始边，在模型表面按住 Shift 左拖。面带沿鼠标轨迹弯曲，靠近目标边时显示绿色接入点。松手保留预览。没有吸附目标也可确认拉出新面带。要精确指定多段目标，可先选好 A、B 两组再拖。
- **密度**　默认延用相邻网格的排间距和长宽比。两侧密度不同时渐变。两侧都未铺面时使用右侧的备用间距，默认 1 个模型单位。也可指定尺寸或固定 1–128 排，单次最多 32768 个新面。
- **段数不一致 → 自适应过渡**（默认）　接满两侧。比如 6 接 8，保留两边所有格子，在面带内部用一对三价点、五价点改变布线。开放链的偏移设为 0。自动密度会给过渡留出至少 3 排。固定排数不足时，按预览提示提高排数。差值较大时会分层过渡。
- **段数不一致 → 局部接入**　裸线可补分段。有网格的两条开放边段数不同时，只接长边的一部分。例如 8 接 12，偏移 0 接第 3–10 段，−2 接第 1–8 段，+2 接第 5–12 段。余段留作开放边界。该选择只在当前面板生效，不改变点线页的确认规则。
- **提交**　点 **确认连接**。默认勾选 **连接后合并区域**，需要独立编辑面带时可取消勾选。独立面带生成后与邻区各有一排顶点，后续可在区域页合并。

**自适应过渡确认**　检查预览中的段数和排数，点 **确认连接**。只有实际需要过渡时才弹窗。默认 **取消**，按 Esc 也会保留预览。明确点 **确认过渡** 才能继续。即使关闭区域合并也要确认。差值为奇数时（例如 6 接 7），开放面带的一条自由侧边会比另一条多 1 段。闭环没有自由侧边，奇数差无法全四边面连接，请先调整其中一圈的段数。

**区域合并确认**　焊接和边连接需要合并区域时，另行列出涉及的编号、名称和新建面带。默认 **取消**，保留当前预览供调整。点 **合并** 才写入草图，每组合并后保留首个区域的名称。整次操作可用 Ctrl+Z 一次撤销。

**调整过渡**　拖动引导点时，网格跟随变形并保留过渡布线。将要翻面时请缩小移动幅度。保存并重新导入草图后仍可这样调整。「重算四边面」保留已确认过渡的面连接和共边采样，重新贴合内部顶点。需要改变过渡密度时用「设置铺设规则」。插点、分割或更改生效的规则可能改变过渡结构。

### 自动松弛

点选已铺面区域，按 Ctrl 可加减选。拖动 **松弛程度** 滑条（0–100，默认 50）。0 恢复操作前状态，100 显示本次计算的完整松弛结果。来回调整会从同一个原始网格计算。松弛作用于整个所选区域，包括当前视角看不到的部分，保持面数和连接关系。

默认固定外轮廓、折痕与内部引导边。关闭 **固定外轮廓** 允许自由边界的中间点沿边滑动。区域共边和引导点始终受保护。检查预览后点 **确认松弛**。

**取消和撤销**　这三个工具在预览期间都不改动原草图。按 Esc、右键、点面板 **取消** 或切换页签可放弃操作。确认后按一次 Ctrl+Z 撤销整次修改，包含随之发生的区域合并。隐藏、锁定或待铺面区域需先恢复到可编辑状态。

## 区域列表右键菜单

在 **区域** 列表中，按住 Ctrl 点选多行，或按住 Shift 选取连续行。右键已选行可操作整组，右键未选行会改为只操作该行。右键空白处不弹菜单。

- **隐藏 / 显示、锁定 / 解锁** 对整组选区生效。选区中状态不同时，两个方向都可选。
- **合并** 只在多选的右键菜单中出现。**镜像** 选择轴后复制所选区域。**重算四边面** 只处理选区。选区含锁定区域时，先解锁才能合并、重算或删除。
- 通过右键 **删除**、面板删除按钮或选中整区后的 Delete 键删区，都会先显示数量和区域编号。默认是 **取消**，也可按 Esc 放弃。确认后清理其他区域未使用的引导点及关联线，保留已生成的模型。一次撤销恢复整批区域和选择。

## 保存草图，稍后继续

1. 打开 **导出**，点 **导出草图**，选择本地位置保存为 `.topoline`。无需收笔或生成模型。文件保留引导点线、开放链、区域、显隐锁定、笔刷调整后的网格、折痕、铺设和笔刷参数。导出不占撤销步骤。
2. 下次打开原场景，选中同一个原模型，点 **加载模型**。打开 **导出 → 导入草图**，选取文件。未加载时会读取当前选中的单个模型。已加载时以面板显示的模型为准。
3. 点击 **开始编辑**，在任意页继续。若已在编辑，导入后立即刷新。导入会替换面板草图，点标题栏 **撤销** 可恢复上一步。损坏或不匹配的文件不会替换草图。

草图不包含原模型、已生成的场景对象和撤销历史。请另存原场景，保持原模型位置、尺寸和单位一致。关闭面板前记得导出。导入后如需保留旧版的折痕外观，直接使用已存网格。要应用新算法可选区后点 **重算四边面**，普通区域会替换手工网格调整。

## 选择铺设规则

点线页第一行选择 **铺设规则**，顺序为 **自动**（默认）、**段数均匀**、**尺寸均匀**。闭合生成区域时，该区域的铺设规则随之固定，修改面板参数不会改动未选区域。选中单个或多个区域时，点线页会自动回填规则（多选取值不一致时以括号混合显示）；此时调整某项参数会同步更新并重算**全部未锁定的选中区域**（含锁定区时保留锁定区并在修改后刷新显示）。

| 规则 | 第二行 | 铺面方式 |
| --- | --- | --- |
| 自动（默认） | 网格分段，默认 8 | 规则四边面优先、无过渡奇点。无共边时全部按网格分段创建；有共边时共边保持原段数、对边自动匹配共边，其余自由边按网格分段。不弹过渡确认框 |
| 段数均匀 | 网格分段，默认 8 | 每条由角点界定的关键边按指定段数铺设。遇到与已有共边冲突时会询问是否自适应过渡 |
| 尺寸均匀 | 网格尺寸，默认 1 | 输入目标边长。测量世界坐标中的边长，按两组对边分别估算段数。例如长 5.2、宽 2.1 的矩形，尺寸设为 1 时约为 5 × 2 格 |

尺寸按 Max 系统单位或 Maya 加载模型时的线性单位计量。生成优先，实际格长允许浮动。共边匹配、折痕、异形分块或面数上限都可能改变实际段数。若有投影折叠，工具会尝试其他密度，面板保留输入值。

五边轮廓容易在短边附近挤成一排长条。工具会检查每格四个角及相邻边长比例，在需要时比较不同分块。分块只改变内部网格，原来的五个引导点不动。若旧草图有拉长的网格，可在 **区域** 选中这几块点 **重算四边面**，或选中相邻区域一起合并。

### 单独修改一个或多个区域

1. 在 **区域** 页选中要调整的区域，可用 Ctrl 多选。点列表下的 **设置铺设规则** 或右键同名菜单。含锁定区时请先移除该行或解锁。列表「铺设」列显示默认、独立数值或混合。
2. 选 **设置独立规则**，选择段数均匀或尺寸均匀，设置角点阈值。建议先用 **自适应过渡** 和自动排数。已有网格笔刷调整可能被重铺替换。未选区域的网格和共边顶点保持原样。
3. 点 **预览** 查看选区面数、过渡区域数和实际共边段数。编辑状态下视口同步预览。点 **应用** 一次提交，取消或 Esc 放弃预览。Ctrl+Z 一次撤销，Ctrl+Y 重做。原模型和已生成对象保持原样。
4. 要让相邻区域各自保留目标密度并调整共边，多选后在操作中选 **保留各自规则，协调共边**。需要完整的四边区关键边。若想让生成模型的公共边焊接，随后在区域页合并。

| 共边处理 | 适用场景 |
| --- | --- |
| 自适应过渡 | 例如邻区 8 段，当前区设为 12 段，保留公共边 8 段，在本区内增加布线。规则四边区两条对边均受限时可向中间过渡，周围受限时尝试在中心铺设目标密度。临时分块不增加引导线 |
| 固定共边 | 保持相邻采样，允许本区实际分段偏离目标，避免增加过渡奇点 |
| 严格匹配 | 要求四条关键边达到指定段数或按尺寸估算的段数，无法满足时保留原网格 |

排数指每条过渡面带的排数。奇数段差需要可调整的侧边。若空间不足、侧边受限或投影失败，尝试自动排数、降低密度差或沿折痕划出独立四边区。复杂凹区及跨折痕区域不保证能自动过渡。预览失败不修改草图。

独立规则随镜像、分割、合并和草图文件保留。混合区域按原分块保存规则，给整个区域重新指定规则可统一各块。旧草图缺省规则或 `update_existing` 标记在导入时会自动固化为对应规则，旧 `params[0]` 编号自动映射。

## 沿现有区域继续画

**手动接线的自适应过渡**　点线页从已有区域接出四边轮廓，或在两个区域之间补齐两条连接线。最后落到旧点、旧边，或用 Enter、右键闭合时，会检查共用关键边和对边的分段。两侧不一致时，弹窗列出区域编号与段数。点 **确认过渡** 在新区域内铺四边面。取消或 Esc 会回到最后接线前，临时插点也会撤回。确认后 Ctrl+Z 一次撤销接线和铺面。等段时沿用普通铺面。若侧边段数受限或跨越尖锐折痕，请先划出独立四边过渡区。需要连续输出时，在区域页合并对应区域。

假设已有四边形 A–B–C–D。双击 B，向外点出 E 和 F，再点 C。工具会借用 B–C，直接铺出 B–E–F–C。到 C 就收笔。两个独立区域之间只接一条线时保留这条线，再连另一侧围成一圈后铺面。

黄色线跟随鼠标，靠近旧点时点会放大，靠近边时整条边和插点位置会亮起。浅绿线表示存在可借用的边界，粉色提示交叉或 Alt 删除目标。

在已铺面区域内部点出游离点或画未闭合的线，原网格继续显示。新线接通两侧边界后分割区域。在原区内部独立画一圈，闭合后自动补连接边，原区域成为外环，内圈单独成区。无法分区时保留原网格，调整内圈后再试。按一次 Ctrl+Z 可撤销闭合和本次分区。

## 调整闭合轮廓和折痕

- **待铺面** 表示轮廓已闭合。拖动顶点、插点或调整分段会重试，也可以选中该行点 **重算四边面**。未铺出的区域不参与生成。若出现粉色交叉线，拖开交点即可继续调整。向已有边接线时请直接点在目标边上。
- **跨折痕** 时，在折痕两侧落点，让折痕穿过区域。工具按面法线突变超过 35° 识别折痕。圆柱顶面跨到侧面时，沿弯曲上沿跟踪并固定一排共用边。遇到圆角、短折痕、交汇或一次跨过大半圈时，可沿折痕手画引导边分区。
- **合并** 优先焊接原网格，保留孔洞、手工网格调整和内部引导边。尺寸均匀模式下，若共边段数冲突且没有手工调整，工具会自动协调分段，面数可能变化。有网格笔刷记录或使用固定段数时会先询问是否重铺。取消可保留原区。
- 若合并提示具体的 **待铺面** 编号，调整对应区域的引导点或重算。旧版在圆柱外沿产生的重复轮廓，确认已经由选中分块完整覆盖且会造成多重共边时，合并自动去重。仅接触一点、分离或真正的多重共边仍需调整。一次撤销可恢复合并前各区。

## 常用操作

| 操作 | 方法 |
| --- | --- |
| 插点与接线 | 无选区时单击引导边在高亮处插点并直接起线；光标 9 像素内有两侧匹配的边界网格顶点时优先复用，保留原网格。其他位置可能重铺。正在画线时单击另一条边会插点并接线 |
| 移动点线 | 多选后，在任一选中点、选中边或其端点上按住左键拖动，整组贴面移动。两端都已选中的边也能起拖。可继续按住 Ctrl，松开鼠标保留选区。Esc 或右键取消，Ctrl+Z 撤销整次拖动。单点靠近另一点时松手确认合并 |
| 笔刷 | B 选择笔刷，Shift 左拖使用。密度、推拉可按 Shift+右拖临时反向。`[`、`]` 或 Alt+滚轮调整半径 |
| 收笔 | Enter 或右键。三个及以上的点闭合成区，更短的链保留为引导点线 |
| 退一点 / 停笔 | Backspace 退一点。点完 A、B、C 后松开鼠标，按下并松开 Esc，保留 A–B、B–C 两段，不闭合、不铺面。可另起一笔，或按 Ctrl+Z 继续原来这笔。拖动、框选或松弛中按 Esc 取消本次操作 |
| 选择点线 | 点线选区按 Ctrl+A 全选引导点，包括背面点，跳过隐藏区的独有点。Ctrl+左键加选，Ctrl+右键减选。空白处拖框默认只选正面可见点，在「设置 → 框选到背面」勾选后可选中被模型挡住的点；单点框选后按 **F** 轮换命中类型 |
| 删除点线 | 选中顶点或边后按 Delete。Ctrl+左键可加选，Ctrl+右键减选。Alt+左键松手原地删除高亮的点或引导边（拖动不误删）。两条邻边的点会自动接合，删边保留端点并移除依赖它的区域 |
| 选择面和区域 | Ctrl+左键选面，Ctrl+左双击选所属区域（或整条边链），Ctrl+右键减选。也可在列表选区域。选中多个区域可按 **Ctrl+H** 合并。左拖已选面移动，Delete 删除 |
| 切换页签 | 编辑时按 Ctrl+Tab |
| 撤销 / 重做 | 标题行按钮，或在编辑视口按 Ctrl+Z、Ctrl+Y / Ctrl+Shift+Z |

## 撤销和恢复

一次拖动或一笔笔刷操作记为一步。最后一次单击触发的插点、接线和铺面一起撤销，回到落笔前的线。悬停和右键取消拖动不占历史。撤销后进行了新编辑，原来的重做分支会清空。插件保留最近至多 100 步，重载大模型或高密度区域时会提前淘汰较早的记录。切换语言和页签不占用编辑历史。

退出编辑会清掉视口预览，保留面板中的草图和历史。此时视口按键回到宿主，插件操作仍可用标题行按钮撤销。若只想回到加载前，可撤销加载或关闭面板。关闭面板会丢弃草图与插件历史，已生成的对象仍在场景中，可手动删除。

编辑使用加载时的表面数据。改变原模型、动画帧或场景前请先退出，再重新加载。生成后若又通过宿主改动了对象或历史，插件会在无法安全回退时提示。此时请在宿主检查生成物。建议在场景副本中操作。

## 实测环境

| 宿主 | 已实测 | 待验证 |
| --- | --- | --- |
| 3ds Max | Windows，2020，Python 2.7，PySide2，Nitrous | 其他版本，包括 Python 3 与 PySide6 组合 |
| Maya | Windows，2020，Python 2.7，PySide2，Viewport 2.0 | 其他版本，包括 Python 3 与 PySide6 组合 |

核心算法另在 Python 3.9 运行。两端使用独立场景测试立方体与 JadeToad，Maya 另验证全身草图的合并与生成。其他版本、百万面资产、跨屏缩放和多小时连续作业待验证。仓库内的 `docs/测试与发布.md` 记录测试方法和结果。

## English quick start

In **Settings → Render faces**, clear the checkbox to skip face shading in the viewport. Guides, grid lines, face selection and mesh generation remain available. Check it again to restore shading. Max and Maya remember the choice separately.

In **Settings → Confirm unequal-count adaptive transitions** (enabled by default), clear the checkbox to skip the adaptive transition confirmation dialog for unequal-count bridges and manual guide loops and apply them directly. Region merge confirmation remains separate. Max and Maya remember the choice separately.

In **Regions**, select one or more rows and choose **Region spacing**. Preview a local rule (**Auto**, **Uniform count**, or **Uniform size**), then **Apply**. Newly closed regions freeze their rule immediately; changing **Guides → Spacing rule** no longer updates unselected regions. Selecting regions fills the Guides parameters (showing mixed values in parentheses when selections differ), and editing a parameter updates and rebuilds all unlocked selected regions. Esc cancels a preview and Ctrl+Z undoes a committed batch.

In **Advanced → Bridge → Unequal counts**, choose **Adaptive transition** for a full quad strip, or **Partial bridge** to leave a span open. An odd difference needs an extra segment on one free side and is unavailable for closed rings. **Guides** also checks shared counts when you close a four-sided patch. Confirm the transition before applying it. Cancel keeps the bridge preview or restores the open stroke. Region merging has a separate confirmation. Undo the entire edit with Ctrl+Z.

**Extrude → Axis snap** defaults to Off. Choose X, Y or Z and hold D while dragging along the red, green or blue world axis. Ring automatically selects its section axis when orange alignment points are present and switches to Off otherwise. Each constrained row follows the mesh cross-section. If symmetry is lost, release to keep the last valid preview or press Esc to cancel.

In **Advanced**, white guides show a manual selection. Light blue guides mark where you can continue the last operation. Click, Ctrl-click or box-select to start a new selection. Applying Weld, Bridge or Auto Relax clears the guide selection.

**Mirror optimization** is on by default for Ring in Auto and World X/Y/Z. On nearly symmetric, axis-aligned sections, orange points mark alignment to the model bounding box midplanes. Choose an even count for one plane or a multiple of four for both. Odd counts and unmatched contours keep cursor-based sampling. Follow previous ring and Manual direction ignore this setting.

In **Advanced**, pick guide points with Ctrl+LMB/RMB or a box. **Extend** repeats the selected span when you hold E and drag. Max turn defaults to 0°. Confirm before connecting to a region or inserting a boundary point. **Extrude** pulls a single chain or rim into a multi-row strip when you hold D and drag, then selects the new rim. **Ring** (shortcut **R**) stays in a continuous session: click to place the first ring, then drag to extrude or click to place and auto-connect the next ring; Backspace / Ctrl+Z steps back inside the session, and RMB / Esc / Enter / **R** commits the confirmed rings as a single region. For Manual direction, drag along the tube starting at the cut. Right-click or Esc cancels a drag preview. Ctrl+Z restores the previous sketch and selection.

In **Brushes**, the blue Relax, Density and Grab tools reshape the grid, including free outer samples. Guide points and shared seams stay fixed. Grab moves vertices along the full stroke. Relax, Density and Push / Pull keep working while you hold the mouse button down. Push / Pull moves guides and deforms existing grids on release. If a quad would fold, the affected patch may be rebuilt. Shift+RMB drag reverses Density or Push / Pull. Hold B and release over a brush, or use Shift+1 to Shift+5. Shift-drag uses the current brush. Use brackets or Alt+wheel to resize the brush. Vertex draws connected points at world-space intervals and combines a final segment shorter than 30% of the interval with its predecessor. Esc or right-click cancels a stroke. Ctrl+Z undoes it.

Release a single dragged guide point or a Vertex stroke within 9 viewport pixels of a visible point to choose **Merge points** or **Keep separate**. Enable **Snap to points** for Vertex. Merging keeps the highlighted target and reconnects guides. Ctrl+Z restores the entire edit.

Drag the Max or Maya script into its viewport. Select one editable mesh without modifiers or incoming construction history. Switch to English and click **Start editing**. Double-click the surface to begin, then click to add each corner. Click the first point or press Enter to close it.

When idle, click the surface or an existing point to start a stroke, or click an edge to split and start drawing. A new loop fills immediately. Blue marks filled patches, purple marks selected patches and gray-blue marks locked patches. In **Weld**, click the middle of each boundary in turn. Check the pairs and confirm. Press Esc to exit. Drag a point, edge or selection to move it. Right-click during a drag to cancel. Use Ctrl+LMB to add points, edges or faces (Ctrl+double-click selects an edge chain or owning region) and Ctrl+RMB to remove. Box-select and press **F** to cycle hit types. Press **Ctrl+H** to merge multiple selected regions. Drag selected faces to move them. Delete removes the selection. Confirm repaving with Y or cancel with C to keep holes. Click the background to deselect. Use **Regions** to select, hide, lock, mirror, merge or rebuild patches.

Esc ends a stroke at the last placed point and keeps editing active. Click **Exit editing** to leave. Hold Alt and click the highlighted point or edge (release within 4 px) to delete it. Move the points of an **Unfilled** loop to retry meshing. Sharp folds can produce pinned edge rows. Merging welds matching boundary samples and keeps internal guides.

In **Guides**, Ctrl+A selects all non-hidden guide points. Enable **Select through mesh** to include occluded points in a box selection. Left-drag a selected point, a selected edge or its endpoint, or an edge between selected points to move the group along the surface. You can keep Ctrl held. Esc or right-click cancels the drag. Ctrl+Z undoes the entire move.

**Uniform count** sets the segments per key side. **Uniform size** uses an approximate world-space edge length and adapts subdivisions to keep patches valid. A loop drawn inside an existing patch splits it into a ring and a separate center. In **Regions**, selected guides turn white. Merging supports rings and closed shells.

In **Regions**, Ctrl-click or Shift-click rows, then right-click a selected row to hide, show, lock, unlock, mirror, delete or rebuild the selection. Merge appears in the menu for multiple rows only. Deleting regions requires confirmation and removes guide points unused by other regions. Generated meshes stay unchanged. Press Esc to cancel or undo the batch in one step.

**Generate mesh** creates a separate object from all visible quads. Undo with Ctrl+Z and redo with Ctrl+Y or Ctrl+Shift+Z in the editing viewport. The title buttons also work after exiting edit mode. Closing the panel clears the sketch and its history. Delete the generated object manually if needed. The source mesh stays intact.

Use **Export → Export sketch** to save a `.topoline` file before closing. Load the same model in the same position and units, then **Import sketch** and resume editing. Import replaces the sketch in one undo step. Click a guide point to select it and press Delete to remove it. When shared counts conflict, merging can rebuild compatible subdivisions. The panel asks before replacing manual relaxation or changing fixed counts.

## 许可证

本项目采用 [MIT 许可证](LICENSE)（Copyright (c) 2026 Ginkgo 银杏）。可自由使用、修改、商用和再分发，需保留版权与许可声明。离线包内的 `LICENSE` 与仓库根目录一致。

This project is licensed under the [MIT License](LICENSE).
