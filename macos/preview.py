#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 macOS 版的预览图，不用真的在 Mac 上跑。

渲染层是纯 Pillow/numpy，与平台无关，所以在任何机器上都能生成
与 Mac 上完全一致的小岛图像。这个脚本用来：
  * 检查各时辰的渲染效果；
  * 生成 README 里的示意图；
  * 在没有 Mac 的情况下先看布局对不对。

用法：
    python preview.py            # 生成全部时辰
    python preview.py 申时 88    # 只生成一个
"""

import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import health_time_mac as H

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build")


def main():
    os.makedirs(OUT, exist_ok=True)

    if len(sys.argv) >= 3:
        name = sys.argv[1]
        energy = int(sys.argv[2])
        img = H._render_island(name, energy, 2.0)
        path = os.path.join(OUT, "preview_%s.png" % name)
        img.save(path)
        print("已生成", path)
        return

    # 全部十二时辰，各用自己的精力值
    print("生成十二时辰预览 (2x，480x480)：")
    tiles = []
    for name in H.DZ:
        full = name + "时"
        energy = H.SHICHEN[full][4]
        img = H._render_island(full, energy, 2.0)
        path = os.path.join(OUT, "preview_%s.png" % full)
        img.save(path)
        tiles.append(img)
        print("  %s  精力 %3d%%  ->  %s" % (full, energy, os.path.basename(path)))

    # 拼成一张总览图，方便一次看完
    try:
        from PIL import Image
        cols, rows = 6, 2
        w, h = tiles[0].size
        sheet = Image.new("RGBA", (w * cols, h * rows), (0, 0, 0, 0))
        for i, t in enumerate(tiles):
            sheet.paste(t, ((i % cols) * w, (i // cols) * h), t)
        sheet_path = os.path.join(OUT, "preview_all.png")
        sheet.resize((w * cols // 2, h * rows // 2), Image.LANCZOS).save(sheet_path)
        print("\n总览图:", sheet_path)
    except Exception as e:
        print("拼图失败:", e)

    # 顺带验证两处容易出错的地方
    print("\n自检：")
    now = datetime.now()
    n, v = H.current_shichen(now)
    print("  当前时间 %s -> %s (%s, 精力 %d%%)" % (
        now.strftime("%H:%M"), n, v[2], v[4]))

    checks = [(0, "子时"), (2, "丑时"), (6, "卯时"), (10, "巳时"),
              (12, "午时"), (16, "申时"), (18, "酉时"), (22, "亥时")]
    bad = []
    for hour, expect in checks:
        got = H.current_shichen(datetime(2000, 1, 1, hour, 30))[0]
        if got != expect:
            bad.append("%02d:30 应为 %s，实为 %s" % (hour, expect, got))
    if bad:
        print("  ✗ 时辰判定有问题：")
        for b in bad:
            print("    ", b)
    else:
        print("  ✓ 时辰判定正确")

    colors = [(90, (58, 180, 95)), (70, (70, 170, 220)),
              (50, (230, 180, 60)), (20, (220, 90, 90))]
    cb = []
    for v_, expect in colors:
        if H.energy_color(v_) != expect:
            cb.append("精力 %d 配色错误" % v_)
    print("  ✓ 配色正确" if not cb else "  ✗ " + "; ".join(cb))


if __name__ == "__main__":
    main()
