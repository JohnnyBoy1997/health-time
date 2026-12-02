# Health Time（十二时辰精力岛）

一个浮在桌面上的圆形小岛，显示当前时辰、当令经络、精力值和该时段的执行建议。

按十二时辰与现代生物钟的对应关系，提示什么时候该深度工作、什么时候该休息。

![十二时辰预览](macos/build/preview_all.png)

## 功能

| 操作 | 效果 |
|------|------|
| 悬停 | 左侧弹出详情面板（状态、建议、下一时段、六字诀按钮） |
| 拖动 | 移动小岛 |
| 双击 | 展开/收起详情面板 |
| 右键 | 打开菜单 |
| ESC | 关闭弹出的面板 |

菜单：节律总览 · 三大精力法则 · 20-20-20 提醒 · 悬停显示详情 · 始终置顶 · 开机自启 · 退出

## 两个平台

同一个应用，两套实现。渲染逻辑完全一致，只有窗口层不同。

### Windows

`health_time.py` — tkinter + Pillow + numpy，用 Win32 分层窗口做透明。

```powershell
# 直接跑
python health_time.py

# 打包 exe
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name HealthTime --icon health_time_icon.ico --manifest app.manifest `
  --hidden-import PIL._tkinter_finder --collect-submodules numpy health_time.py

# 打包安装程序（需要 Inno Setup 6）
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" health_time.iss
```

产物：

```
HealthTime.exe                    便携版，双击即用
installer/HealthTime-Setup-1.0.0.exe   安装包（中文向导，含卸载）
```

### macOS

`macos/health_time_mac.py` — 同样的渲染，窗口层换成 macOS 原生方式。

```bash
cd macos
chmod +x build_mac.sh
./build_mac.sh
```

产物：

```
dist/Health Time.app                 可直接运行
dist/HealthTime-1.0.0.dmg            分发给别人用
```

详见 [macos/README.md](macos/README.md)。

## 自动构建 macOS 版

`.github/workflows/build-macos.yml` 会在 GitHub 的 macOS 机器上自动打包，
不需要本地有 Mac。推送到仓库后，去 Actions 页面下载 Artifacts 即可。

也可以手动触发：Actions → Build macOS app → Run workflow。

## 技术要点

渲染用**距离场 + 角度场 + 解析式边缘 alpha**，不是高斯模糊：

- 距离场归一化到逻辑单位，半径直接和 `R` 比较
- 边缘 `alpha = clamp(edge_r + 0.5 - dist, 0, 1)`，1 像素过渡，天然抗锯齿
- 形状在 4× 超采样画布上绘制，再 LANCZOS 降采样
- 角度用对称写法 `abs((ang - centre + 180) % 360 - 180) <= half`，
  避免只覆盖一侧导致扇区偏移

窗口层：

| | Windows | macOS |
|---|---|---|
| 透明背景 | `WS_EX_LAYERED` + `UpdateLayeredWindow` | `wm_attributes("-transparent")` |
| DPI | `GetDeviceCaps(LOGPIXELSX)` | Tk `scaling × 96/72` |
| 中文字体 | 微软雅黑 | 苹方 `PingFang.ttc` |
| 右键 | `Button-3` | `Button-2` / `Control+点击` |
| 开机自启 | 注册表 `Run` 键 | LaunchAgent plist |
| 安装包 | Inno Setup `.exe` | `.dmg` |

## 数据来源

十二时辰与经络当令、精力曲线、执行建议，依据《十二时辰与现代生物钟精力管理指南》。

## 许可

MIT
