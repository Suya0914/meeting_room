"""屏幕适配：代码里使用设计尺寸，显示时按系统缩放换算成像素。"""

import sys
import ctypes

scale = 1.0


def enable_hd():
    """在创建 Tk 窗口前调用，避免 Windows 把整个窗口当图片拉伸。"""
    #1. 在创建窗口前启用 Windows 高清显示适配。
    if sys.platform == "win32":
        ctypes.windll.user32.SetProcessDPIAware()


def read_scale(window):
    #1. 标准屏幕每英寸 96 像素；例如 144 像素对应 150%。
    global scale
    if sys.platform == "win32":
        scale = round(window.winfo_fpixels("1i") / 96, 2)


def px(value):
    #1. 将设计尺寸换算为当前屏幕的像素数。
    return round(value * scale)


def logical(pixels):
    #1. 将控件的实际像素数换回设计尺寸。
    return round(pixels / scale)


def put(widget, **options):
    """只转换绝对坐标，百分比、对齐方式等参数原样传给 place。"""
    #1. 只缩放绝对坐标和尺寸，保留相对位置的比例。
    for name in ("x", "y", "width", "height"):
        if name in options:
            options[name] = px(options[name])
    widget.place(**options)


def center(window, width, height, parent=None):
    #1. 留出系统标题栏和任务栏的位置。
    sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
    width = min(px(width), sw - px(36))
    height = min(px(height), sh - px(100))
    x, y = (sw - width) // 2, (sh - height) // 2
    #2. 弹窗在上一级窗口居中，靠近屏幕边缘时向内移动。
    if parent is not None and parent.winfo_viewable():
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
    x = max(px(10), min(x, sw - width - px(10)))
    y = max(px(36), min(y, sh - height - px(60)))
    #3. Windows 的窗口坐标包含标题栏，父窗口中心按内容区计算。
    if sys.platform == "win32":
        x -= px(7)
        y -= px(31)
    window.geometry(f"{width}x{height}+{x}+{y}")
