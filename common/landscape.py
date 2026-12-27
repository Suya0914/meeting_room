"""为不同页面铺设同一幅山水画；只处理背景，不改变表单和业务数据。"""

import tkinter as tk
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageTk
from common.display import px

ASSETS = Path(__file__).resolve().parents[1] / "assets"


@lru_cache(maxsize=1)
def load_ink():
    #1. 只读一次本地素材，后续窗口共用。
    return Image.open(ASSETS / "mountains.jpg").convert("RGB"), Image.open(ASSETS / "sun.png").convert("RGBA")


def landscape(page, home=False):
    """按窗口大小重新铺图，落日的位置跟着标题栏移动。"""
    #1. 在布局完成后按页面实际尺寸生成背景。
    def resize(event):
        #1. 只处理页面本身的尺寸变化，不响应子控件移动。
        if event.widget != page or min(event.width, event.height) < 20:
            return
        size = (event.width, event.height)
        if getattr(page, "paper_size", None) == size:
            return
        page.paper_size = size
        mountains, sun = load_ink()
        paper = mountains.resize(size, Image.Resampling.BILINEAR)
        #2. 首页留出右侧表单，其他窗口在标题旁保留一枚小落日。
        diameter = px(60 if home else 43)
        disk = sun.resize((diameter, diameter), Image.Resampling.LANCZOS)
        x = size[0] - px(460) if home else int(size[0]*.57)
        y = px(69 if home else 34)
        paper.paste(disk, (x, y), disk)
        page.paper = paper
        page.after_idle(lambda: paint(page, page))

    page.bind("<Configure>", resize, add="+")


def crop(widget, page):
    #1. 以页面左上角为原点，裁出当前控件下方的那块画面。
    x = y = 0
    current = widget
    while current != page:
        x += current.winfo_x()
        y += current.winfo_y()
        current = current.master
    return page.paper.crop((x, y, x + widget.winfo_width(), y + widget.winfo_height()))


def paint(widget, page):
    """Tkinter 不能直接设置透明背景，使用同位置的山水切片衔接各个区域。"""
    if not widget.winfo_exists() or not hasattr(page, "paper"):
        return
    if not hasattr(widget, "ink_bound") and not isinstance(widget, tk.Canvas):
        widget.ink_bound = True
        def repaint(event):
            #1. 仅当控件自身的位置或尺寸变化时更新其背景。
            if event.widget == widget and widget != page:
                paint(widget, page)
        widget.bind("<Configure>", repaint, add="+")
    if min(widget.winfo_width(), widget.winfo_height()) <= 1:
        return
    key = (page.paper_size, widget.winfo_x(), widget.winfo_y(),
           widget.winfo_width(), widget.winfo_height())
    if getattr(widget, "last_paint", None) == key:
        return
    widget.last_paint = key
    #1. 卡片自己绘制圆角，画面只从圆角和缝隙中露出。
    if isinstance(widget, tk.Canvas):
        if hasattr(widget, "fill_color"):
            widget.paper_image = ImageTk.PhotoImage(crop(widget, page))
            widget.delete("山水")
            widget.create_image(0, 0, anchor="nw", image=widget.paper_image, tags="山水")
            widget.tag_lower("山水")
        return

    #2. 空白布局框下铺同一幅画，其余背景色表示控件有意使用独立底色。
    if isinstance(widget, (tk.Frame, tk.Toplevel)):
        if widget != page and (isinstance(widget, tk.Toplevel) or widget["bg"] != page["bg"]):
            return
        if not hasattr(widget, "wall") or not widget.wall.winfo_exists():
            widget.wall = tk.Label(widget, bd=0, padx=0, pady=0)
            widget.wall.place(x=0, y=0, relwidth=1, relheight=1)
            widget.wall.lower()
        widget.wall.image = ImageTk.PhotoImage(crop(widget, page))
        widget.wall.config(image=widget.wall.image)
        for child in widget.winfo_children():
            if child != widget.wall:
                paint(child, page)


def card_background(area):
    """翻页或筛选新建的卡片，也要补上圆角外面的背景。"""
    #1. 沿父容器查找已有山水图的页面，保持卡片边缘的背景连续。
    parent = area.master
    while isinstance(parent, tk.Frame) and not hasattr(parent, "paper"):
        parent = parent.master
    if hasattr(parent, "paper") and area["bg"] == parent["bg"]:
        paint(area, parent)
