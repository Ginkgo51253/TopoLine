# 快捷键更新记录

> 记录主面板中本功能的变更与验证。

## 2026-12-21

- **变更**　`v1.3.0`：同步 `Ctrl+左键双击` 规则为回填并仅重算最新选中区域；更新 `C` / `W` 说明兼容边链与线段；更新 `B` 轮盘保持半径为 `45 px`；替换交付物功能按键表为 `TopoLine_v1.3.0_功能按键表.xlsx`。
- **涉及源码**　`src/topoline/qt.py`、`src/topoline/controls.py`、`src/topoline/panel.py`
- **文档联动**　[快捷键](快捷键.md) · [TopoLine_v1.3.0_功能按键表.xlsx](../../../../交付物/TopoLine_v1.3.0_功能按键表.xlsx)

- **变更**　新增 `R` 快捷键进入/完成套环会话；套环会话中右键 / `Esc` / `Enter` 语义统一为放弃当前未确认预览、保留已确认套环并退出构区，`Backspace` / `Ctrl+Z` 回退会话内一节。
- **涉及源码**　`src/topoline/qt.py`、`src/topoline/controls.py`、`src/topoline/panel.py`、`src/topoline/interaction.py`、`src/topoline/labels.py`
- **文档联动**　[快捷键](快捷键.md) · [套环](../../高级工具/套环/套环.md)

- **v1.1.1**　Ctrl+Tab 循环包含「设置」。[视口回放](../../../../tests/exercises.py)从导出页经设置页返回点线页，检查未收笔的草图。

- **变更**　收录编辑状态优先级及右键和 Esc 的不同结果。Max 视口回放分开检查第二次落点和 Backspace 退点。
- **原因 / 触发**　将旧快捷键记录归入 UX 系统。
- **涉及源码**　[视口回放](../../../../tests/workflow.py)、`src/topoline/controls.py`、`src/topoline/panel.py`、`src/topoline/interaction.py`
- **文档联动**　[快捷键](快捷键.md)

## 2026-12-18

- 空闲时单击选点线，双击表面或顶点起线，双击引导边插点。F、Shift 和专用工具保持原操作。

- 增加 F、E、D、B、Shift+数字键与状态提示。插件确认框按 Y 确认、C 取消，长按不得穿过连续弹窗。

- **Max 停笔**　Esc 按下时暂停悬停、笔刷和视口检查，松开后在 Qt 事件循环中收笔。退出编辑时取消等待中的请求。见 [E15](../../Errors.md)。
- **验证**　`tests/workflow.py` 的 `open_stroke_escape` 检查长按、重复消息、漏发抬键、面板焦点和拖动取消。

- **变更**　点线页按 Ctrl 单击切换选择，按住 Ctrl 从已选点线左拖可整组移动。空白处仍可拖框。
- **验证**　`tests/exercises.py` 回放 Ctrl+A 后按住 Ctrl 从边起拖、点线混选后从端点起拖和撤销重做。

- **变更**　高级页加入六页循环，Shift 左拖供伸出和边缘复制使用，手动套环用普通左拖。
- **验证**　双宿主回放检查 Ctrl+Tab、Shift 左拖、单击和手动拖动放环。

- **变更**　列表右键弹出批量操作菜单。列表和区域视口的 Delete 先确认删除，点线页仍可直接删点。
- **验证**　`tests/exercises.py` 检查两处 Delete 和 Esc 取消后选择与历史保持不变。

- **变更**　Ctrl+Tab 循环四个页签，点选后按 Delete 删除，右键结束单点预览保留选择。
- **验证**　`tests/exercises.py` 在两个宿主回放按键、右键和删除后的撤销。

- **变更**　点线页新增 Ctrl+A，Alt 提示改为描边短横线。区域页支持 Ctrl 点选和 Delete 删区留线。
- **验证**　`tests/ui_check.py` 检查切页、全选撤销和背面框选。`tests/exercises.py` 检查双宿主视口高亮及背面框选。

- **变更**　Esc 停笔不补点，拖动时取消操作，均保持编辑。Alt 显示减号和删除目标，可删除点或边。
- **验证**　`tests/test_interaction.py`、`tests/ui_check.py` 与 `tests/exercises.py` 分别核对拾取、提示、停笔及撤销。

- **变更**　补充悬停、拖动整组、右键取消、区域选取及插点接线的中英文提示。
- **验证**　通过 `tests/workflow.py` 回放两端视口事件，用 `tests/ui_check.py` 核对取消和语言切换。

- **变更**　只读表随面板语言切换。编辑期间优先处理插件声明的视口键。
- **原因**　落实需求基线和当日补充的撤销、重做要求。
- **涉及源码**　`src/topoline/qt.py` · `src/topoline/labels.py` · `src/topoline/panel.py` · `src/topoline/maxhost.py` · `src/topoline/maya.py`
- **文档联动**　[功能说明](快捷键.md) · [验收记录](../../../测试与发布.md)
