# 笔刷轮盘 更新记录

## 2026-12-21

- **变更**　`v1.3.0`：提取 `WHEEL_INNER = 45` 同时用于 `Wheel.track` 与 `Wheel.paintEvent`，统一保持范围与可见中心圆（修复 [E21](../../Errors.md)）。边缘避让平移窗口时仍以按键位置 `origin` 为原点防止原地松键误触。
- **涉及源码**　[src/topoline/controls.py](../../../../src/topoline/controls.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[笔刷轮盘](笔刷轮盘.md) · [Errors.md](../../Errors.md)

- **变更**　登记五向映射、实际触发半径及屏幕边缘表现。
- **原因 / 触发**　标明 [E21](../../Errors.md) 的复查位置。
- **涉及源码**　[src/topoline/controls.py](../../../../src/topoline/controls.py)、[src/topoline/panel.py](../../../../src/topoline/panel.py)、[src/topoline/qt.py](../../../../src/topoline/qt.py)、[tests/ui_check.py](../../../../tests/ui_check.py)
- **文档联动**　[笔刷轮盘](笔刷轮盘.md) · [UX系统索引](../README.md)
