#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Health Time — 十二时辰精力岛（macOS 版）

一个浮在桌面上的圆形小岛，显示当前时辰、当令经络、精力值和执行建议。

与 Windows 版的差别只在窗口层：
  * 透明背景用 Tk 的 -transparent 属性 + systemTransparent 底色，
    Windows 那边是 WS_EX_LAYERED + UpdateLayeredWindow；
  * 开机自启用 LaunchAgent plist（~/Library/LaunchAgents），
    Windows 那边是注册表 Run 键；
  * DPI 取 Tk 的 scaling，Windows 那边是 GetDeviceCaps。

渲染部分（距离场、角度场、解析式边缘 alpha、超采样）两边完全一致，
都是纯 Pillow/numpy，与平台无关。
"""

import os
import plistlib
import subprocess
import sys
import time
from datetime import datetime

import numpy as np
import tkinter as tk
from PIL import Image, ImageDraw, ImageFont, ImageTk

APP_NAME = "Health Time"
BUNDLE_ID = "com.healthtime.island"
IS_MAC = sys.platform == "darwin"

# ---------------------------------------------------------------------------
# 尺寸基准（逻辑单位，1x 下即像素）
# ---------------------------------------------------------------------------
BASE = 240          # 岛画布边长
R = 108             # 岛体半径
OUTLINE_W = 4       # 外圈描边向外扩展的宽度
RING_W = 13         # 精力环宽度
SS = 4              # 超采样倍数

# 颜色
BODY = (13, 33, 55)
OUTLINE = (70, 170, 220)
HIGHLIGHT = (36, 78, 122)
DIVIDER = (102, 138, 175)
TEXT_BRIGHT = (232, 240, 250)
TEXT_DIM = (143, 180, 216)
TEXT_SUB = (188, 212, 236)
TEXT_CLOCK = (255, 233, 168)
TEXT_MERIDIAN = (232, 207, 130)
TEXT_ENERGY = (219, 233, 247)

PANEL_BG = "#0d2137"
ACCENT = "#e8cf82"
BODY_FG = "#dbe9f7"
DIM_FG = "#8fb4d8"
SECTION_FG = "#6f9cc9"


# ---------------------------------------------------------------------------
# 字体
# ---------------------------------------------------------------------------
def _pick_font(bold=False):
    """挑一个存在的中文字体。

    macOS 用苹方；在其它平台上回退到本机可用的中文字体，这样同一份代码
    在开发机上也能渲染出正确的字形来验证布局。
    """
    mac_fonts = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
    ]
    win_fonts = [
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ]
    for path in (mac_fonts if bold is False else mac_fonts + win_fonts):
        if os.path.exists(path):
            return path
    for path in win_fonts:
        if os.path.exists(path):
            return path
    return None


_FONT_PATH = _pick_font()
_CN_FONT = "PingFang SC"


def _font(size, bold=False):
    """按像素高度取字体。size 已经是物理像素。"""
    px = max(8, int(round(size)))
    if _FONT_PATH:
        try:
            # ttc 里 index 0 通常是常规体
            return ImageFont.truetype(_FONT_PATH, px, index=0)
        except Exception:
            try:
                return ImageFont.truetype(_FONT_PATH, px)
            except Exception:
                pass
    try:
        return ImageFont.truetype("Arial Unicode.ttf", px)
    except Exception:
        return ImageFont.load_default()


# ---------------------------------------------------------------------------
# 数据
# ---------------------------------------------------------------------------
SHICHEN = {
    "子时": (23, 1, "胆经当令", "深度睡眠 · 全身造血修复", 25,
             ["硬性底线：23:00 前必须入睡", "夜间清醒可轻念“嘘/嘶”安神"]),
    "丑时": (1, 3, "肝经当令", "肝藏血 · 排毒修复", 20,
             ["保持深度睡眠，勿熬夜透支", "轻念“嘘”字平肝气、解郁"]),
    "寅时": (3, 5, "肺经当令", "肺朝百脉 · 结构修复", 20,
             ["身体修复黄金期，勿中断睡眠", "轻念“嘶”字理肺气、和营"]),
    "卯时": (5, 7, "大肠经当令", "阳气初升 · 排毒唤醒", 55,
             ["起床拉开窗帘，光照 5-10 分钟", "饮 300ml 温开水促肠道排泄",
              "避免醒后刷高刺激短视频"]),
    "辰时": (7, 9, "胃经当令", "胃气充盈 · 营养需求高峰", 70,
             ["高蛋白+复合碳水早餐（鸡蛋、全麦）", "咖啡因延迟：醒后 90-120 分钟再喝",
              "规划当日核心 3 大任务"]),
    "巳时": (9, 11, "脾经当令", "黄金认知峰值 · 前额叶巅峰", 95,
             ["深度工作：最难的逻辑/代码/架构/创作", "关闭非紧急通知，90 分钟专注",
              "微休息：远眺 20 秒+补水"]),
    "午时": (11, 13, "心经当令", "阴阳交替 · 短暂生理低谷", 45,
             ["养心午餐七八分饱，少油少糖", "12:30 左右午休 20-30 分钟（子午觉）",
              "午睡配合“呵”字诀吐纳"]),
    "未时": (13, 15, "小肠经当令", "分清泌浊 · 稳态维持期", 60,
             ["处理邮件、流程、沟通等低耗任务", "避免久坐，站立办公或肩颈拉伸"]),
    "申时": (15, 17, "膀胱经当令", "第二认知高峰 · 警觉回升", 88,
             ["大量温水/无糖清茶促代谢", "工作收尾、难题二次突破、系统复盘",
              "15:30 离开屏幕活动 10 分钟"]),
    "酉时": (17, 19, "肾经当令", "藏精封藏 · 能量切换期", 65,
             ["有氧/力量训练切断工作疲劳", "运动后“吹”字诀调肾气", "轻食晚餐：蛋白质+蔬菜"]),
    "戌时": (19, 21, "心包经当令", "喜乐释放 · 神经松弛", 55,
             ["个人充电：技术探索、轻度阅读", "保持愉悦，切忌高压商务事务"]),
    "亥时": (21, 23, "三焦经当令", "百脉通畅 · 睡前修复窗口", 40,
             ["切换暖色低光，减少蓝光抑褪黑素", "“嘻”字诀引导副交感主导",
              "22:30 停止复杂思考与高刺激视听"]),
}

DZ = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
LIUZI = [("呵", "午时 11-13", "泻心火 · 安神"),
         ("吹", "酉时 17-19", "调肾气 · 固本"),
         ("嘻", "亥时 21-23", "通三焦 · 助眠"),
         ("嘘", "丑时 01-03", "平肝气 · 解郁"),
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
# 渲染：距离场 + 角度场，解析式边缘 alpha
# ---------------------------------------------------------------------------
def _distance_field(n):
    """归一化到逻辑单位的距离场，形状 (n, n)。"""
    c = n / 2.0
    u = n / float(BASE)
    y, x = np.ogrid[:n, :n]
    dx = (x + 0.5 - c) / u
    dy = (y + 0.5 - c) / u
    return np.sqrt(dx * dx + dy * dy)


def _angle_field(n):
    """角度场，0° 在正右，顺时针增长。形状 (n, n)。"""
    c = n / 2.0
    y, x = np.ogrid[:n, :n]
    dx = x + 0.5 - c
    dy = y + 0.5 - c
    return np.degrees(np.arctan2(dy, dx)) % 360.0


def _angle_delta(a, centre):
    """a 与 centre 的有符号角距，落在 [-180, 180]。

    对称写法。原版用 `(ang - centre) % 360 <= half`，只覆盖一侧，
    会把扇区整体推开半个宽度。
    """
    return (a - centre + 180.0) % 360.0 - 180.0


def _edge(d, r):
    """解析式边缘：1 像素过渡，不外扩。"""
    return np.clip(r + 0.5 - d, 0.0, 1.0)


def _render_island(name, energy, scale):
    """画一张完整的小岛，返回 RGBA Image（物理像素）。"""
    size = int(round(BASE * scale))
    n = size * SS

    # 距离场与角度场都用逻辑单位（距离场的单位是「逻辑像素」），
    # 半径直接和 R 比较，不要再乘 u，否则条件永远不成立。
    d = _distance_field(n)
    a = _angle_field(n)

    idx = DZ.index(name[0]) if name and name[0] in DZ else 0

    # --- RGB 层：先铺满描边色，避免降采样时出现暗边 ---
    rgb = np.zeros((n, n, 3), dtype=np.uint8)
    rgb[:, :] = OUTLINE

    # 岛体
    body_sel = _edge(d, R - 1.0)
    paint = (body_sel[:, :, None] * np.array(BODY, dtype=np.float32)).astype(np.uint8)
    over = body_sel[:, :, None]
    rgb = (rgb * (1 - over) + paint * over).astype(np.uint8)

    # 当前时辰扇区
    centre = 90.0 + idx * 30.0
    sector = (d <= R - 12.0) & (np.abs(_angle_delta(a, centre)) <= 15.0)
    rgb[sector] = HIGHLIGHT

    # 精力环：从顶部 270° 顺时针铺 energy%，画在扇区外围
    ring_r0 = R - RING_W
    ring_r1 = R - 2.0
    on_ring = (d >= ring_r0) & (d <= ring_r1)
    arc_len = 360.0 * (max(0, min(100, energy)) / 100.0)
    ang_from_top = (a - 270.0) % 360.0
    filled = on_ring & (ang_from_top <= arc_len)
    rgb[filled] = energy_color(energy)
    rgb[on_ring & ~filled] = (28, 62, 92)

    # --- 降采样到物理尺寸 ---
    img = Image.fromarray(rgb, "RGB")
    img = img.resize((size, size), Image.LANCZOS)
    rgb_small = np.asarray(img, dtype=np.float32)

    # --- alpha 平面：解析式边缘，1 像素过渡 ---
    d_small = _distance_field(size)
    alpha = _edge(d_small, R + OUTLINE_W * 0.5)
    alpha_img = Image.fromarray((alpha * 255).astype(np.uint8), "L")
    alpha_arr = np.asarray(alpha_img, dtype=np.float32) / 255.0

    out = np.dstack([rgb_small, alpha_arr[:, :, None] * 255.0]).astype(np.uint8)
    image = Image.fromarray(out, "RGBA")

    # --- 文字：直接画在最终尺寸上，位置才准 ---
    draw = ImageDraw.Draw(image)
    c = size / 2.0
    s = size / float(BASE)

    nxt_idx = (idx + 1) % 12
    nxt = DZ[nxt_idx] + "时"
    nv = SHICHEN[nxt]

    lines = [
        (name, TEXT_BRIGHT, 27.0 * s, True, -40.0),
        ("%02d:00-%02d:00" % (SHICHEN[name][0], SHICHEN[name][1] % 24),
         TEXT_SUB, 10.5 * s, False, -14.0),
        (datetime.now().strftime("%H:%M"), TEXT_CLOCK, 13.0 * s, True, 2.0),
        (SHICHEN[name][2], TEXT_MERIDIAN, 10.5 * s, True, 20.0),
        ("精力 %d%%" % SHICHEN[name][4], TEXT_ENERGY, 10.0 * s, False, 37.0),
    ]
    for text, color, px, bold, dy in lines:
        f = _font(px, bold)
        draw.text((c, c + dy * s), text, font=f, fill=color + (255,), anchor="mm")

    # 十二地支
    for i, z in enumerate(DZ):
        ang = np.radians(90.0 + i * 30.0)
        rr = (R - 36.0) * s
        x = c + rr * np.cos(ang)
        y = c + rr * np.sin(ang)
        hot = (i == idx)
        f = _font((16.0 if hot else 14.5) * s, hot)
        col = TEXT_BRIGHT if hot else TEXT_DIM
        draw.text((x, y), z, font=f, fill=col + (255,), anchor="mm")

    return image


# ---------------------------------------------------------------------------
# 开机自启：LaunchAgent
# ---------------------------------------------------------------------------
def _launch_agent_path():
    return os.path.expanduser("~/Library/LaunchAgents/%s.plist" % BUNDLE_ID)


def _autostart_enabled():
    return os.path.exists(_launch_agent_path())


def _set_autostart(enabled):
    path = _launch_agent_path()
    if not enabled:
        if os.path.exists(path):
            subprocess.run(["launchctl", "unload", path],
                           capture_output=True, check=False)
            os.remove(path)
        return False

    os.makedirs(os.path.dirname(path), exist_ok=True)
    exec_path = _executable_path()
    plist = {
        "Label": BUNDLE_ID,
        "ProgramArguments": [exec_path],
        "RunAtLoad": True,
        "KeepAlive": False,
        "ProcessType": "Interactive",
    }
    with open(path, "wb") as f:
        plistlib.dump(plist, f)
    subprocess.run(["launchctl", "load", path],
                   capture_output=True, check=False)
    return True


def _executable_path():
    """冻结后的 .app 取真实可执行文件，源码运行取 python + 脚本。"""
    if getattr(sys, "frozen", False):
        return sys.executable
    return "%s %s" % (sys.executable, os.path.abspath(__file__))


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------
class Island:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)

        # macOS 的透明：先让窗口支持透明，再把底色设为系统透明色。
        # Windows 那边用 WS_EX_LAYERED，效果等价。
        try:
            self.root.wm_attributes("-transparent", True)
            self.root.configure(bg="systemTransparent")
            self._transparent = True
        except tk.TclError:
            self.root.configure(bg="#0d2137")
            self._transparent = False

        self.scale = self._screen_scale()
        self.size = int(round(BASE * self.scale))

        self.cv = tk.Canvas(
            self.root,
            width=self.size,
            height=self.size,
            highlightthickness=0,
            bd=0,
            bg="systemTransparent" if self._transparent else "#0d2137",
        )
        self.cv.pack()

        self._photo = None
        self._image_id = None
        self._drag = None
        self._panel = None
        self._panel_hover = False
        self._close_timer = None
        self._hover_detail = True
        self._always_top = True
        self._rest_reminder = False
        self._last_minute = -1
        self._cur_name = ""
        self._toast_win = None

        self._place()
        self._render()
        self._bind_events()
        self._start_clock()

    # ---------------- 尺寸与位置 ----------------
    def _screen_scale(self):
        """macOS 上 Tk 的 scaling 是每点像素数（1.0 或 2.0）。"""
        try:
            v = float(self.root.tk.call("tk", "scaling"))
            # 1.0 => 72dpi 基准；转换成相对 96dpi 的系数
            return max(1.0, min(v * 96.0 / 72.0, 3.0))
        except Exception:
            return 1.0

    def _place(self):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = sw - self.size - int(300 * self.scale)
        y = int(60 * self.scale)
        self.root.geometry("%dx%d+%d+%d" % (self.size, self.size, x, y))

    # ---------------- 渲染 ----------------
    def _render(self):
        name, v = current_shichen()
        self._cur_name = name
        img = _render_island(name, v[4], self.scale)
        self._photo = ImageTk.PhotoImage(img)
        if self._image_id is None:
            self._image_id = self.cv.create_image(
                self.size // 2, self.size // 2, image=self._photo)
        else:
            self.cv.itemconfigure(self._image_id, image=self._photo)

    def _start_clock(self):
        def tick():
            m = datetime.now().minute
            name_now = current_shichen()[0]
            if m != self._last_minute or name_now != self._cur_name:
                self._last_minute = m
                self._render()
            self.root.after(5000, tick)

        tick()

    # ---------------- 事件 ----------------
    def _bind_events(self):
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._drag_move)
        self.cv.bind("<ButtonRelease-1>", self._release)
        self.cv.bind("<Double-Button-1>", self._toggle_panel)
        self.cv.bind("<Button-2>", self._menu)     # macOS 右键是 Button-2
        self.cv.bind("<Button-3>", self._menu)
        self.cv.bind("<Control-Button-1>", self._menu)
        self.cv.bind("<Enter>", self._hover_in)
        self.cv.bind("<Leave>", self._hover_out)

    def _press(self, e):
        self._drag = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y())

    def _drag_move(self, e):
        if self._drag is None:
            return
        sx, sy, wx, wy = self._drag
        nx = wx + (e.x_root - sx)
        ny = wy + (e.y_root - sy)
        self.root.geometry("+%d+%d" % (nx, ny))
        self._reposition_panel()

    def _release(self, _e):
        self._drag = None

    def _hover_in(self, _e=None):
        if self._drag is not None or not self._hover_detail:
            return
        self._cancel_close()
        if self._panel is None:
            self._open_panel()

    def _hover_out(self, _e=None):
        if self._panel is not None:
            self._schedule_close(500)

    # ---------------- 详情面板 ----------------
    def _open_panel(self):
        name, v = current_shichen()
        s, e_, mer, state, energy, tips = v
        idx = DZ.index(name[0])
        nxt = DZ[(idx + 1) % 12] + "时"
        nv = SHICHEN[nxt]

        p = tk.Toplevel(self.root)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.configure(bg=PANEL_BG)
        self._panel = p
        self._panel_hover = False

        PW = int(268 * self.scale)
        fs = int(8.5 * self.scale)

        head = tk.Frame(p, bg=PANEL_BG)
        head.pack(fill="x", padx=12, pady=(8, 0))
        tk.Label(head, text="【%s】%s" % (name, mer), bg=PANEL_BG, fg=ACCENT,
                 font=(_CN_FONT, int(10 * self.scale), "bold")).pack(side="left")

        tk.Label(p, text=state, bg=PANEL_BG, fg=TEXT_SUB, font=(_CN_FONT, fs),
                 justify="left", wraplength=PW - 28).pack(anchor="w", padx=12, pady=(2, 4))
        tk.Label(p, text="— 执行策略 —", bg=PANEL_BG, fg=SECTION_FG,
                 font=(_CN_FONT, int(8 * self.scale), "bold")).pack(anchor="w", padx=12, pady=(3, 2))
        for t in tips:
            tk.Label(p, text="· " + t, bg=PANEL_BG, fg=BODY_FG, font=(_CN_FONT, fs),
                     justify="left", wraplength=PW - 36).pack(anchor="w", padx=14)
        tk.Label(p, text="下一时段：%s %02d:00 · %s" % (nxt, nv[0], nv[2]),
                 bg=PANEL_BG, fg=DIM_FG, font=(_CN_FONT, int(8 * self.scale)),
                 justify="left", wraplength=PW - 28).pack(anchor="w", padx=12, pady=(5, 2))

        row = tk.Frame(p, bg=PANEL_BG)
        row.pack(anchor="w", padx=12, pady=(3, 8))
        for w_, t_, eff_ in LIUZI:
            tk.Button(row, text=w_, width=2, bg="#16354f", fg="#ffe9a8", bd=0,
                      activebackground="#22507c", highlightthickness=0,
                      font=(_CN_FONT, int(11 * self.scale), "bold"),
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
        if self._panel is None:
            return
        try:
            self._panel.update_idletasks()
            pw = self._panel.winfo_width()
            ph = self._panel.winfo_height()
            x = self.root.winfo_x() - pw - 10
            y = self.root.winfo_y() + int(30 * self.scale)
            if x < 10:
                x = self.root.winfo_x() + self.size + 10
            self._panel.geometry("+%d+%d" % (x, y))
        except tk.TclError:
            pass

    def _close_panel(self):
        self._cancel_close()
        if self._panel is not None:
            try:
                self._panel.destroy()
            except tk.TclError:
                pass
            self._panel = None

    def _schedule_close(self, ms=400):
        self._cancel_close()
        self._close_timer = self.root.after(ms, self._close_if_free)

    def _close_if_free(self):
        self._close_timer = None
        if self._panel is not None and not self._panel_hover:
            self._close_panel()
            if not self._hover_detail:
                pass

    def _cancel_close(self):
        if self._close_timer is not None:
            try:
                self.root.after_cancel(self._close_timer)
            except Exception:
                pass
            self._close_timer = None

    def _toggle_panel(self, _e=None):
        if self._panel is not None:
            self._close_panel()
        else:
            self._open_panel()

    # ---------------- 右键菜单 ----------------
    def _menu(self, e):
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="节律总览", command=self._overview)
        m.add_command(label="三大精力法则", command=self._principles_win)
        m.add_separator()
        m.add_command(label=("✓ " if self._rest_reminder else "○ ") + "20-20-20 提醒",
                      command=self._toggle_rest)
        m.add_command(label=("✓ " if self._hover_detail else "○ ") + "悬停显示详情",
                      command=self._toggle_hover_detail)
        m.add_command(label=("✓ " if self._always_top else "○ ") + "始终置顶",
                      command=self._toggle_topmost)
        m.add_command(label=("✓ " if _autostart_enabled() else "○ ") + "开机自启",
                      command=self._toggle_autostart)
        m.add_separator()
        m.add_command(label="退出 Health Time", command=self._quit)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _toggle_hover_detail(self):
        self._hover_detail = not self._hover_detail
        if not self._hover_detail:
            self._close_panel()
        self.toast("悬停显示详情已%s" % ("开启" if self._hover_detail else "关闭"), 1600)

    def _toggle_topmost(self):
        self._always_top = not self._always_top
        self.root.attributes("-topmost", self._always_top)
        self.toast("始终置顶已%s" % ("开启" if self._always_top else "关闭"), 1600)

    def _toggle_rest(self):
        self._rest_reminder = not self._rest_reminder
        self.toast("20-20-20 提醒已%s" % ("开启" if self._rest_reminder else "关闭"), 1600)

    def _toggle_autostart(self):
        now = _set_autostart(not _autostart_enabled())
        self.toast("开机自启已%s" % ("开启" if now else "关闭"), 1600)

    # ---------------- 节律总览 ----------------
    def _overview(self):
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=PANEL_BG)
        W, H = int(430 * self.scale), int(400 * self.scale)

        bar = tk.Frame(w, bg="#122b44", height=int(30 * self.scale))
        bar.pack(fill="x")
        tk.Label(bar, text="十二时辰精力节律曲线", bg="#122b44", fg="#e6f0fa",
                 font=(_CN_FONT, int(10 * self.scale), "bold")
                 ).pack(side="left", padx=int(10 * self.scale))
        tk.Label(bar, text="✕", bg="#122b44", fg="#7fa8cf", cursor="pointinghand",
                 font=(_CN_FONT, int(9 * self.scale), "bold")
                 ).pack(side="right", padx=int(8 * self.scale))
        bar.winfo_children()[-1].bind("<Button-1>", lambda ev: w.destroy())

        cv = tk.Canvas(w, width=W, height=H - int(30 * self.scale),
                       bg=PANEL_BG, highlightthickness=0)
        cv.pack()

        pad_l, pad_r = int(40 * self.scale), int(20 * self.scale)
        pad_t, pad_b = int(30 * self.scale), int(36 * self.scale)
        plot_w = W - pad_l - pad_r
        plot_h = H - int(30 * self.scale) - pad_t - pad_b

        for gv in (25, 50, 75):
            gy = pad_t + plot_h * (1 - gv / 100.0)
            cv.create_line(pad_l, gy, pad_l + plot_w, gy, fill="#16324f")

        pts = []
        for i in range(24):
            n, v = current_shichen(datetime(2000, 1, 1, i, 30))
            energy = v[4]
            x = pad_l + plot_w * i / 23.0
            y = pad_t + plot_h * (1 - energy / 100.0)
            pts.extend([x, y])
        cv.create_line(*pts, fill="#46aadc", width=2, smooth=False)

        for i in range(0, 24, 2):
            x = pad_l + plot_w * i / 23.0
            cv.create_text(x, pad_t + plot_h + int(14 * self.scale),
                           text=str(i), fill=DIM_FG,
                           font=(_CN_FONT, int(7.5 * self.scale)))

        self._place_under(w, W, H)

    # ---------------- 三大法则 ----------------
    def _principles_win(self):
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=PANEL_BG)
        W = int(420 * self.scale)

        bar = tk.Frame(w, bg="#122b44", height=int(30 * self.scale))
        bar.pack(fill="x")
        tk.Label(bar, text="三大现代精力管理法则", bg="#122b44", fg="#e6f0fa",
                 font=(_CN_FONT, int(10 * self.scale), "bold")
                 ).pack(side="left", padx=int(10 * self.scale))
        xb = tk.Label(bar, text="✕", bg="#122b44", fg="#7fa8cf", cursor="pointinghand",
                      font=(_CN_FONT, int(9 * self.scale), "bold"))
        xb.pack(side="right", padx=int(8 * self.scale))
        xb.bind("<Button-1>", lambda ev: w.destroy())

        for title, desc in PRINCIPLES:
            card = tk.Frame(w, bg="#122b44")
            card.pack(fill="x", padx=int(12 * self.scale), pady=int(4 * self.scale))
            tk.Label(card, text="● " + title, bg="#122b44", fg=ACCENT, justify="left",
                     font=(_CN_FONT, int(9 * self.scale), "bold")
                     ).pack(anchor="w", padx=int(10 * self.scale), pady=(int(6 * self.scale), 0))
            tk.Label(card, text=desc, bg="#122b44", fg=BODY_FG, justify="left",
                     wraplength=W - int(50 * self.scale),
                     font=(_CN_FONT, int(8 * self.scale))
                     ).pack(anchor="w", padx=int(16 * self.scale), pady=(0, int(6 * self.scale)))

        tk.Frame(w, bg=PANEL_BG, height=int(6 * self.scale)).pack()
        w.update_idletasks()
        self._place_under(w, W, w.winfo_reqheight())

    def _place_under(self, win, w, h):
        win.update_idletasks()
        x = self.root.winfo_x() + self.size // 2 - w // 2
        y = self.root.winfo_y() + self.size + int(10 * self.scale)
        x = max(10, min(x, self.root.winfo_screenwidth() - w - 10))
        if y + h > self.root.winfo_screenheight() - 20:
            y = self.root.winfo_y() - h - int(10 * self.scale)
        win.geometry("%dx%d+%d+%d" % (w, h, x, y))

    # ---------------- 提示气泡 ----------------
    def toast(self, text, duration=2400):
        if self._toast_win is not None:
            try:
                self._toast_win.destroy()
            except tk.TclError:
                pass
        t = tk.Toplevel(self.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg="#122b44")
        tk.Label(t, text=text, bg="#122b44", fg="#e6f0fa", justify="left",
                 font=(_CN_FONT, int(9 * self.scale))
                 ).pack(padx=int(12 * self.scale), pady=int(8 * self.scale))
        t.update_idletasks()
        tw, th = t.winfo_reqwidth(), t.winfo_reqheight()
        tx = self.root.winfo_x() + 12
        ty = self.root.winfo_y() + self.size + int(8 * self.scale)
        t.geometry("%dx%d+%d+%d" % (tw, th, tx, ty))
        self._toast_win = t

        def close():
            try:
                t.destroy()
            except tk.TclError:
                pass
            if self._toast_win is t:
                self._toast_win = None

        self.root.after(duration, close)

    # ---------------- 退出 ----------------
    def _quit(self):
        self._close_panel()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self):
        self.root.mainloop()


def main():
    if not IS_MAC:
        print("这是 macOS 版。Windows 请用 health_time.py。", file=sys.stderr)
    Island().run()


if __name__ == "__main__":
    main()
