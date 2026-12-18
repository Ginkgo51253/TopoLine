# 快捷键更新记录

> 记录主面板中本功能的变更与验证。

## 2026-12-18

- **变更**　补充悬停、拖动整组、右键取消、区域选取及插点接线的中英文提示。
- **验证**　通过 `tests/workflow.py` 回放两端视口事件，用 `tests/ui_check.py` 核对取消和语言切换。

- **变更**　只读表随面板语言切换。编辑期间优先处理插件声明的视口键。
- **原因**　落实需求基线和当日补充的撤销、重做要求。
- **涉及源码**　`src/topoline/qt.py` · `src/topoline/labels.py` · `src/topoline/panel.py` · `src/topoline/maxhost.py` · `src/topoline/maya.py`
- **文档联动**　[功能说明](快捷键.md) · [验收记录](../../测试与发布.md)
