# -*- coding: utf-8 -*-
"""
Health Time —— 十二时辰生物钟精力管理桌面悬浮岛
基于《十二时辰与现代生物钟精力管理指南》

v3 变更：
- 移除悬浮动画
- 图标缩小（逻辑 224px），去掉精力环外的多余光圈
- Pillow 4x 超采样渲染 + Windows DPI 感知，彻底消除锯齿与模糊
- 节律总览 / 三大法则窗口固定在图标正下方居中弹出
"""
import ctypes
import math
import os
import sys
import time
import threading
import tkinter as tk
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont, ImageTk

# ---------------------------------------------------------------------------
# DPI 感知：必须在创建任何 Tk 窗口之前设置，否则 Windows 会拉伸位图导致模糊
# ---------------------------------------------------------------------------

def _enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # PER_MONITOR_AWARE_V2
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _screen_scale():
    """返回当前 DPI 缩放比（96dpi = 1.0）"""
    try:
        hdc = ctypes.windll.user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
        ctypes.windll.user32.ReleaseDC(0, hdc)
        if dpi:
            return max(1.0, min(dpi / 96.0, 4.0))
    except Exception:
        pass
    return 1.0


_enable_dpi_awareness()

class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


# ---------------------------------------------------------------------------
# 尺寸基准（逻辑单位，96dpi 下即像素）
# ---------------------------------------------------------------------------
# 尺寸预算（画布半宽 = BASE/2）：
#   描边外沿 = R + OUTLINE_W
#   羽化过渡带 ≈ 3（blur=1.0 在 SS=4 下的实际宽度）
#   两者之和必须 < BASE/2，否则岛屿外圈会被画布边界裁切，
#   表现为四个正方向的白边、斜方向残留。
BASE = 240          # 岛画布边长（半宽 120，留出余量）
R = 108             # 岛体半径
OUTLINE_W = 4       # 外圈描边向外扩展的宽度
RING_W = 13         # 精力环宽度
SS = 4              # 超采样倍数
MAGENTA = "#010203"  # 透明键色

# 字体
_YAHEI = "C:/Windows/Fonts/msyh.ttc"
_YAHEI_BD = "C:/Windows/Fonts/msyhbd.ttc"
if not os.path.exists(_YAHEI):
    _YAHEI = "C:/Windows/Fonts/simhei.ttf"
if not os.path.exists(_YAHEI_BD):
    _YAHEI_BD = _YAHEI


def _font(size, bold=False):
    path = _YAHEI_BD if bold else _YAHEI
    try:
        return ImageFont.truetype(path, int(size))
    except Exception:
        try:
            return ImageFont.truetype("arial.ttf", int(size))
        except Exception:
            return ImageFont.load_default()


# ---------------------------------------------------------------------------
# 数据（依据文档）
# name: (start_h, end_h, 经络当令, 状态, 精力0-100, 执行策略[])
# ---------------------------------------------------------------------------
SHICHEN = {
    "子时": (23, 1, "胆经当令", "深度睡眠 · 全身造血修复", 25,
             ["硬性底线：23:00 前必须入睡", "夜间清醒可轻念“嘘/嘶”安神"]),
    "丑时": (1, 3, "肝经当令", "肝藏血 · 排毒修复", 20,
             ["保持深度睡眠，勿熬夜透支", "轻念“嘘”字平肝气、解郁"]),
    "寅时": (3, 5, "肺经当令", "肺朝百脉 · 结构修复", 20,
             ["身体修复黄金期，勿中断睡眠", "轻念“嘶”字理肺气、和营"]),
    "卯时": (5, 7, "大肠经当令", "阳气初升 · 排毒唤醒", 55,
             ["起床拉开窗帘，光照 5-10 分钟", "饮 300ml 温开水促肠道排泄", "避免醒后刷高刺激短视频"]),
    "辰时": (7, 9, "胃经当令", "胃气充盈 · 营养需求高峰", 70,
             ["高蛋白+复合碳水早餐（鸡蛋、全麦）", "咖啡因延迟：醒后 90-120 分钟再喝", "规划当日核心 3 大任务"]),
    "巳时": (9, 11, "脾经当令", "黄金认知峰值 · 前额叶巅峰", 95,
             ["深度工作：最难的逻辑/代码/架构/创作", "关闭非紧急通知，90 分钟专注", "微休息：远眺 20 秒+补水"]),
    "午时": (11, 13, "心经当令", "阴阳交替 · 短暂生理低谷", 45,
             ["养心午餐七八分饱，少油少糖", "12:30 左右午休 20-30 分钟（子午觉）", "午睡配合“呵”字诀吐纳"]),
    "未时": (13, 15, "小肠经当令", "分清泌浊 · 稳态维持期", 60,
             ["处理邮件、流程、沟通等低耗任务", "避免久坐，站立办公或肩颈拉伸"]),
    "申时": (15, 17, "膀胱经当令", "第二认知高峰 · 警觉回升", 88,
             ["大量温水/无糖清茶促代谢", "工作收尾、难题二次突破、系统复盘", "15:30 离开屏幕活动 10 分钟"]),
    "酉时": (17, 19, "肾经当令", "藏精封藏 · 能量切换期", 65,
             ["有氧/力量训练切断工作疲劳", "运动后“吹”字诀调肾气", "轻食晚餐：蛋白质+蔬菜"]),
    "戌时": (19, 21, "心包经当令", "喜乐释放 · 神经松弛", 55,
             ["个人充电：技术探索、轻度阅读", "保持愉悦，切忌高压商务事务"]),
    "亥时": (21, 23, "三焦经当令", "百脉通畅 · 睡前修复窗口", 40,
             ["切换暖色低光，减少蓝光抑褪黑素", "“嘻”字诀引导副交感主导", "22:30 停止复杂思考与高刺激视听"]),
}
DZ = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
LIUZI = [("呵", "午时 11-13", "泻心火 · 安神"), ("吹", "酉时 17-19", "调肾气 · 固本"),
         ("嘻", "亥时 21-23", "通三焦 · 助眠"), ("嘘", "丑时 01-03", "平肝气 · 解郁"),
         ("嘶", "寅时 03-05", "理肺气 · 和营")]
