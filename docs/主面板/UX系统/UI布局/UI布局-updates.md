# UI布局 更新记录

## 2026-12-21

- **变更**　`v1.3.0`：顶部两行状态栏改为始终常驻显示（新增未加载/未编辑短句提示 `status_no_model`、`status_stopped`）；遍历 7 个页签与高级页 6 个子工具实测后将默认窗口尺寸设为 `336 × 620`（中英文均无滚动条）。
- **涉及源码**　[src/topoline/controls.py](../../../../src/topoline/controls.py)、[src/topoline/labels.py](../../../../src/topoline/labels.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[UI布局](UI布局.md)

- **变更**　状态栏改用 `Q.RichText`：第一行精简为短句基础操作/状态（长度不超过第二行，移除高级快捷键混排）；第二行按当前选区和激活工具动态加粗可用的高级工具（`#ffd966` 加粗 vs `#b89b4a` 普通金色；`E/D/W/C` 按可用条件，`R` 在套环会话中加粗）。
- **涉及源码**　[src/topoline/controls.py](../../../../src/topoline/controls.py)、[src/topoline/labels.py](../../../../src/topoline/labels.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[UI布局](UI布局.md)

- **变更**　Tab 上方状态栏改为金色文字（`#f2c94c`）并固定为两行最小高度；第一行保留当前操作实时信息，第二行固定显示高级工具快捷键（`E 伸出 · D 边缘复制 · R 套环 · W 焊接 · C 边连接`）；`fit_page()` 编辑态高度补偿从 `40` 调为 `56`（自动调整阈值 `514 → 550`），语言切换同步刷新状态栏。
- **涉及源码**　[src/topoline/controls.py](../../../../src/topoline/controls.py)、[src/topoline/labels.py](../../../../src/topoline/labels.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[UI布局](UI布局.md)

- **v1.1.1**　「导出」右侧新增「设置」，只放「渲染面」。页签栏按中英文标题调整最小宽度。见[面板](../../../../src/topoline/panel.py)、[文案](../../../../src/topoline/labels.py)及[界面测试](../../../../tests/ui_check.py)。

- **变更**　中英文窗口标题显示 v1.1.0，登记模型状态、页签高度和窗口退出流程。
- **原因 / 触发**　便于确认当前运行版本，保留宿主拖放入口名。
- **涉及源码**　[版本](../../../../src/topoline/__init__.py)、[构建](../../../../build.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[src/topoline/controls.py](../../../../src/topoline/controls.py)、[src/topoline/labels.py](../../../../src/topoline/labels.py)、[src/topoline/maxhost.py](../../../../src/topoline/maxhost.py)、[src/topoline/maya.py](../../../../src/topoline/maya.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[UI布局](UI布局.md) · [UX系统索引](../README.md)
