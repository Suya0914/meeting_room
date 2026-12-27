"""二级窗口的公共组件：标题栏、圆角区域、输入框和数据表。"""

import tkinter as tk
from tkinter import ttk

from common.landscape import landscape
from common.display import center, put, px
from common.theme import (
    FIELD, GREEN, INK, MUTED, PAPER, WHITE, artwork, button, card, font, icon,
    make_modal, rounded, text,
)

MINT = "#DFEEE6"
PINK = "#F5E2DC"
PLUM = "#E2EBEB"
RED = "#A34F3F"


def dialog_page(window, title, symbol, hint, width, height, fixed=False):
    """窗口尺寸相对于屏幕计算，所有页面共用同样的标题和留白。"""
    #1. 将窗口放在父窗口中央，关闭后恢复上一级操作。
    dialog = tk.Toplevel(window, bg=PAPER)
    dialog.title(title)
    dialog.transient(window)
    center(dialog, width, height, window)
    if fixed:
        dialog.resizable(False, False)
    else:
        dialog.minsize(min(px(900), window.winfo_screenwidth()-px(36)),
                       min(px(580), window.winfo_screenheight()-px(100)))
    dialog.bind("<Escape>", lambda e: dialog.destroy())
    make_modal(dialog, window)

    #2. 左边为页面标题和说明，右边留给常用操作。
    landscape(dialog)
    page = tk.Frame(dialog, bg=PAPER)
    page.pack(fill="both", expand=True, padx=px(20), pady=px(16))
    header = tk.Frame(page, bg=PAPER, height=px(62))
    header.pack(fill="x", padx=px(4), pady=(0, px(10)))
    header.pack_propagate(False)
    bg = GREEN
    badge = card(header, bg, 16, shadow=False)
    badge.pack(side="left", padx=(0, px(14)))
    badge.config(width=px(48), height=px(48))
    icon(badge, symbol, WHITE, bg, 23).place(relx=.5, rely=.5, anchor="center")
    names = tk.Frame(header, bg=PAPER)
    names.pack(side="left")
    text(names, title, 23, INK, PAPER, True).pack(anchor="w")
    text(names, hint, 13, MUTED, PAPER).pack(anchor="w", pady=(px(3), 0))
    if fixed:
        image = artwork("room1" if symbol == "管理" else "room0", 82)
        picture = tk.Label(header, image=image, bg=PAPER, bd=0)
        picture.image = image
        picture.pack(side="right")
    return dialog, page, header


def panel(parent, height=0, gap=10, side="top", inset=18):
    """固定高度的条件区和随窗口伸缩的内容区共用同一种圆角卡片。"""
    #1. 固定筛选区高度，未指定高度的内容区随窗口伸缩。
    area = card(parent)
    area.config(height=px(height))
    area.pack(side=side, fill="x" if height else "both", expand=not height, pady=(0, px(gap)))
    inside = tk.Frame(area, bg=WHITE)
    put(inside, x=inset, y=14, relwidth=1, width=-2*inset, relheight=1, height=-34)
    return inside


def control(parent, title, command, style="普通", width=86, side="right"):
    """用颜色区分主操作、普通操作和需要谨慎的操作。"""
    #1. 根据操作类型选择配色，让保存和删除容易区分。
    colors = {"主操作": (GREEN, WHITE), "普通": (MINT, GREEN),
              "警示": (PINK, RED), "次要": ("#EAEDE7", INK)}
    bg, fg = colors[style]
    item = button(parent, title, command, parent["bg"], fg, 14, True)
    item.base = rounded(px(width), px(36), bg, 12)
    item.config(image=item.base, compound="center", activebackground=parent["bg"],
                activeforeground=fg, width=px(width), height=px(36))
    item.bind("<Enter>", lambda e: item.config(fg="#C8EADB" if fg == WHITE else INK))
    item.pack(side=side, padx=(px(8), 0))
    return item


