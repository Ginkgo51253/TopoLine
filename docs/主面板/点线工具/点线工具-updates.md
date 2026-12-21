# 点线工具更新记录

> 记录主面板中本功能的变更与验证。

## 2026-12-21

- **变更**　`Sketch.erase()` 对保留的完好分块按共享引导边拆分为连通分量（`_part_components`），删除合并区中间共边导致剩余分块断开时自动拆分为多个独立完好区域并保留各自原网格，修复 `Problem('adjacent')` 报错导致无法删除的问题。
- **涉及源码**　`src/topoline/model.py`、`tests/test_model.py`
- **文档联动**　[点线工具](点线工具.md)

- **变更**　升级 `Sketch.erase()` 为分块级保留：在多块合并区域中删除部分顶点导致个别分块失效时，保留完好无损的其余分块及原网格（通过 `_extract_subgrid` 直接提取子网格并保留 `rims`/`seams` 与原规则；无法无损拆分时按原规则回退重铺），不再连带销毁整区。
- **涉及源码**　`src/topoline/model.py`、`tests/test_model.py`
- **文档联动**　[点线工具](点线工具.md)

- **变更**　多点与整边拖动新增靠近合并检测（9 px 视口像素 + 同侧薄壳法向，一对一最近去重）；拖动中绿色高亮目标点，松手时单对走 `confirm_weld`、多对走批量框 `confirm_weld_batch`（「全部合并 (Y) / 保持分开 (C)」），确认后通过 `Sketch.weld_many` 在副本上原子重映射并一次撤销。
- **原因 / 触发**　统一伸出、边缘复制、多点及整边拖动的靠近合并提示。
- **涉及源码**　`src/topoline/model.py`、`src/topoline/interaction.py`、`src/topoline/panel.py`、`src/topoline/labels.py`、`tests/test_interaction.py`、`tests/test_advanced.py`、`tests/ui_check.py`
- **文档联动**　[点线工具](点线工具.md)

- **变更**　取消默认铺设规则跟随功能（新建区域闭合即固化，移除「修改时更新跟随默认的区域」复选框）；「默认铺设规则」更名为「铺设规则」，顺序调整为「自动 / 段数均匀 / 尺寸均匀」，默认「自动（8 段）」（规则四边面优先、无奇点、免弹窗：共边保持原段数、对边匹配共边、自由边按网格分段）；新增 `F + 双击` 与列表选中新区域时自动回填点线页参数，修改参数仅重算最新选中的那个区域。旧 `.topoline` 保持 `version=1` 向后兼容（自动映射旧 `params[0]` 编号、忽略 `update_existing` 并固化缺省/`None` 规则）。
- **原因 / 触发**　用户调整铺设规则与区域选区联动设计。
- **涉及源码**　`src/topoline/paving.py`、`src/topoline/project.py`、`src/topoline/model.py`、`src/topoline/rule_ui.py`、`src/topoline/interaction.py`、`src/topoline/panel.py`、`src/topoline/labels.py`
- **文档联动**　[点线工具](点线工具.md) · [区域工具](../区域工具/区域工具.md)

- **变更**　增加起笔到铺面检查、删除和退点，分离渲染规则。
- **原因 / 触发**　核对普通视口与专用工具的输入边界。
- **涉及源码**　`src/topoline/model.py`、`src/topoline/interaction.py`、`src/topoline/panel.py`
- **文档联动**　[点线工具](点线工具.md)

## 2026-12-18

- 单击选择和双击起线分离。两端共用点线颜色、圆点尺寸与区域填色。Maya 增加深度测试绘制和临时曲线回退，Max 填色随遮挡样点裁剪。

- 六个页签均能画线、插点和移动。单击模型外空白处清空选择，Esc 取消当前预览并保留选区。

- **铺设范围**　点线页管理默认参数，新增跟随开关。关闭后第一次修改默认值时保留已有密度，区域页可恢复跟随。见[区域独立规则](../区域工具/区域工具.md#局部密度与过渡)。

- **Max 开放线收笔**　修复按下 Esc 时同步进入 MAXScript 的问题。三点停笔保留两边，另起一笔不接回第三点。回放检查撤销和重做，见[快捷键更新记录](../UX系统/快捷键/快捷键-updates.md)。

- **共边过渡**　手动接线成区时检查共边密度，确认后使用全四边面过渡，取消保留最后接线前的笔画。见[接线和闭合](点线工具.md#接线和闭合)。

- **变更**　多选点线后可保留 Ctrl，从选中边端点或两个选中点之间的边起拖。快速按下并松开也会检查拖动距离。见 [Errors E14](../Errors.md)。
- **验证**　`tests/test_interaction.py` 覆盖混选、共享点去重和没有中间移动事件的拖动。`tests/ui_check.py` 检查连续按下、锁定和 Esc 取消。

- 单点拖动至邻近顶点，松手确认后保留目标、合并引导边并更新区域。多选移动及拖边保持原操作。用 `tests/test_model.py` 和 `tests/ui_check.py` 验证合并、保持分开及整步撤销。

- **变更**　五边区域比较每格四角的形状和相邻边长比例。常规铺面质量差时，比较不同对角线分块，保留原始引导线。
- **验证**　`tests/test_geometry.py` 检查细长、平角、凹角、浅转折和共边分段冲突。Max 2020 独立场景复测顶部五边区域与合并结果。

- **变更**　单击选点和折线预览并存。大跨度折痕按两端切向估算弧线，在局部验证，弧形边参与铺面。
- **验证**　`tests/test_creases.py` 覆盖不同跨度和方向，`tests/test_interaction.py` 覆盖立即删除、右键保留和加选。

- **变更**　第一行选择铺设规则，第二行分别记忆整型分段和世界单位尺寸。尺寸允许浮动，优先成面。新增背面框选开关。面内独立闭合时重铺外环和中心。
- **验证**　`tests/test_layout.py` 检查尺寸浮动、折叠重试、共边匹配、过密限制、内外面积和延迟分割。`tests/maya_check.py` 验证米与厘米的换算。

- **变更**　加载成功和编辑状态分别用绿色和橙色标记。轮廓可先闭合，调整待铺面轮廓后自动重试。检测跨区折痕，分块铺面并固定折痕顶点。
- **验证**　`tests/test_creases.py` 检查折痕两侧共边、松弛与相邻区域。`tests/ui_check.py` 检查按钮切换、待铺面轮廓修改、撤销及重做。

- **变更**　贴面预览、边上精确插点、多选拖动、借旧边闭合与交叉检查。新增 `src/topoline/network.py` 和 `tests/test_network.py`。见 [Errors E5](../Errors.md)。
- **验证**　双宿主回放点到边、边到边和玉蟾相邻区域。核心用例覆盖跨区补缺口、借多条边、共享点移动与投影缓存。

- **修复**　同一松弛采样点覆盖的多个区域一起更新。见 [Errors E4](../Errors.md) 和 `tests/test_model.py`。

- **变更**　在加载的单个表面上绘制边界，闭合后生成四边面。
- **原因**　落实需求基线和当日补充的撤销、重做要求。
- **涉及源码**　`src/topoline/geometry.py` · `src/topoline/interaction.py` · `src/topoline/model.py` · `src/topoline/maxhost.py` · `src/topoline/maya.py`
- **文档联动**　[功能说明](点线工具.md) · [验收记录](../../测试与发布.md)
