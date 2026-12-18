# 点线工具更新记录

> 记录主面板中本功能的变更与验证。

## 2026-12-18

- **变更**　贴面预览、边上精确插点、多选拖动、借旧边闭合与交叉检查。新增 `src/topoline/network.py` 和 `tests/test_network.py`。见 [Errors E5](../Errors.md)。
- **验证**　双宿主回放点到边、边到边和玉蟾相邻区域。核心用例覆盖跨区补缺口、借多条边、共享点移动与投影缓存。

- **修复**　同一松弛采样点覆盖的多个区域一起更新。见 [Errors E4](../Errors.md) 和 `tests/test_model.py`。

- **变更**　在加载的单个表面上绘制边界，闭合后生成四边面。
- **原因**　落实需求基线和当日补充的撤销、重做要求。
- **涉及源码**　`src/topoline/geometry.py` · `src/topoline/interaction.py` · `src/topoline/model.py` · `src/topoline/maxhost.py` · `src/topoline/maya.py`
- **文档联动**　[功能说明](点线工具.md) · [验收记录](../../测试与发布.md)
