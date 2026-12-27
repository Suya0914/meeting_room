"""首页与管理页共用的推荐偏好和备选方案窗口。"""

import tkinter as tk
from tkinter import ttk, messagebox
from mysql.connector import Error

from services.alternatives import find_choices
from data.database import get_bookings, get_rooms
from data.maintenance_store import get_blocks
from common.dialog_ui import control, dialog_page, panel
from common.display import px
from services.recommend import STRATEGIES
from common.theme import GREEN, MUTED, WHITE, font, shorten, text


def strategy_bar(parent, initial=("座位优先", "")):
    """位置按关键词匹配，如“教学楼”。留空时按原匹配分排序。"""
    #1. 用两个独立变量记录推荐策略和地点，切换时保留输入。
    bar = tk.Frame(parent, bg=parent["bg"])
    mode = tk.StringVar(bar, value=initial[0])
    location = tk.StringVar(bar, value=initial[1])
    text(bar, "推荐策略", 13, MUTED, bar["bg"]).pack(side="left", padx=px(6))
    choice = ttk.Combobox(bar, values=STRATEGIES, textvariable=mode, width=9,
                          state="readonly", font=font(13))
    choice.pack(side="left")
    label = text(bar, "地点", 13, MUTED, bar["bg"])
    entry = ttk.Entry(bar, textvariable=location, width=9, font=font(13))

    def switch(*args):
        #1. 只有按位置排序时才需要填写地点关键词。
        if mode.get() == "位置优先":
            label.pack(side="left", padx=px(6))
            entry.pack(side="left")
            entry.focus_set()
        else:
            label.pack_forget()
            entry.pack_forget()

    #2. 监听策略变化，初始化时也要正确显示位置输入框。
    mode.trace_add("write", switch)
    switch()
    return bar, mode, location


def conflict_text(item):
    #1. 普通冲突显示占用时段，停用冲突还要说明类型和原因。
    period = f"{item['start_time']}–{item['end_time']}"
    if "kind" in item:
        return f"{period} {item['kind']}：{item['reason']}"
    return period + " 已有预约"


def offer_choices(parent, conn, room_id, period, people, required, preferences,
                  apply_choice, exclude_id=None, only_conflict=False):
    """点击方案只回填。用户再次确认时，仍由数据库事务核验。"""
    #1. 读取最新预约和停用计划，再为当前会议生成备选方案。
    try:
        conflict, choices = find_choices(get_rooms(conn), get_bookings(conn), get_blocks(conn),
                                         room_id, period, people, required, *preferences, exclude_id)
    except Error:
        messagebox.showerror("备选方案", "读取会议室日程失败，请刷新后重试。", parent=parent)
        return
    #2. 自动提示只处理冲突，手动查询则允许主动换房。
    if only_conflict and not conflict:
        return
    day, start, end = period
    title = conflict_text(conflict) if conflict else "保留人数、设备和会议时长"
    if not choices:
        messagebox.showinfo("暂无备选方案", title + "\n原时段没有其他合适房间，原会议室也没有合适的当日时段。"
                            "\n请调整日期或预约条件。", parent=parent)
        return
    #3. 在同一窗口列出换房和改期选项。
    dialog, page, header = dialog_page(parent, "备选方案", "日期",
        f"{day}   {start:%H:%M}–{end:%H:%M}   ·   {people} 人   ·   {preferences[0]}", 654, 432, fixed=True)
    body = panel(page, gap=0)
    text(body, shorten(title, 40), 14, GREEN, WHITE, True).pack(anchor="w", pady=px(5))

    def choose(room, slot):
        #1. 关闭选择窗口，将方案交给原表单，等待用户确认。
        dialog.destroy()
        apply_choice(room, slot)

    #4. 将每一行的按钮绑定到本行方案，避免都选中最后一条。
    for room, slot in choices:
        row = tk.Frame(body, bg=WHITE)
        row.pack(fill="x", pady=px(9))
        kind = "换时段" if room["id"] == room_id else "换房间"
        control(row, "选用", lambda r=room, s=slot: choose(r, s), "主操作", 78)
        text(row, f"{kind}    {slot[1]:%H:%M}–{slot[2]:%H:%M}    {shorten(room['name'], 16)}",
             15, GREEN, WHITE, True).pack(anchor="w")
        text(row, f"{shorten(room['location'], 18)}   ·   {room['capacity']} 座   ·   "
                  + shorten(room["equipment"] or "无设备", 14), 13, MUTED).pack(anchor="w")
    text(body, "选用后会填入表单，核对后再确认保存。", 13, MUTED).pack(anchor="w", pady=px(5))
