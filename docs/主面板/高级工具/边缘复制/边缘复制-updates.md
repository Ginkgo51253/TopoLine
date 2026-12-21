# 边缘复制 更新记录

## 2026-12-21

- **变更**　边缘复制新增靠近已有引导点检测（9 px 视口像素 + 同侧薄壳法向 + 相对拖出偏移的世界距离阈值）；预览期绿色高亮目标点，松手时单点走 `confirm_weld`、多点走批量框 `confirm_weld_batch`（「全部合并 (Y) / 保持分开 (C)」）。`Extrusion.build(..., snaps=...)` 直接复用目标点 ID 并平滑调整末排网格位置，保持原排数与单步撤销，且 `last_extrude` 记录 `snaps` 供随后修改排数沿用。
- **原因 / 触发**　统一伸出、边缘复制、多点及整边拖动的靠近合并提示。
- **涉及源码**　[src/topoline/advanced.py](../../../../src/topoline/advanced.py)、[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[src/topoline/labels.py](../../../../src/topoline/labels.py)、[tests/test_advanced.py](../../../../tests/test_advanced.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[边缘复制](边缘复制.md) · [高级工具索引](../高级工具.md)

- **变更**　登记 D 连续复制、自动选轴及最后有效预览的边界。
- **原因 / 触发**　纠正旧说明中的 Shift 续拖键。
- **涉及源码**　[src/topoline/advanced.py](../../../../src/topoline/advanced.py)、[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[src/topoline/sections.py](../../../../src/topoline/sections.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[tests/test_axis_snap.py](../../../../tests/test_axis_snap.py)
- **文档联动**　[边缘复制](边缘复制.md) · [高级工具索引](../高级工具.md)
