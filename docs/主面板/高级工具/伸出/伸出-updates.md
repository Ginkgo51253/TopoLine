# 伸出 更新记录

## 2026-12-21

- **变更**　伸出命中已有区域点/边时，`confirm_join` 改为「确认衔接 (Y) / 保持分开 (C)」二态（保持分开不再放弃整次伸出，而是适当回退终点保留独立新点，避免与目标边重叠报错）；命中独立引导点或落入视口 9 px（含同侧薄壳及世界距离限制）时新增绿色高亮与合并确认提示。
- **原因 / 触发**　统一靠近顶点时的合并提示策略。
- **涉及源码**　[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[src/topoline/labels.py](../../../../src/topoline/labels.py)、[tests/ui_check.py](../../../../tests/ui_check.py)、[tests/exercises.py](../../../../tests/exercises.py)
- **文档联动**　[伸出](伸出.md) · [高级工具索引](../高级工具.md)

- **变更**　拆出端点、参考组、转角与衔接。
- **原因 / 触发**　区分延长引导线和复制面带。
- **涉及源码**　[src/topoline/advanced.py](../../../../src/topoline/advanced.py)、[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[tests/test_advanced.py](../../../../tests/test_advanced.py)
- **文档联动**　[伸出](伸出.md) · [高级工具索引](../高级工具.md)
