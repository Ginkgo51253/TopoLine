# 拓扑工具 · TopoLine

在单个静态多边形表面画引导线，闭合后预览四边面，最后把可见区域生成一个独立模型。原模型的顶点、变换和修改器保持不变。

## 开始使用

| 宿主 | 将离线包里的文件拖入建模视口 | 另一种打开方式 |
| --- | --- | --- |
| 3ds Max | `TopoLine_Max.ms` | 脚本 → 运行脚本 |
| Maya | `TopoLine_Maya.py` | 在 Python 脚本编辑器中运行整个文件 |

从源码使用时，先在仓库根目录用 Python 3 运行 `python build.py`。脚本和 ZIP 位于 `交付物/`。每个宿主只需对应的单个脚本。等待主界面就绪后运行，再次运行会唤起同一面板。

1. 选择一个可编辑的多边形对象。Max 支持 Editable Poly 或 Editable Mesh，Maya 需要无输入历史的 polygon mesh。若对象带修改器或历史，请先制作独立副本，在副本上处理。
2. 点 **开始编辑** 自动加载当前选择。沿同一块表面依次点四个角，再点回起点。矩形按比例分配网格，正方形默认得到 8 × 8 面。用「段数均匀」固定两个方向的分段。
3. 在 **点线工具** 中点已有顶点起笔，画出相邻区域的外沿，落到另一个已有顶点或边上。新线和原有引导线围成一圈就自动铺面。按住 Shift 左拖可松弛网格。
4. 在 **区域工具** 中选行，双击名称改名。显隐控制预览和生成，锁定保护已完成的区域。合并时按住 Ctrl 选中相邻行。镜像以模型包围盒中心为基准，选择世界轴。重算会覆盖所选区域手工松弛的结果。
5. 点 **生成模型**。所有可见区域合成一个独立的 `TopoMesh` 对象，包含各区域的四边面。隐藏区不生成。分区保持独立，若需要一块连续网格可先合并共边区域。

## 沿现有区域继续画

假设已有四边形 A–B–C–D。在 B 上点一下，向外点出 E 和 F，再点 C。工具会借用 B–C，直接铺出 B–E–F–C。到 C 就收笔。两个独立区域之间只接一条线时保留这条线，再连另一侧围成一圈后铺面。

黄色线跟随鼠标，靠近旧点时点会放大，靠近边时整条边和插点位置会亮起。浅绿线表示存在可借用的边界，粉色提示交叉或 Alt 删除目标。若闭合失败，请看控制台提示。可以用 Backspace 退一步调整。

## 常用操作

| 操作 | 方法 |
| --- | --- |
| 插点与接线 | 单击或双击引导边，在高亮处插点。空手点击边后可从新点继续画。已有画线起点时再点另一条边，会插点并接线 |
| 移动点线 | 拖动已有点或整条边。拖动选中的点线时整组选中项跟随。松开提交，拖动中右键取消 |
| 松弛 | 按住 Shift 移动鼠标查看范围，按住左键刷过网格。共享边上的点保持原位 |
| 收笔 | Enter 或右键。三个及以上的点闭合成区，更短的链保留为引导点线 |
| 退一点 / 放弃 | Backspace 退一点。Esc 放弃未收笔的链并退出编辑 |
| 选择和删除 | Ctrl 单击点线或从空白处拖框。Delete 删除所选点线。Alt 单击删除一个点，只有两条邻边时自动接合 |
| 选择区域 | 在区域页点边界或内部，或直接选列表行。删除区域后保留引导线 |
| 切换页签 | 编辑时按 Ctrl+Tab |
| 撤销 / 重做 | 标题行按钮，或在编辑视口按 Ctrl+Z、Ctrl+Y / Ctrl+Shift+Z |

## 撤销和恢复

一次拖动或一笔松弛记为一步。最后一次单击触发的插点、接线和铺面一起撤销，回到落笔前的线。悬停和右键取消拖动不占历史。撤销后进行了新编辑，原来的重做分支会清空。插件保留最近至多 100 步，重载大模型或高密度区域时会提前淘汰较早的记录。切换语言和页签不占用编辑历史。

退出编辑会清掉视口预览，保留面板中的草图和历史。此时视口按键回到宿主，插件操作仍可用标题行按钮撤销。若只想回到加载前，可撤销加载或关闭面板。关闭面板会丢弃草图与插件历史，已生成的对象仍在场景中，可手动删除。

编辑使用加载时的表面数据。改变原模型、动画帧或场景前请先退出，再重新加载。生成后若又通过宿主改动了对象或历史，插件会在无法安全回退时提示。此时请在宿主检查生成物。建议在场景副本中操作。

## 实测环境

| 宿主 | 已实测 | 待验证 |
| --- | --- | --- |
| 3ds Max | Windows，2020，Python 2.7，PySide2，Nitrous | 其他版本，包括 Python 3 与 PySide6 组合 |
| Maya | Windows，2020，Python 2.7，PySide2，Viewport 2.0 | 其他版本，包括 Python 3 与 PySide6 组合 |

核心算法另在 Python 3.9 运行。宿主界面测试使用空场景中的立方体及 JadeToad 局部，未覆盖百万面资产、跨屏缩放和多小时连续作业。仓库内的 `docs/测试与发布.md` 记录测试方法和结果。

## English quick start

Drag the Max or Maya script into its viewport. Select one editable mesh without modifiers or incoming construction history. Switch to English and click **Start editing**. Click the surface to draw a boundary. Click the first point or press Enter to close it.

Start on an existing point and finish on another point or edge. A new loop fills immediately. Click an edge to insert a point at the highlighted position. Drag a point, edge or selection to move it. Right-click during a drag to cancel. Shift-drag to relax the preview. Use **Regions** to select, hide, lock, mirror, merge or rebuild patches.

**Generate mesh** creates a separate object from all visible quads. Undo with Ctrl+Z and redo with Ctrl+Y or Ctrl+Shift+Z in the editing viewport. The title buttons also work after exiting edit mode. Closing the panel clears the sketch and its history. Delete the generated object manually if needed. The source mesh stays intact.
