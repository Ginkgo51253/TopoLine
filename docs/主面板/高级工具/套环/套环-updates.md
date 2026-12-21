# 套环 更新记录

## 2026-12-21（重算保留套环周向段数）

- **变更**　在 `paving.plan()` 中新增 `_ring_circumference_edges()`，对封闭多段环带区域（2 个边界环、全 4 边分块、外边界环 `rims` 均为 1 段）按对边传递收集全部周向横圈边并在重算时固定为 1 段，仅重铺纵向排数（如 12 × 4 重算保持 48 面而非 192 面，改为 6 排变为 72 面）。无需修改 `.topoline` v1 存档格式。
- **涉及源码**　[src/topoline/paving.py](../../../../src/topoline/paving.py)、[tests/test_ring_session.py](../../../../tests/test_ring_session.py)
- **文档联动**　[套环](套环.md)

## 2026-12-21（统一区域规则与回填）

- **变更**　按选项 A 统一套环/边缘复制/边连接生成区域的 `Rule` 与区域列表/点线页回填：`Extrusion._build()`、`joins.build_strip()`、`joins.adaptive_strip()` 显式写入实际排数规则 `Rule(rows, True, angle, FIXED_RIM, 0)`（不再默认落回 `自动 8`）；多段排数不同时「铺设」列显示「混合」；`commit_ring()` 生成并选中区域后调用 `load_region_params(key)` 同步回填点线页参数；保留原有纵向与中间套环引导边结构。
- **涉及源码**　[src/topoline/advanced.py](../../../../src/topoline/advanced.py)、[src/topoline/joins.py](../../../../src/topoline/joins.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[tests/test_ring_session.py](../../../../tests/test_ring_session.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[套环](套环.md)

## 2026-12-21（连续套环会话与 R 快捷键）

- **变更**　取消放置首环后自动切换到边缘复制，新增 `RingSession` 连续套环会话：编辑态按 **`R`** 进入/完成套环；放置首环后左拖直接伸出边缘，再单击放置下一环并按面板「拖出排数」（与边缘复制共享 `params[21]`，默认 1）自动连接；`Backspace` / `Ctrl+Z` 会话内回退；右键 / `Esc` / `Enter` / 再按 `R` / 「完成套环」统一放弃未确认预览、保留已确认套环并合并为单个区域（保留中间套环引导边为 `seams`）。隐藏旧的 `auto_copy` 勾选框，保持 `.topoline` v1 向后兼容。
- **原因 / 触发**　改善建模人员连续放环与拉面的操作习惯。
- **涉及源码**　[src/topoline/advanced.py](../../../../src/topoline/advanced.py)、[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[src/topoline/controls.py](../../../../src/topoline/controls.py)、[src/topoline/qt.py](../../../../src/topoline/qt.py)、[src/topoline/labels.py](../../../../src/topoline/labels.py)、[tests/test_ring_session.py](../../../../tests/test_ring_session.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[套环](套环.md) · [快捷键](../../UX系统/快捷键/快捷键.md)

## 2026-12-21

- **变更**　登记六种搜索方式、跟随条件、试切失败和镜像检测示例。
- **原因 / 触发**　区分截面方向、环的起点与复制轴。
- **涉及源码**　[src/topoline/sections.py](../../../../src/topoline/sections.py)、[src/topoline/advanced.py](../../../../src/topoline/advanced.py)、[src/topoline/interaction.py](../../../../src/topoline/interaction.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[tests/test_advanced.py](../../../../tests/test_advanced.py)、[tests/test_ring_mirror.py](../../../../tests/test_ring_mirror.py)、[tests/test_axis_snap.py](../../../../tests/test_axis_snap.py)
- **文档联动**　[套环](套环.md) · [高级工具索引](../高级工具.md)
