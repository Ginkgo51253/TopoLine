# 点线面渲染表现 更新记录

## 2026-12-21

- **变更**　`v1.3.0`：新增 `Mark` / `style` 解耦点半径与线宽；可建点准心常态 `4 px`、吸附 `7 px`（有选区时隐藏），重复/无效连线降为 `4 px`；Ctrl 悬停隐藏建点/吸附点，点 `7 px`、边 `3 px` 加粗白线且无点，焊接/边连接/伸出/边缘复制屏蔽黄色面高亮；静止鼠标轮询 `Ctrl`/`Shift`/`Alt` 实时刷新；顶点笔刷未吸附 `4 px`、吸附 `7 px`。
- **涉及源码**　[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[src/topoline/maxhost.py](../../../../src/topoline/maxhost.py)、[src/topoline/maya.py](../../../../src/topoline/maya.py)、[tests/test_interaction.py](../../../../tests/test_interaction.py)
- **文档联动**　[点线面渲染表现](点线面渲染表现.md)

- **v1.1.1**　为减少 Max 视口绘制开销，增加[渲染面开关](点线面渲染表现.md#设置页的渲染面开关)。[预览层](../../../../src/topoline/interaction.py)在创建填色三角形前检查开关。[测试](../../../../tests/test_joins.py)比对点线并检查关闭后跳过贴面采样。

- **变更**　登记点半径、颜色优先级、局部面标记与遮挡差异。
- **原因 / 触发**　将预览规则集中到一处，便于双宿主复查。
- **涉及源码**　[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[src/topoline/editing.py](../../../../src/topoline/editing.py)、[src/topoline/maxhost.py](../../../../src/topoline/maxhost.py)、[src/topoline/maya.py](../../../../src/topoline/maya.py)、[tests/test_interaction.py](../../../../tests/test_interaction.py)
- **文档联动**　[点线面渲染表现](点线面渲染表现.md) · [UX系统索引](../README.md)
