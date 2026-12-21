# 焊接工具 更新记录

## 2026-12-21

- **变更**　主面板新增「清空」按钮（清空 A/B 两组并保持焊接模式），`GroupDialog` 新增「清空本组」按钮；`W` 快捷键和状态栏加粗放开支持 2 组互不相连的简单多段边链/闭合环（`two_edge_chains`）。
- **涉及源码**　[src/topoline/editing.py](../../../../src/topoline/editing.py)、[src/topoline/controls.py](../../../../src/topoline/controls.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[src/topoline/labels.py](../../../../src/topoline/labels.py)、[tests/test_joins.py](../../../../tests/test_joins.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[焊接工具](焊接工具.md)

- **变更**　报错时不再将 A/B 整组染粉，保留蓝 A / 白 B 分组色并仅在 A/B 中点间叠加粉色警示虚线；选区变动时立即清空 `op.error`；确认焊接后一律退出焊接模式，回到普通点线编辑以便直接拖动焊点；拖动被拒绝时在控制台与视口粉色提示原因。
- **涉及源码**　[src/topoline/editing.py](../../../../src/topoline/editing.py)、[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[tests/ui_check.py](../../../../tests/ui_check.py)、[tests/jade_tasks.py](../../../../tests/jade_tasks.py)
- **文档联动**　[焊接工具](焊接工具.md)

- **变更**　优化焊接预览分层：`joins.Result` 增加只读 `destinations`；视口中保留原位置蓝 A / 白 B 组、黄色配对虚线、绿色 `CLOSE` 最终融合落点（随居中/保留 A/B 实时移动）、橙色 `RING_ANCHOR` 首对方向高亮（≥2 对时），以及计算失败（超距/错配等）时的粉色 `PINK` 选区高亮。
- **涉及源码**　[src/topoline/joins.py](../../../../src/topoline/joins.py)、[src/topoline/editing.py](../../../../src/topoline/editing.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[焊接工具](焊接工具.md)

- **变更**　补齐单边禁用、已共用角点、散点与等段边的配对方式。
- **原因 / 触发**　对应 [E18](../../Errors.md) 的单边误配回归。
- **涉及源码**　[src/topoline/joins.py](../../../../src/topoline/joins.py)、[src/topoline/editing.py](../../../../src/topoline/editing.py)、[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[tests/test_joins.py](../../../../tests/test_joins.py)
- **文档联动**　[焊接工具](焊接工具.md) · [高级工具索引](../高级工具.md)