def field(parent, title, width, variable=None, side="left", gap=14):
    """上方标签和下方输入框作为整体排版。"""
    #1. 将标签和输入框放在同一容器内，保证缩放时左右对齐。
    group = tk.Frame(parent, bg=WHITE, width=px(width), height=px(62))
    group.pack(side=side, padx=(0, px(gap)), fill="x", expand=not width)
    put(text(group, title, 13, MUTED), x=1, y=0)
    base = card(group, FIELD, 10, shadow=False)
    put(base, x=0, y=25, relwidth=1, height=37)
    entry = ttk.Entry(base, style="Plain.TEntry", font=font(15), textvariable=variable)
    put(entry, x=11, rely=.5, relwidth=1, width=-22, anchor="w")
    return entry


def equipment(parent, variables):
    """每个设备按钮对应一个布尔变量，选中时同时显示对勾和底色。"""
    #1. 每种设备各用一个布尔变量，互不影响。
    for name in ("投影仪", "音响", "白板"):
        flag = tk.BooleanVar(parent)
        variables[name] = flag
        item = tk.Checkbutton(parent, variable=flag, indicatoron=False, bd=0,
                              relief="flat", offrelief="flat", highlightthickness=0,
                              compound="center", font=font(14), cursor="hand2",
                              bg=WHITE, activebackground=WHITE, selectcolor=WHITE,
                              padx=0, pady=0, width=px(84), height=px(34))
        item.pack(side="left", padx=(0, px(8)))

        def paint(*args, widget=item, checked=flag, label=name):
            #1. 根据勾选状态同步更新对勾、文字和底色。
            color = MINT if checked.get() else FIELD
            widget.base = rounded(px(84), px(34), color, 12)
            widget.config(image=widget.base, text=("✓ " if checked.get() else "") + label,
                          fg=GREEN if checked.get() else MUTED)

        #2. 为每个复选框单独监听状态变化。
        flag.trace_add("write", paint)
        paint()
    return variables

def data_table(parent, columns, widths, first_title="", first_width=0, hidden=()):
    """保留原来的表格字段和行编号，需要时才显示滚动条。"""
    #1. 第一列可显示状态标记或会议室插图。
    visible = [name for name in columns if name not in hidden]
    table = ttk.Treeview(parent, columns=columns, displaycolumns=visible, selectmode="browse",
                         show="tree headings" if first_title else "headings", height=1)
    if first_title:
        table.heading("#0", text=first_title)
        table.column("#0", width=px(first_width), minwidth=px(first_width), stretch=False)
    for name, width in zip(columns, widths):
        table.heading(name, text=name)
        table.column(name, width=px(width), minwidth=px(width), anchor="center")
    table.tag_configure("浅色", background="#F5F7F2")
    table.tag_configure("取消", background="#FBF2EE", foreground="#96584D")
    table.tag_configure("推荐", background="#FFF0DE", foreground="#80461D")

    #2. 表格缩小时按需显示滚动条，滚动时保持标题可见。
    parent.rowconfigure(0, weight=1)
    parent.columnconfigure(0, weight=1)
    table.grid(row=0, column=0, sticky="nsew")
    vertical = ttk.Scrollbar(parent, orient="vertical", command=table.yview)
    horizontal = ttk.Scrollbar(parent, orient="horizontal", command=table.xview)

    def scroll(bar, start, end, row, column):
        #1. 内容能全部显示时隐藏滚动条，避免占用表格空间。
        bar.set(start, end)
        if float(start) <= 0 and float(end) >= 1:
            bar.grid_remove()
        else:
            bar.grid(row=row, column=column, sticky="nsew")

    table.configure(yscrollcommand=lambda a, b: scroll(vertical, a, b, 0, 1),
                    xscrollcommand=lambda a, b: scroll(horizontal, a, b, 1, 0))
    return table


def footer(parent):
    """固定底部操作区，提示文字和操作按钮放在同一行。"""
    #1. 将提示区和按钮区固定在窗口底部。
    bar = tk.Frame(parent, bg=PAPER, height=px(51))
    bar.pack(side="bottom", fill="x", padx=px(4))
    bar.pack_propagate(False)
    status = text(bar, "", 13, GREEN, PAPER, anchor="w", justify="left", wraplength=520)
    status.pack(side="left", fill="both", expand=True)
    return bar, status
