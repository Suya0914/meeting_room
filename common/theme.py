"""桌面界面的公共配色、圆角卡片和图标，业务计算放在各自模块。"""

import tkinter as tk
from tkinter import ttk
from pathlib import Path
from functools import lru_cache

from common.display import px, read_scale
from common.landscape import card_background
from PIL import Image, ImageDraw, ImageTk

PAPER = "#F8F4EB"
WHITE = "#FDFCF9"
INK = "#293530"
MUTED = "#646963"
GREEN = "#406D62"
NAV = "#EDEEE7"
FIELD = "#F3F3EF"
FONT = "Microsoft YaHei UI"
ASSETS = Path(__file__).resolve().parents[1] / "assets"

# 背景、强调色、插图编号。每种颜色还配有文字，避免只靠颜色辨认状态。
STATES = {
    "维护": ("#F3E5D0", "#875727", 2),
    "清洁": ("#DEEAF3", "#3D627C", 2),
    "推荐": ("#F8E9DD", "#AD4E3C", 0),
    "空闲": ("#DEEEE5", "#356B58", 1),
    "已占用": ("#E2EAE9", "#4E6871", 2),
    "时段冲突": ("#FADADB", "#A04351", 3),
}
ICONS = {
    "停用": "\ue90f",
    "首页": "\ue80f", "管理": "\ue80a", "记录": "\ue8fd", "统计": "\ue9d2",
    "添加": "\ue710", "日期": "\ue787", "刷新": "\ue72c", "房间": "\ue8f1",
    "空闲": "\ue73e", "占用": "\ue823", "位置": "\ue707", "帮助": "\ue897",
    "人员": "\ue716", "下一页": "\ue76c", "上一页": "\ue76b", "预约": "\ue8a7",
    "选中": "\ue73e", "折线图": "\ue9d9", "提示": "\ue946", "编辑": "\ue70f",
}


def font(size, bold=False):
    #1. 负数表示按像素设置字号，让图标和文字随布局对齐。
    return (FONT, -px(size), "bold" if bold else "normal")


def setup_theme(window):
    """统一已有弹窗中表格、按钮、输入框的风格。"""
    #1. 使用可设置颜色的主题，统一中文字体。
    read_scale(window)
    window.configure(bg=PAPER)
    style = ttk.Style(window)
    style.theme_use("clam")
    style.configure(".", font=font(14), background=PAPER, foreground=INK)
    style.configure("TButton", background="#E1EEE6", foreground=GREEN, padding=(10, 7),
                    borderwidth=0, focuscolor="#A5C6B6")
    style.map("TButton", background=[("active", "#CFE6DB"), ("pressed", "#B9DCCB")])
    style.configure("TEntry", padding=6, bordercolor="#DDE4DD", lightcolor=WHITE, darkcolor=WHITE)
    style.configure("TCombobox", padding=5, bordercolor="#DDE4DD", arrowsize=13)
    style.map("TCombobox", fieldbackground=[("readonly", WHITE)])
    style.configure("TCheckbutton", padding=3)
    #2. 表头和选中行用不同深浅的绿色。
    style.layout("Plain.TEntry", [("Entry.textarea", {"sticky": "nswe"})])
    style.configure("Plain.TEntry", fieldbackground=FIELD, foreground=INK, padding=0)
    style.configure("TCombobox", padding=px(6), arrowsize=px(14), bordercolor=FIELD,
                    lightcolor=FIELD, darkcolor=FIELD, arrowcolor=GREEN, background=FIELD)
    style.map("TCombobox", fieldbackground=[("readonly", FIELD)])
    window.option_add("*TCombobox*Listbox.font", font(14))
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure("Treeview", background=WHITE, fieldbackground=WHITE, rowheight=px(49),
                    font=font(14), borderwidth=0, indent=0)
    style.configure("Treeview.Heading", background="#E9EFE9", padding=(0, px(10)),
                    font=font(13, True), foreground=GREEN,
                    relief="flat", borderwidth=0)
    style.configure("TScrollbar", background="#CADBD1", troughcolor=FIELD,
                    bordercolor=WHITE, arrowsize=px(11), arrowcolor=GREEN)
    style.map("Treeview", background=[("selected", "#D7EAE0")], foreground=[("selected", INK)])


@lru_cache(maxsize=60)
def artwork(name, width):
    """复用本地插图，避免每次切换房间都重新加载。"""
    #1. 按显示比例缩放插图，保持宽高比。
    width = px(width)
    with Image.open(ASSETS / (name + ".png")) as source:
        height = round(source.height * width / source.width)
        return ImageTk.PhotoImage(source.resize((width, height), Image.Resampling.LANCZOS))


