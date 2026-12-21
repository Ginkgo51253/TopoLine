# 边连接 更新记录

## 2026-12-21

- **变更**　主面板新增「清空」按钮、`GroupDialog` 新增「清空本组」按钮；`C` 快捷键和状态栏加粗放开支持 2 组相连多段边链/闭合环（无论段数是否匹配）；`joins.build_strip()` 新增硬折痕保护（`_strip_creases` 复用 `geometry.crease_hits`），跨折痕连接时将对应行顶点锁在硬折痕棱线上并加入 `grid.pinned`。
- **涉及源码**　[src/topoline/joins.py](../../../../src/topoline/joins.py)、[src/topoline/editing.py](../../../../src/topoline/editing.py)、[src/topoline/controls.py](../../../../src/topoline/controls.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[src/topoline/labels.py](../../../../src/topoline/labels.py)、[tests/test_joins.py](../../../../tests/test_joins.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[边连接](边连接.md)

- **变更**　报错时保留蓝 A / 白 B 分组色并仅在 A/B 中点间叠加粉色警示虚线，改选区或清空选区时立即清空 `op.error`，避免触发一次段数不一致后持续残留粉色。
- **涉及源码**　[src/topoline/editing.py](../../../../src/topoline/editing.py)、[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[边连接](边连接.md)

- **变更**　优化边连接预览分层：`joins.Result` 增加只读 `region_key` / `bridge_grid` / `bridge_loop` / `first_pair`；合并预览与独立预览均单独高亮新建桥接面带（`BRIDGE_FILL` 填色 + `YELLOW` 网格线，受「渲染面」开关控制），自适应过渡时用橙色 `RING_ANCHOR` 标出内部 3/5 价奇点，仅在拖拽连接或局部接入时用绿色 `CLOSE` 描出目标段（闭环自动闭合），常规连接用橙色突出首对纵线，失败态用粉色 `PINK` 高亮 A/B 选区。
- **涉及源码**　[src/topoline/joins.py](../../../../src/topoline/joins.py)、[src/topoline/editing.py](../../../../src/topoline/editing.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[边连接](边连接.md)

- **变更**　在「设置」页新增「边长不对齐的自动过渡需要人工确认」复选框（默认勾选，按宿主独立保存）。取消勾选后，边连接与手动接线闭合遇到段数不一致时不再弹出自适应过渡确认窗，直接确认并执行；区域合并确认仍保留。
- **原因 / 触发**　用户要求支持跳过不等段自动过渡的人工确认弹窗。
- **涉及源码**　[src/topoline/panel.py](../../../../src/topoline/panel.py)、[src/topoline/editing.py](../../../../src/topoline/editing.py)、[src/topoline/labels.py](../../../../src/topoline/labels.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[边连接](边连接.md) · [主面板](../../README.md) · [README](../../../../README.md)

- **变更**　增加非对等段数判定表、奇偶限制、最低排数和两阶段确认。平面样例与[验证记录](../../../测试与发布.md#不等段连接样例)一致。
- **原因 / 触发**　说明完整过渡和保留开口各自的结果。
- **涉及源码**　[src/topoline/joins.py](../../../../src/topoline/joins.py)、[src/topoline/transition.py](../../../../src/topoline/transition.py)、[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[src/topoline/editing.py](../../../../src/topoline/editing.py)、[tests/test_transition.py](../../../../tests/test_transition.py)、[tests/test_joins.py](../../../../tests/test_joins.py)
- **文档联动**　[边连接](边连接.md) · [高级工具索引](../高级工具.md)