PRINCIPLES = [
    ("咖啡因延迟策略", "晨起后等待 90-120 分钟再喝咖啡，避开皮质醇自然峰值，防止下午腺苷崩溃。"),
    ("20-20-20 视觉防护", "每面对屏幕 20 分钟，远眺 20 英尺（约 6 米）外 20 秒，延缓精神衰竭。"),
    ("滋养型休息取代消耗", "工作间隙避免刷短视频，选择散步、拉伸或无焦点思考，让前额叶真正恢复。"),
]


def current_shichen(now=None):
    now = now or datetime.now()
    h = now.hour + now.minute / 60.0
    for n, v in SHICHEN.items():
        s, e = v[0], v[1]
        if (s <= h < e) if s < e else (h >= s or h < e):
            return n, v
    return "子时", SHICHEN["子时"]


def energy_color(v):
    if v >= 85:
        return (58, 180, 95)
    if v >= 65:
        return (70, 170, 220)
    if v >= 45:
        return (230, 180, 60)
    return (220, 90, 90)


# ---------------------------------------------------------------------------
class Island:
    def __init__(self):
        self.scale = _screen_scale()
        self.target = int(round(BASE * self.scale))    # 目标物理像素边长
        self.size = self.target                        # 校准后的实际物理边长
        self.u = self.size / float(BASE)

        self.root = tk.Tk()
        self.root.title("Health Time")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        # 首帧渲染完成前，先把窗口挪到屏幕外，避免以空白内容(黑屏)闪现。
        # 用"移出屏幕"而不是 hide/withdraw：
        #   - withdraw 会让窗口失去映射状态，Tk 不再应用 resize，尺寸校准会失准；
        #   - SW_HIDE 同样会影响 Tk 的布局处理；
        #   - 移到屏幕外则窗口始终保持正常布局，只是用户看不到。
        self._offscreen_x = -4000
        self._offscreen_y = -4000
        try:
            self.root.geometry("+%d+%d" % (self._offscreen_x, self._offscreen_y))
        except tk.TclError:
            pass
        # 逐像素 Alpha 分层窗口：边缘平滑无锯齿。
        # 关键：只用 WS_EX_LAYERED + UpdateLayeredWindow 绘制，
        # 绝不能同时设 transparentcolor / SetLayeredWindowAttributes，
        # 两者与 UpdateLayeredWindow 互斥，会把整窗变全透明。
        self._layered = False
        try:
            self.root.update()
            hwnd = self._hwnd(self.root)
            if hwnd:
                GWL_EXSTYLE = -20
                WS_EX_LAYERED = 0x00080000
                ex = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                ctypes.windll.user32.SetWindowLongW(
                    hwnd, GWL_EXSTYLE, ex | WS_EX_LAYERED)
                self._layered = True
        except Exception:
            self._layered = False

        self.cv = tk.Canvas(self.root, width=self.size, height=self.size,
                            bg=MAGENTA, bd=0, highlightthickness=0,
                            insertwidth=0)
        self.cv.pack()

        self._img_ref = None
        self._last_img = None
        self._drag = None
        self._panel = None
        self._panel_hover = False
        self._close_timer = None
        self._cur_name = None
        self._rest_on = True
        self._last_rest = time.time()
        self._last_minute = -1
        self.base_x = self.base_y = 0
        self._always_top = True                          # 是否始终置顶
        self._hover_detail = True                        # 悬停时是否自动显示详情
        self._autostart = self._read_autostart()         # 是否已设置开机自启
        self._overview_win = None
        self._principles_win_ref = None

        self._calibrate()

        self._bind_events()
        # 先在屏幕外渲染内容（窗口此刻位于屏幕外，不会闪现黑屏），
        # 再移动到最终位置。分层窗口的内容位置依赖窗口坐标，
        # 因此渲染与移动的顺序不能颠倒。
        self._render()
        self._place()
        try:
            self.root.update()
        except tk.TclError:
            pass
        threading.Thread(target=self._clock_loop, daemon=True).start()

    # ---------------- 尺寸标定 ----------------
    def _enable_layered(self):
        """给真实的 toplevel 窗口加 WS_EX_LAYERED，并校验是否生效"""
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        user32 = ctypes.windll.user32
        try:
            self.root.update()
            hwnd = self._hwnd(self.root)
            if not hwnd:
                return False
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_LAYERED)
            self.root.update()
            ex2 = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            return bool(ex2 & WS_EX_LAYERED)
        except Exception:
            return False

    def _hwnd(self, win):
        try:
            h = win.winfo_id()
        except Exception:
            return 0
        if not h:
            return 0
        try:
            cur = h
            for _ in range(8):
                parent = ctypes.windll.user32.GetParent(cur)
                if not parent:
                    break
                cur = parent
            return cur
        except Exception:
            return h

    def _win_rect(self, win):
        h = self._hwnd(win)
        if not h:
            return None
        r = RECT()
        if ctypes.windll.user32.GetWindowRect(h, ctypes.byref(r)):
            return r.left, r.top, r.right - r.left, r.bottom - r.top
        return None

    def _calibrate(self):
        """确定窗口的真实物理像素尺寸。

        在 DPI 感知模式下 Tk 的画布尺寸与 Win32 窗口物理尺寸并非 1:1
        （Tk 会按 DPI 换算），因此这里迭代调整画布请求值，
        让窗口的真实物理尺寸正好等于 target，
        保证"图像像素 = 屏幕物理像素"，渲染出来 1:1 不缩放。
        """
        req = self.target
        for _ in range(8):
            try:
                self.cv.config(width=req, height=req)
            except tk.TclError:
                pass
            self.root.update()
            r = self._win_rect(self.root)
            if r is None:
                break
            actual = r[3]
            if actual <= 0:
                break
            self.size = actual
            if actual == self.target:
                break
            nxt = max(32, int(round(req * self.target / float(actual))))
            if nxt == req:
                break           # 已达极限，避免死循环
            req = nxt
        self.u = self.size / float(BASE)

    # ---------------- 渲染 ----------------
    def _render(self):
        # 以画布真实可用尺寸为准，保证图像与显示 1:1，不缩放不裁切
        self.root.update_idletasks()
        real = self.cv.winfo_width()
        if real > 16:
            self.size = real
            self.u = self.size / float(BASE)

        now = datetime.now()
        name, v = current_shichen(now)
        s, e, mer, state, energy, tips = v
        idx = DZ.index(name[0])

        # 时辰切换：刷新面板
        if name != self._cur_name:
            self._cur_name = name
            if self._panel is not None:
                self._close_panel()
                self._open_panel()

        n = self.size * SS
        u = n / float(BASE)
        cx = cy = n / 2.0

        # === 用 numpy 距离场绘制全部几何元素 ===
        # PIL 的 ellipse(outline=)/arc() 画圆弧时会切段拼接，接缝处角度不连续，
        # 放大后呈现"锯齿/方块/斜切"伪影。这里全部改用数学计算，
        # 得到完全无缝、边缘平滑的圆形与环带。
        #
        # 关键：RGB 层做成**完全不透明**（整幅以描边蓝打底），
        # 这样缩放时不存在"透明/不透明"交界，LANCZOS 不会产生
        # 亮色过冲噪点（那正是白色光晕的来源）；
        # 圆外的可见性完全由后面**解析式计算的 alpha** 决定。
        import numpy as np
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float64)
        dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        ang = (np.degrees(np.arctan2(yy - cy, xx - cx))) % 360.0

        rgb = np.zeros((n, n, 3), dtype=np.uint8)
        rgb[..., 0] = 74          # 描边蓝打底
        rgb[..., 1] = 127
        rgb[..., 2] = 174

        def fill(mask, color):
            rgb[mask, 0] = color[0]
            rgb[mask, 1] = color[1]
            rgb[mask, 2] = color[2]

        # --- 外圈蓝色描边（独立成环，与内部精力环分离）---
        fill(dist <= (R - 1) * u, (13, 33, 55))
        ring_r = R - 8.0                      # 精力环中心半径（内缩，留出间隔）

        # --- 当前时辰高亮扇区 ---
        # PIL 约定：0°=右(E)，角度顺时针递增；90°=下(底)、270°=上(顶)
        # 地支文字用视觉角 90+30i，故子(0)=底、午(6)=顶
        # 第 i 个扇区中心角 = 90 + i*30
        #
        # 注意：判断"距离中心角不超过 half"必须用**对称**的环形距离，
        # 直接写 (ang - center) % 360 <= half 只覆盖单侧，
        # 会导致扇区整体偏移半个扇区(实测偏差 7°)。
        sec_center = 90 + idx * 30
        rel_sec = np.abs((ang - sec_center + 180.0) % 360.0 - 180.0)
        # 高亮色比岛体明显更亮，时辰指示一眼可见
        fill((dist <= (R - 12) * u) & (rel_sec <= 15), (36, 78, 122))

        # --- 地支扇区分界（12 条细弧）---
        # 分界弧以每个地支的**扇区边界**为起点：中心角 - 15°，
        # 弧线向顺时针延伸 30°。同样用对称环形距离判定。
        div_r = (R - 16) * u
        div_half = 0.6 * u
        for i in range(12):
            st = 90 + i * 30 - 15
            rel = np.abs((ang - st + 180.0) % 360.0 - 180.0)
            m = (np.abs(dist - div_r) <= div_half) & (rel <= 15)
            fill(m, (90, 134, 180))

        # --- 精力环：底环 + 进度弧 ---
        half = RING_W * u / 2.0
        band = (np.abs(dist - ring_r * u) <= half)
        fill(band, (27, 53, 80))
        if energy > 0:
            rel = (ang - 270.0) % 360.0          # 从顶部顺时针
            fill(band & (rel <= energy * 3.6), energy_color(energy))

        # 转成 PIL 图像，后续文字用 PIL 绘制（字体渲染质量最佳）
        img = Image.fromarray(rgb, "RGB")
        d = ImageDraw.Draw(img)

        # --- 地支文字 ---
        f_dz = _font(14.5*u, bold=True)
        for i, z in enumerate(DZ):
            a = math.radians(90 + i*30)
            tx = cx + math.cos(a) * (R-36) * u
            ty = cy + math.sin(a) * (R-36) * u
            hot = (i == idx)
            d.text((tx, ty), z, font=f_dz,
                   fill=(255, 255, 255) if hot else (127, 168, 207),
                   anchor="mm")

        # --- 不绘制指针：当前时辰仅靠高亮扇形区指示 ---
        # （时辰针与分针已移除，避免与扇形高亮重复表达）

        # --- 中心文字（字号收小，避免压到外圈地支）---
        d.text((cx, cy - 40*u), name, font=_font(27*u, bold=True),
               fill=(255, 255, 255), anchor="mm")
        d.text((cx, cy - 14*u), "%02d:00-%02d:00" % (s, e % 24),
               font=_font(10.5*u), fill=(143, 180, 216), anchor="mm")
        d.text((cx, cy + 2*u), "%02d:%02d" % (now.hour, now.minute),
               font=_font(13*u, bold=True), fill=(159, 208, 240), anchor="mm")
        d.text((cx, cy + 20*u), mer, font=_font(10.5*u, bold=True),
               fill=(232, 207, 130, 255), anchor="mm")
        d.text((cx, cy + 37*u), "精力 %d%%" % energy, font=_font(10*u),
               fill=(207, 227, 245), anchor="mm")

        # --- 合成最终图像 ---
        # RGB 层完全不透明，用 BOX 缩放（无振铃、无亮色过冲）；
        # 圆外可见性由**解析式 alpha** 决定：按像素中心到圆心的距离
        # 直接算出覆盖度，过渡带仅 1px 宽，既无台阶锯齿，
        # 也不会在浅色桌面上留下淡白晕。
        small = self._compose_analytic(img)
        self._last_img = small
        drawn = self._blit_layered(small) if self._layered else False
        if not drawn:
            # 回退：透明键 + Alpha 加权混合（仅分层窗口不可用时）
            self._layered = False
            self._compose_keyed(small)

        # 20-20-20 提醒
        if self._rest_on and energy >= 45 and time.time() - self._last_rest > 20*60:
            self.toast("20-20-20：远眺 6 米外 20 秒", 4000)
            self._last_rest = time.time()

        self.cv.update_idletasks()

    # ---------------- 解析式抗锯齿边缘（消除锯齿与白边）----------------
    def _compose_analytic(self, rgb_img):
        """用解析式计算 alpha，得到 1px 宽的精确边缘过渡。

        之前的问题出在两处：
        1. 用 LANCZOS 缩放带 Alpha 的 RGBA 图时，锐利边缘会产生振铃
           （过冲到 (198,251,255) 这类亮青色），在白色桌面上就是"白边"；
        2. 高斯羽化会产生 4~5px 宽的渐变带，最外圈像素极淡，叠在
           浅色背景上同样呈现白晕。

        现在：RGB 层做成完全不透明（无透明交界 -> 无振铃），
        alpha 用像素中心到圆心的距离直接解析求得：
            alpha = clamp(edge_r + 0.5 - dist, 0, 1)
        过渡带恰好 1px，无台阶、无亮噪点、无白晕。
        """
        import numpy as np
        size = self.size
        small_rgb = rgb_img.resize((size, size), Image.BOX)

        ys, xs = np.mgrid[0:size, 0:size].astype(np.float64)
        c = size / 2.0
        d2 = np.sqrt((xs - c) ** 2 + (ys - c) ** 2)
        edge_r = (R + OUTLINE_W) * size / float(BASE)
        alpha = np.clip(edge_r + 0.5 - d2, 0.0, 1.0)

        out = small_rgb.convert("RGBA")
        out.putalpha(Image.fromarray((alpha * 255).astype(np.uint8), "L"))
        return out

    # ---------------- 透明键合成（带抗锯齿边缘）----------------
    def _compose_keyed(self, rgba_img):
        """把 RGBA 图合成到透明键背景上。

        Tk 的 -transparentcolor 只能整像素透明/不透明，直接二值化 Alpha 会让
        圆形边缘出现阶梯锯齿。这里对边缘做两级处理：
          1. 完全不透明区域（a >= 246）保留原色；
          2. 半透明边缘（0 < a < 246）按比例与岛体描边色混合，
             得到一圈中间过渡色，视觉上等效于抗锯齿。
        """
        w, h = rgba_img.size
        src = rgba_img.convert("RGBA")
        px = src.load()

        bg = Image.new("RGB", (w, h), (1, 2, 3))
        bp = bg.load()
        # 描边过渡色：取岛体边框那种蓝灰，边缘混合时更自然
        edge = (60, 100, 140)

        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a < 8:
                    continue                      # 完全透明 -> 保持键色
                if a >= 246:
                    bp[x, y] = (r, g, b)          # 完全不透明 -> 原色
                else:
                    # 半透明边缘：与原色按 alpha 混合，结果仍是不透明像素，
                    # 但颜色更接近边缘色，形成柔和过渡带
                    k = a / 255.0
                    mr = int(r * k + edge[0] * (1 - k))
                    mg = int(g * k + edge[1] * (1 - k))
                    mb = int(b * k + edge[2] * (1 - k))
                    # 太暗的边缘像素直接归为背景，避免出现硬黑边
                    if a < 40:
                        continue
                    bp[x, y] = (mr, mg, mb)

        self._img_ref = ImageTk.PhotoImage(bg)
        self.cv.delete("all")
        self.cv.create_image(0, 0, image=self._img_ref, anchor="nw")

    # ---------------- 分层窗口绘制（逐像素 Alpha，边缘平滑）----------------
    def _blit_layered(self, rgba_img):
        """用 UpdateLayeredWindow 把 RGBA 图直接贴到分层窗口。
        保留每个像素的原始 Alpha，圆形与文字边缘因此得到抗锯齿混合。"""
        try:
            import ctypes.wintypes as wt
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32

            hwnd = self._hwnd(self.root)
            if not hwnd:
                return False

            w, h = rgba_img.size
            # UpdateLayeredWindow + AC_SRC_ALPHA 要求的是**预乘 Alpha**
            # (RGB 已乘以 alpha)。若直接传直通 alpha，半透明像素会被系统
            # 当作已预乘解读，颜色计算错误 -> 边缘出现青白色过冲(白边)。
            # 这里用 numpy 做精确预乘，再按 BGRA 顺序交给 DIB。
            import numpy as np
            arr = np.asarray(rgba_img.convert("RGBA"), dtype=np.uint16)
            al = arr[:, :, 3:4]
            premul = arr.copy()
            premul[:, :, :3] = (arr[:, :, :3] * al // 255).astype(np.uint16)
            # Windows DIB 需要 BGRA 字节顺序
            bgra_arr = np.empty((h, w, 4), dtype=np.uint8)
            bgra_arr[:, :, 0] = premul[:, :, 2]     # B
            bgra_arr[:, :, 1] = premul[:, :, 1]     # G
            bgra_arr[:, :, 2] = premul[:, :, 0]     # R
            bgra_arr[:, :, 3] = premul[:, :, 3]     # A
            bgra = bgra_arr.tobytes()

            hdc_screen = user32.GetDC(0)
            hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)

            class BITMAPINFOHEADER(ctypes.Structure):
                _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG),
                            ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                            ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                            ("biSizeImage", wt.DWORD),
                            ("biXPelsPerMeter", wt.LONG),
                            ("biYPelsPerMeter", wt.LONG),
                            ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]

            class BITMAPINFO(ctypes.Structure):
                _fields_ = [("bmiHeader", BITMAPINFOHEADER),
                            ("bmiColors", wt.DWORD * 3)]

            bi = BITMAPINFO()
            bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bi.bmiHeader.biWidth = w
            bi.bmiHeader.biHeight = -h          # 负值 = 自上而下
            bi.bmiHeader.biPlanes = 1
            bi.bmiHeader.biBitCount = 32
            bi.bmiHeader.biCompression = 0      # BI_RGB

            ppv = ctypes.c_void_p()
            hbmp = gdi32.CreateDIBSection(
                hdc_mem, ctypes.byref(bi), 0,
                ctypes.byref(ppv), None, 0)
            if not hbmp:
                gdi32.DeleteDC(hdc_mem)
                user32.ReleaseDC(0, hdc_screen)
                return False

            ctypes.memmove(ppv, bgra, len(bgra))
            old = gdi32.SelectObject(hdc_mem, hbmp)

            class POINT(ctypes.Structure):
                _fields_ = [("x", wt.LONG), ("y", wt.LONG)]

            class SIZE(ctypes.Structure):
                _fields_ = [("cx", wt.LONG), ("cy", wt.LONG)]

            class BLENDFUNCTION(ctypes.Structure):
                _fields_ = [("BlendOp", ctypes.c_ubyte),
                            ("BlendFlags", ctypes.c_ubyte),
                            ("SourceConstantAlpha", ctypes.c_ubyte),
                            ("AlphaFormat", ctypes.c_ubyte)]

            blend = BLENDFUNCTION(0, 0, 255, 1)     # AC_SRC_OVER + AC_SRC_ALPHA
            # 用 Win32 取窗口的物理屏幕坐标。不能用 Tk 的 winfo_rootx()：
            # 窗口处于 withdraw 状态时它返回 0，会把分层内容画到屏幕左上角，
            # 结果窗口本体显示为空白（黑屏常驻）。
            wr = self._win_rect(self.root)
            if wr is None:
                return False
            pos = POINT(wr[0], wr[1])
            size = SIZE(w, h)
            src = POINT(0, 0)

            ok = user32.UpdateLayeredWindow(
                hwnd, hdc_screen, ctypes.byref(pos), ctypes.byref(size),
                hdc_mem, ctypes.byref(src), 0, ctypes.byref(blend), 2)

            gdi32.SelectObject(hdc_mem, old)
            gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(hdc_mem)
            user32.ReleaseDC(0, hdc_screen)
            return bool(ok)
        except Exception:
            return False

    def _clock_loop(self):
        while True:
            time.sleep(5)
            try:
                self.root.after(0, self._maybe_refresh)
            except Exception:
                return

    def _maybe_refresh(self):
        m = datetime.now().minute
        name_now = current_shichen()[0]
        if m != self._last_minute or name_now != self._cur_name:
            self._last_minute = m
            self._render()

    # ---------------- 详情面板（悬停，岛左侧） ----------------
    def _open_panel(self):
        name, v = current_shichen()
        s, e, mer, state, energy, tips = v
        idx = DZ.index(name[0])
        nxt = DZ[(idx+1) % 12] + "时"
        nv = SHICHEN[nxt]

        p = tk.Toplevel(self.root)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.configure(bg="#0d2137")
        self._panel = p
        self._panel_hover = False
        PW = int(268 * self.scale)

        tk.Frame(p, bg="#0d2137", width=PW, height=0).pack()

        head = tk.Frame(p, bg="#0d2137")
        head.pack(fill="x", padx=12, pady=(8, 0))
        tk.Label(head, text="【%s】%s" % (name, mer), bg="#0d2137", fg="#e8cf82",
                 font=("Microsoft YaHei", int(10*self.scale), "bold")).pack(side="left")

        fs = int(8.5 * self.scale)
        tk.Label(p, text=state, bg="#0d2137", fg="#bcd4ec",
                 font=("Microsoft YaHei", fs), justify="left",
                 wraplength=PW - 28).pack(anchor="w", padx=12, pady=(2, 4))
        tk.Label(p, text="— 执行策略 —", bg="#0d2137", fg="#6f9cc9",
                 font=("Microsoft YaHei", int(8*self.scale), "bold")
                 ).pack(anchor="w", padx=12, pady=(3, 2))
        for t in tips:
            tk.Label(p, text="· " + t, bg="#0d2137", fg="#dbe9f7",
                     font=("Microsoft YaHei", fs), justify="left",
                     wraplength=PW - 36).pack(anchor="w", padx=14)
        tk.Label(p, text="下一时段：%s %02d:00 · %s" % (nxt, nv[0], nv[2]),
                 bg="#0d2137", fg="#8fb4d8",
                 font=("Microsoft YaHei", int(8*self.scale)), justify="left",
                 wraplength=PW - 28).pack(anchor="w", padx=12, pady=(5, 2))

        row = tk.Frame(p, bg="#0d2137")
        row.pack(anchor="w", padx=12, pady=(3, 8))
        for w_, t_, eff_ in LIUZI:
            tk.Button(row, text=w_, width=2, bg="#16354f", fg="#ffe9a8", bd=0,
                      activebackground="#22507c",
                      font=("Microsoft YaHei", int(11*self.scale), "bold"),
                      command=lambda ww=w_, tt=t_, ee=eff_:
                          self.toast("%s 字诀  %s\n%s" % (ww, tt, ee), 2600)
                      ).pack(side="left", padx=3, pady=2)

        p.bind("<Enter>", self._panel_enter)
        p.bind("<Leave>", self._panel_leave)
        p.bind("<Escape>", lambda ev: self._close_panel())
        self._reposition_panel()

    def _panel_enter(self, _e=None):
        self._panel_hover = True
        self._cancel_close()

    def _panel_leave(self, _e=None):
        self._panel_hover = False
        self._schedule_close(400)

    def _reposition_panel(self):
        p = self._panel
        if p is None:
            return
        p.update_idletasks()
        pw, ph = p.winfo_reqwidth(), p.winfo_reqheight()
        sw, sh = p.winfo_screenwidth(), p.winfo_screenheight()
        rx, ry = self.root.winfo_x(), self.root.winfo_y()
        x = rx - pw - 10
        if x < 8:
            x = rx + self.size + 10
        x = max(8, min(x, sw - pw - 8))
        y = max(8, min(ry + 30, sh - ph - 8))
        p.geometry("+%d+%d" % (x, y))

    def _close_panel(self):
        self._cancel_close()
        if self._panel is not None:
            try:
                self._panel.destroy()
            except Exception:
                pass
            self._panel = None
        self._panel_hover = False

    def _schedule_close(self, ms=400):
        self._cancel_close()
        self._close_timer = self.root.after(ms, self._close_if_free)

    def _close_if_free(self):
        self._close_timer = None
        if self._panel is not None and not self._panel_hover:
            self._close_panel()

    def _cancel_close(self):
        if self._close_timer is not None:
            try:
                self.root.after_cancel(self._close_timer)
            except Exception:
                pass
            self._close_timer = None

    def _toggle_hover_detail(self):
        """切换：鼠标悬停时是否自动显示详情"""
        self._hover_detail = not self._hover_detail
        if not self._hover_detail:
            # 关闭时若有面板正显示，立即收起
            self._close_panel()
        self.toast("悬停显示详情已%s" % ("开启" if self._hover_detail else "关闭"),
                   1600)

    def _toggle_panel(self, _e=None):
        # 双击始终可手动展开 / 收起，不受悬停开关影响
        if self._panel is not None:
            self._close_panel()
        else:
            self._open_panel()

    # ---------------- 固定居中于图标下方 ----------------
    def _physical_rect(self):
        """取岛屿窗口的物理屏幕坐标与尺寸（DPI 感知下 tk 返回已是物理像素）"""
        self.root.update_idletasks()
        x = self.root.winfo_rootx()
        y = self.root.winfo_rooty()
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        return x, y, w, h

    def _place_below(self, win):
        """兼容旧调用"""
        return self._place_under(win)

    def _win_move(self, win, x, y, w, h):
        """Win32 设置窗口物理位置与尺寸"""
        hnd = self._hwnd(win)
        if not hnd:
            return
        SWP_NOZORDER = 0x0004
        SWP_NOACTIVATE = 0x0010
        ctypes.windll.user32.SetWindowPos(hnd, 0, int(x), int(y),
                                          int(w), int(h),
                                          SWP_NOZORDER | SWP_NOACTIVATE)

    def _place_under(self, win):
        """按窗口自身实际尺寸，放到图标水平中心正下方。
        采用闭环校正：移动后测量真实位置，用偏差迭代，直到精确命中。"""
        win.update()
        cur = self._win_rect(win)
        if cur is None:
            return None
        pw, ph = cur[2], cur[3]

        rect = self._win_rect(self.root)
        if rect is None:
            ix = self.root.winfo_rootx()
            iy = self.root.winfo_rooty()
            iw = self.root.winfo_width()
            ih = self.root.winfo_height()
        else:
            ix, iy, iw, ih = rect

        sw = ctypes.windll.user32.GetSystemMetrics(0)
        sh = ctypes.windll.user32.GetSystemMetrics(1)

        gap = int(8 * self.scale)
        tx = ix + iw // 2 - pw // 2
        ty = iy + ih + gap
        tx = max(0, min(tx, sw - pw))
        if ty + ph > sh:
            ty = max(0, iy - ph - gap)

        # 闭环：最多迭代 6 次，逐步消除 Tk 的坐标干扰
        cx, cy = cur[0], cur[1]
        for _ in range(6):
            self._win_move(win, cx, cy, pw, ph)
            win.update()
            now = self._win_rect(win)
            if now is None:
                break
            dx = tx - now[0]
            dy = ty - now[1]
            cx, cy = now[0], now[1]
            if abs(dx) <= 1 and abs(dy) <= 1:
                break
            cx += dx
            cy += dy
        return tx, ty, pw, ph

    def _make_window(self, title):
        """无边框弹窗：内容自然决定尺寸，自绘标题栏"""
        p = tk.Toplevel(self.root)
        p.overrideredirect(True)
        p.configure(bg="#0d2137")
        p.attributes("-topmost", True)

        bar = tk.Frame(p, bg="#122b44", height=int(26 * self.scale))
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        tk.Label(bar, text=title, bg="#122b44", fg="#dceaf8",
                 font=("Microsoft YaHei", int(9 * self.scale), "bold")
                 ).pack(side="left", padx=int(10 * self.scale))
        xb = tk.Label(bar, text="✕", bg="#122b44", fg="#7fa8cf",
                      font=("Microsoft YaHei", int(9 * self.scale), "bold"),
                      cursor="hand2")
        xb.pack(side="right", padx=int(10 * self.scale))
        xb.bind("<Button-1>", lambda ev: p.destroy())
        p.bind("<Escape>", lambda ev: p.destroy())
        return p

    def _enforce(self, win):
        """内容全部 pack 完成后定位"""
        win.update()
        self._place_under(win)

    def _overview(self):
        p = self._make_window("十二时辰节律总览")
        s = self.scale
        tk.Label(p, text="十二时辰精力节律曲线", bg="#0d2137", fg="#e6f0fa",
                 font=("Microsoft YaHei", int(12*s), "bold")).pack(pady=(10, 2))
        # cw/ch 已是物理像素（含 scale），超采样只在图像内部做
        cw, ch = int(560*s), int(380*s)
        cv = tk.Canvas(p, width=cw, height=ch, bg="#0a1a2c",
                       bd=0, highlightthickness=0)
        cv.pack(padx=int(10*s), pady=int(6*s))

        # 超采样渲染：图像尺寸 = 画布尺寸 × n，坐标单位即图像像素
        n = 3
        iw, ih = cw * n, ch * n
        img = Image.new("RGB", (iw, ih), (10, 26, 44))
        d = ImageDraw.Draw(img)

        # 边距按画布物理像素定义，再乘 n 换算到图像坐标
        m_l, m_r, m_t, m_b = 52 * s, 20 * s, 26 * s, 40 * s
        L = m_l * n
        Rr = iw - m_r * n
        T = m_t * n
        B = ih - m_b * n
        PW = Rr - L
        PH = B - T

        # 字号：基于画布逻辑尺寸，乘 n 换算到图像坐标
        fs_axis = 10.5 * s * n
        fs_mark = 11.5 * s * n
        fs_note = 10 * s * n

        # 横向网格 + 左侧刻度
        for gv in (25, 50, 75):
            gy = B - PH * gv / 100.0
            xx = L
            while xx < Rr:
                d.line([xx, gy, xx + 7 * n, gy], fill=(22, 50, 79))
                xx += 13 * n
            d.text((L - 8 * n, gy), str(gv), font=_font(fs_axis),
                   fill=(120, 165, 200), anchor="rm")

        xs, ys = [], []
        for hh in range(24):
            ev = current_shichen(datetime(2026, 12, 1, hh, 30))[1][4]
            xs.append(L + PW * hh / 23.0)
            ys.append(B - PH * ev / 100.0)

        # 曲线下方填充
        poly = [(xs[0], B)] + list(zip(xs, ys)) + [(xs[-1], B)]
        d.polygon(poly, fill=(18, 46, 78))

        d.line(list(zip(xs, ys)), fill=(70, 170, 220), width=int(2.6 * n),
               joint="curve")
        for x, y in zip(xs, ys):
            d.ellipse([x - 2.4 * n, y - 2.4 * n, x + 2.4 * n, y + 2.4 * n],
                      fill=(120, 200, 245))

        # 峰谷标注
        ev10 = current_shichen(datetime(2026, 12, 1, 10, 30))[1][4]
        d.text((xs[10] + 7 * n, ys[10] - 9 * n), "巳时 峰值 %d" % ev10,
               font=_font(fs_mark, bold=True), fill=(58, 180, 95), anchor="lm")
        d.text((xs[2] + 7 * n, B - 9 * n), "丑/寅 谷值 20",
               font=_font(fs_mark, bold=True), fill=(220, 90, 90), anchor="lm")

        # 当前时刻竖线
        now = datetime.now()
        nx = L + PW * (now.hour + now.minute / 60.0) / 23.0
        yy = T
        while yy < B:
            d.line([nx, yy, nx, yy + 5 * n], fill=(232, 207, 130))
            yy += 11 * n
        d.text((nx, T - 4 * n), "现在", font=_font(fs_note, bold=True),
               fill=(232, 207, 130), anchor="mb")

        # 时间轴
        for hh in range(0, 24, 2):
            d.text((xs[hh], B + 10 * n), str(hh), font=_font(fs_axis),
                   fill=(120, 165, 200), anchor="ma")

        shown = img.resize((cw, ch), Image.LANCZOS)
        self._ov_ref = ImageTk.PhotoImage(shown)
        cv.create_image(0, 0, image=self._ov_ref, anchor="nw")

        tk.Label(p, text="上午攻坚（巳时）· 午间小憩 · 下午二峰（申时）· 夜间修复",
                 bg="#0d2137", fg="#8fb4d8",
                 font=("Microsoft YaHei", int(9*s))).pack(pady=(2, 8))
        self._enforce(p)

    def _principles_win(self):
        p = self._make_window("三大现代精力管理法则")
        s = self.scale
        tk.Label(p, text="三大现代精力管理法则", bg="#0d2137", fg="#e6f0fa",
                 font=("Microsoft YaHei", int(12*s), "bold")).pack(pady=(12, 6))
        for t, desc in PRINCIPLES:
            f = tk.Frame(p, bg="#122b44")
            f.pack(fill="x", padx=int(14*s), pady=int(5*s))
            tk.Label(f, text="● " + t, bg="#122b44", fg="#e8cf82",
                     font=("Microsoft YaHei", int(10*s), "bold")
                     ).pack(anchor="w", padx=int(10*s), pady=(6, 0))
            # 描述不换行：不设 wraplength，让内容单行完整显示
            tk.Label(f, text=desc, bg="#122b44", fg="#cfe3f5",
                     font=("Microsoft YaHei", int(8.5*s))
                     ).pack(anchor="w", padx=int(20*s), pady=(0, 6))
        self._enforce(p)

    # ---------------- 菜单 / Toast ----------------
    def _menu(self, e):
        s = self.scale
        m = tk.Menu(self.root, tearoff=0, bg="#122b44", fg="#e6f0fa",
                    activebackground="#22507c", bd=0,
                    font=("Microsoft YaHei", int(9*s)))
        m.add_command(label="节律总览", command=self._overview)
        m.add_command(label="三大精力法则", command=self._principles_win)
        m.add_separator()
        m.add_command(label=("✓ " if self._rest_on else "○ ") + "20-20-20 提醒",
                      command=self._toggle_rest)
        m.add_command(label=("✓ " if self._hover_detail else "○ ") + "悬停显示详情",
                      command=self._toggle_hover_detail)
        m.add_command(label=("✓ " if self._always_top else "○ ") + "始终置顶",
                      command=self._toggle_topmost)
        m.add_command(label=("✓ " if self._autostart else "○ ") + "开机自启",
                      command=self._toggle_autostart)
        m.add_separator()
        m.add_command(label="退出 Health Time", command=self._quit)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _toggle_topmost(self):
        """切换置顶 / 沉到底层"""
        self._always_top = not self._always_top
        self._apply_topmost()

    def _apply_topmost(self):
        hwnd = self._hwnd(self.root)
        user32 = ctypes.windll.user32
        if self._always_top:
            try:
                self.root.attributes("-topmost", True)
            except tk.TclError:
                pass
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0,   # HWND_TOPMOST
                                0x0001 | 0x0002)        # NOSIZE|NOMOVE
            msg = "已设为始终置顶"
        else:
            try:
                self.root.attributes("-topmost", False)
            except tk.TclError:
                pass
            user32.SetWindowPos(hwnd, 1, 0, 0, 0, 0,    # HWND_BOTTOM
                                0x0001 | 0x0002 | 0x0010)  # +NOACTIVATE
            msg = "已沉到桌面底层"
        self.toast(msg, 1600)

    def _toggle_rest(self):
        self._rest_on = not self._rest_on
        self._last_rest = time.time()
        self.toast("20-20-20 提醒已%s" % ("开启" if self._rest_on else "关闭"), 1600)

    def toast(self, text, duration=2400):
        s = self.scale
        t = tk.Toplevel(self.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg="#122b44")
        tk.Label(t, text=text, bg="#122b44", fg="#e6f0fa",
                 font=("Microsoft YaHei", int(9*s)), justify="left",
                 padx=int(14*s), pady=int(9*s)).pack()
        t.update_idletasks()
        tw, th = t.winfo_reqwidth(), t.winfo_reqheight()
        sw, sh = t.winfo_screenwidth(), t.winfo_screenheight()
        rect = self._win_rect(self.root)
        ix, iy = (rect[0], rect[1]) if rect else (self.root.winfo_rootx(),
                                                  self.root.winfo_rooty())
        x = max(8, min(ix + int(16*s), sw - tw - 8))
        y = iy + self.size + int(6*s)
        if y + th > sh - 8:
            y = max(8, iy - th - int(6*s))
        t.geometry("+%d+%d" % (x, y))
        t.after(duration, t.destroy)

    # ---------------- 自启 ----------------
    def _autostart_value(self):
        """注册表里记录的自启命令"""
        if getattr(sys, "frozen", False):
            return '"%s"' % os.path.abspath(sys.executable)
        return '"%s" "%s"' % (sys.executable, os.path.abspath(sys.argv[0]))

    def _read_autostart(self):
        """读取当前是否已设置开机自启（用于菜单勾选状态）"""
        import winreg
        path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        name = "HealthTime"
        try:
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
            try:
                val, _ = winreg.QueryValueEx(k, name)
                return bool(val)
            except OSError:
                return False
            finally:
                winreg.CloseKey(k)
        except Exception:
            return False

    def _toggle_autostart(self):
        import winreg
        path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        name = "HealthTime"
        try:
            if self._autostart:
                k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0,
                                   winreg.KEY_SET_VALUE)
                winreg.DeleteValue(k, name)
                winreg.CloseKey(k)
                self._autostart = False
                self.toast("已取消开机自启", 1800)
            else:
                k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, path)
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ,
                                  self._autostart_value())
                winreg.CloseKey(k)
                self._autostart = True
                self.toast("已设置开机自启", 1800)
        except Exception as ex:
            self.toast("自启设置失败：%s" % ex, 2200)

    # ---------------- 交互 ----------------
    def _bind_events(self):
        self.root.bind("<ButtonPress-1>", self._press)
        self.root.bind("<B1-Motion>", self._drag_move)
        self.root.bind("<ButtonRelease-1>", self._release)
        self.root.bind("<Double-Button-1>", self._toggle_panel)
        self.root.bind("<Button-3>", self._menu)
        self.cv.bind("<Enter>", self._hover_in)
        self.cv.bind("<Leave>", self._hover_out)

    def _hover_in(self, _e=None):
        if self._drag is not None:
            return
        if not self._hover_detail:
            return                       # 开关关闭：悬停不自动显示详情
        self._cancel_close()
        if self._panel is None:
            self._open_panel()

    def _hover_out(self, _e=None):
        if self._panel is not None:
            self._schedule_close(500)

    def _press(self, e):
        self._drag = (e.x, e.y)

    def _drag_move(self, e):
        if self._drag is None:
            return
        # 用 Win32 取物理坐标（Tk 的 winfo_rootx 在隐藏状态下不可靠）
        rect = self._win_rect(self.root)
        if rect is not None:
            rx, ry = rect[0], rect[1]
        else:
            rx = self.root.winfo_rootx()
            ry = self.root.winfo_rooty()
        self.base_x = rx + (e.x - self._drag[0])
        self.base_y = ry + (e.y - self._drag[1])
        # 分层窗口必须用 Win32 移动，再刷新内容位置
        self._win_move(self.root, self.base_x, self.base_y, self.size, self.size)
        if self._layered and self._last_img is not None:
            self._blit_layered(self._last_img)
        if self._panel is not None:
            self._reposition_panel()

    def _release(self, _e):
        self._drag = None

    def _place(self):
        self.root.update_idletasks()
        sw = ctypes.windll.user32.GetSystemMetrics(0)
        # 预留右侧空间，保证下方弹窗能完整居中显示
        self.base_x = max(0, sw - self.size - int(300 * self.scale))
        self.base_y = int(60 * self.scale)
        self._win_move(self.root, self.base_x, self.base_y, self.size, self.size)
        # 只做布局更新，不触发完整重绘（避免在隐藏前绘制空内容）
        self.root.update_idletasks()
        if self._layered and self._last_img is not None:
            self._blit_layered(self._last_img)

    def _quit(self):
        self._close_panel()
        self.root.destroy()


def main():
    app = Island()
    app.root.mainloop()


if __name__ == "__main__":
    main()