def rounded(width, height, color, radius, outline=None, shadow=False):
    """放大绘制圆角，再缩小抗锯齿。"""
    #1. 用几层浅色边缘模拟轻柔阴影。
    w, h, r = width * 2, height * 2, px(radius) * 2
    image = Image.new("RGBA", (w, h))
    pen = ImageDraw.Draw(image)
    pad = px(6) if shadow else 0
    if shadow:
        for i in range(4):
            pen.rounded_rectangle((i, 4, w - 1 - i, h - 1 - i), r + 3, fill=(57, 52, 30, 5 + i * 4))
    #2. 选中的卡片额外绘制一圈边框。
    pen.rounded_rectangle((pad, 0, w - 1 - pad, h - 1 - pad * 2), r,
                          fill=color, outline=outline, width=px(3))
    return ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS))


def card(parent, color=WHITE, radius=20, outline=None, shadow=True):
    """创建圆角卡片。子控件放在返回的画布上。"""
    #1. 读取父容器底色，让卡片圆角与背景自然衔接。
    background = getattr(parent, "fill_color", parent["bg"])
    area = tk.Canvas(parent, bg=background, highlightthickness=0, bd=0, width=1, height=1)
    area.fill_color = color
    def redraw(event):
        #1. 卡片大小变化时，重新绘制底图并放到所有内容之后。
        if min(event.width, event.height) < 12:
            return
        area.delete("底图")
        area.base = rounded(event.width, event.height, area.fill_color, radius, outline, shadow)
        area.create_image(0, 0, anchor="nw", image=area.base, tags="底图")
        area.tag_lower("底图")
        if area["bg"] == PAPER:
            card_background(area)
            area.tag_lower("山水")
    #2. 卡片尺寸变化时重绘背景，保留原有子控件。
    area.bind("<Configure>", redraw)
    return area


def text(parent, title, size=14, color=INK, bg=WHITE, bold=False, **options):
    #1. 将换行宽度和字号同步换算为屏幕像素。
    if "wraplength" in options:
        options["wraplength"] = px(options["wraplength"])
    face = ("STSong", -px(size+1), "bold") if size >= 23 and bg == PAPER else font(size, bold)
    return tk.Label(parent, text=title, font=face, fg=color, bg=bg,
                    padx=0, pady=0, bd=0, **options)


def icon(parent, name, color=INK, bg=WHITE, size=18):
    #1. 按名称从图标表中取出对应字符。
    return tk.Label(parent, text=ICONS[name], font=("Segoe MDL2 Assets", -px(size)),
                    fg=color, bg=bg, padx=0, pady=0, bd=0)


def button(parent, title, command, bg=WHITE, color=INK, size=14, bold=False, symbol=None):
    """普通文本按钮和图标按钮共用鼠标反馈，支持键盘操作。"""
    #1. 图标和文字使用不同字体，共用点击和键盘操作。
    label = ICONS[symbol] if symbol else title
    face = ("Segoe MDL2 Assets", -px(size)) if symbol else font(size, bold)
    hover = "#326C5C" if bg == GREEN else "#E6EFE8"
    item = tk.Button(parent, text=label, command=command, font=face, bg=bg, fg=color,
                     activebackground=hover, activeforeground=color, cursor="hand2",
                     borderwidth=0, highlightthickness=0, relief="flat", overrelief="flat",
                     padx=0, pady=0, takefocus=True)
    item.bind("<Enter>", lambda event: item.config(fg="#488D79" if color != WHITE else "#D8F3E9"))
    item.bind("<Leave>", lambda event: item.config(fg=color))
    item.bind("<Return>", lambda event: item.invoke())
    return item


def set_pill(item, fill, color):
    """切换胶囊按钮的底色，保留圆角外部的背景。"""
    #1. 按钮的文字放在圆角图片正中间。
    if getattr(item, "fill_color", None) != fill:
        item.fill_color = fill
        item.base = rounded(px(item.pill_width), px(30), fill, 15)
        item.config(image=item.base, compound="center")
    #2. 选中状态保持到下次点击，鼠标离开不改变颜色。
    item.config(fg=color, activeforeground=color, activebackground=item["bg"])
    item.unbind("<Enter>")
    item.unbind("<Leave>")


def pill(parent, title, command, width, bg=WHITE):
    #1. 记录按钮宽度，切换选中状态时复用该尺寸。
    item = button(parent, title, command, bg, MUTED, 13, True)
    item.pill_width = width
    set_pill(item, bg, MUTED)
    return item


def shorten(value, limit):
    #1. 超长文字为省略号预留一个字符的位置。
    return value if len(value) <= limit else value[:limit - 1] + "…"


def make_modal(dialog, parent):
    """子弹窗关闭后，让上一级弹窗继续接收操作。"""
    #1. 让当前弹窗独占输入，关闭时恢复上一级窗口。
    dialog.grab_set()
    if isinstance(parent, tk.Toplevel):
        def restore(event):
            #1. 只在当前弹窗销毁时恢复父窗口的输入焦点。
            if event.widget == dialog and parent.winfo_exists():
                parent.grab_set()
        dialog.bind("<Destroy>", restore, add="+")
