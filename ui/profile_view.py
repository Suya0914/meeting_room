"""本机资料卡和启动窗口，显示名只用于本机展示。"""

import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from ui.dashboard_cards import action
from common.landscape import landscape
from common.display import center, put
from common.theme import FIELD, GREEN, INK, MUTED, PAPER, WHITE, artwork, button, card, font, make_modal, text

NAME_FILE = Path(__file__).resolve().parents[1] / "显示名.txt"


def ask_value(window, title, hint, initial="", password=False):
    """输入显示名或数据库密码；只有显示名会被保存。"""
    #1. 创建居中的中文输入窗口。
    dialog = tk.Toplevel(window)
    dialog.title(title)
    dialog.configure(bg=PAPER)
    dialog.resizable(False, False)
    center(dialog, 464, 298, window)
    if window.winfo_viewable():
        dialog.transient(window)
    landscape(dialog)
    area = card(dialog)
    put(area, x=24, y=39, width=416, height=236)
    picture = artwork("campus" if password else "avatar", 58 if password else 43)
    put(tk.Label(area, image=picture, bd=0, bg=WHITE), x=26, y=42, anchor="w")
    put(text(area, title, 20, INK, WHITE, True), x=94, y=26)
    label = text(area, hint, 14, MUTED)
    put(label, x=28, y=78)
    box = card(area, FIELD, 12, shadow=False)
    put(box, x=28, y=108, width=360, height=40)
    entry = tk.Entry(box, font=font(15), show="*" if password else "", bd=0, bg=FIELD, fg=INK)
    put(entry, x=12, rely=.5, relwidth=1, width=-24, anchor="w")
    entry.insert(0, initial)
    entry.select_range(0, "end")
    result = None

    def confirm():
        nonlocal result
        #1. 显示名去掉两侧空格，密码原样传给连接函数。
        value = entry.get() if password else entry.get().strip()
        if not password and not 1 <= len(value) <= 12:
            label.config(text="请输入 1 至 12 个字符的显示名。", fg="#A04351")
            return
        result = value
        dialog.destroy()

    #2. 回车确认，按退出键或关闭窗口时返回空值。
    put(action(area, "取消", dialog.destroy, FIELD, GREEN), x=168, y=170, width=100, height=39)
    put(action(area, "连接" if password else "保存", confirm), x=280, y=170, width=108, height=39)
    dialog.bind("<Return>", lambda event: confirm())
    dialog.bind("<Escape>", lambda event: dialog.destroy())
    make_modal(dialog, window)
    entry.focus_set()
    dialog.wait_window()
    return result


def profile_card(parent, window):
    #1. 从本机读取上次的显示名，首次使用时显示默认名称。
    try:
        name = NAME_FILE.read_text(encoding="utf-8").strip()[:12] or "校园用户"
    except (OSError, UnicodeError):
        name = "校园用户"
    area = card(parent)
    put(area, x=0, y=0, relwidth=1, height=76)
    picture = artwork("avatar", 44)
    avatar = tk.Label(area, image=picture, bd=0, bg=WHITE, cursor="hand2")
    avatar.image = picture
    put(avatar, x=21, y=13)
    display = text(area, name, 16, INK, WHITE, True)
    put(display, x=78, y=10)
    activity = text(area, "正在加载今日预约", 12, MUTED)
    put(activity, x=78, y=39)

    #2. 左下角头像和右侧编辑按钮共用同一个函数。
    def edit():
        #1. 用户确认后才写入本机文件，写入成功再更新资料卡。
        value = ask_value(window, "本机资料", "显示名仅在本机展示，不影响预约记录。", display["text"])
        if value is None:
            return
        try:
            NAME_FILE.write_text(value, encoding="utf-8")
        except OSError:
            messagebox.showerror("保存失败", "请检查项目文件夹是否可写。", parent=window)
            return
        display.config(text=value)

    avatar.bind("<Button-1>", lambda event: edit())
    put(button(area, "", edit, color=GREEN, symbol="编辑", size=16), x=278, y=20, width=30, height=30)
    return activity, edit
