# Health Time — macOS 版

一个浮在桌面上的圆形小岛，显示当前时辰、当令经络、精力值和该时段的执行建议。
按十二时辰与现代生物钟的对应关系来提示什么时候该深度工作、什么时候该休息。

![十二时辰预览](build/preview_all.png)

## 在 Mac 上打包

```bash
cd macos
chmod +x build_mac.sh
./build_mac.sh
```

产物：

```
dist/Health Time.app          可直接运行
dist/HealthTime-1.0.0.dmg     分发给别人用这个
```

只想要 `.app` 不要 `.dmg`：

```bash
./build_mac.sh app
```

脚本会自己建虚拟环境装依赖，不碰系统 Python。

## 直接跑源码（不打包）

```bash
cd macos
python3 -m pip install pillow numpy
python3 health_time_mac.py
```

## 装到「应用程序」

```bash
open dist/HealthTime-1.0.0.dmg
# 把 Health Time 拖进 Applications
```

首次打开如果提示「无法验证开发者」：

- 右键 App → 打开 → 再点「打开」
- 或命令行解除隔离：`xattr -dr com.apple.quarantine "/Applications/Health Time.app"`

## 功能

| 操作 | 效果 |
|------|------|
| 悬停 | 左侧弹出详情面板（状态、建议、下一时段、六字诀按钮） |
| 拖动 | 移动小岛 |
| 双击 | 展开/收起详情面板 |
| 右键 / Control+点击 | 打开菜单 |
| ESC | 关闭弹出的面板 |

菜单项：

- 节律总览 — 24 小时精力曲线
- 三大精力法则 — 咖啡因延迟、20-20-20、滋养型休息
- 20-20-20 提醒开关
- 悬停显示详情开关
- 始终置顶开关
- 开机自启开关（写入 `~/Library/LaunchAgents/com.healthtime.island.plist`）
- 退出

## 与 Windows 版的差异

渲染部分（距离场、角度场、解析式边缘 alpha、4x 超采样）两边**完全一致**，
都是纯 Pillow + numpy，与平台无关。

只有窗口层不同：

| | Windows | macOS |
|---|---|---|
| 透明背景 | `WS_EX_LAYERED` + `UpdateLayeredWindow` | `wm_attributes("-transparent")` + `systemTransparent` 底色 |
| DPI | `GetDeviceCaps(LOGPIXELSX)` | Tk `scaling` × 96/72 |
| 中文字体 | 微软雅黑 `msyh.ttc` | 苹方 `PingFang.ttc` |
| 右键 | `Button-3` | `Button-2` / `Control+Button-1` |
| 开机自启 | 注册表 `Run` 键 | LaunchAgent plist |

## 预览与自检

在任意平台上都能生成预览图（不需要 Mac）：

```bash
python preview.py          # 十二时辰全部
python preview.py 申时 88  # 单个
```

产物在 `build/`。这个脚本同时会校验时辰判定和精力配色。

## 文件说明

```
macos/
├── health_time_mac.py              主程序
├── build_mac.sh                    打包脚本（.app + .dmg）
├── preview.py                      预览图生成 + 自检
├── icon.png                        图标源文件 (1024x1024)
├── health_time_windows_reference.py  原 Windows 版，仅供对照
└── build/                          打包和预览的产物
```

## 系统要求

- macOS 11 (Big Sur) 或更高
- 打包时：Python 3.9+
- 运行时：无依赖，PyInstaller 已把所有东西打进去
