"""在一个窗口内安排、查看和撤销会议室停用计划。"""

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from mysql.connector import Error

from data.database import get_rooms
from common.dialog_ui import RED, control, data_table, dialog_page, field, footer, panel
from common.display import px
from data.maintenance_store import add_block, get_blocks, revoke_block
from services.overview import default_period
from common.theme import GREEN, MUTED, WHITE, font, shorten, text


def open_maintenance(parent, conn, on_changed, selected=None):
    #1. 上方填写计划，下方显示停用历史与撤销操作。
    dialog, page, header = dialog_page(parent, "维护与清洁", "管理",
        "停用期间暂停预约。已有会议需先改期，撤销后保留记录。", 1010, 658)
    form = panel(page, 181)
    first = tk.Frame(form, bg=WHITE)
    first.pack(fill="x")
    second = tk.Frame(form, bg=WHITE)
    second.pack(fill="x", pady=(px(14), 0))
    actions, status = footer(page)
    content = panel(page, gap=3)
    text(content, "停用计划与历史", 16, GREEN, WHITE, True).pack(anchor="w", pady=(0, px(8)))
    grid = tk.Frame(content, bg=WHITE)
    grid.pack(fill="both", expand=True)
    table = data_table(grid, ("会议室", "位置", "日期", "停用时段", "类型", "原因", "状态"),
                       (125, 120, 103, 120, 60, 185, 78))
    rooms = []
    records = {}

    def dropdown(parent, title, width, values):
        #1. 用只读下拉框限定可选范围。
        group = tk.Frame(parent, bg=WHITE)
        group.pack(side="left", padx=(0, px(14)))
        text(group, title, 13, MUTED).pack(anchor="w", pady=(0, px(6)))
        box = ttk.Combobox(group, width=width, state="readonly", values=values, font=font(14))
        box.pack()
        return box

    #2. 初始化会议室、类型和默认时段。
    room_box = dropdown(first, "会议室与位置", 28, ())
    kind = dropdown(first, "停用类型", 8, ("维护", "清洁"))
    kind.current(0)
    day = field(first, "日期（年-月-日）", 152)
    start = field(first, "开始时间", 102)
    end = field(first, "结束时间", 102, gap=0)
    for entry, value in zip((day, start, end), default_period()):
        entry.insert(0, value)
    reason = field(second, "停用原因（必填）", 0)

    def refresh(message=""):
        #1. 先记住当前房间编号，避免刷新后选到其他房间。
        nonlocal rooms
        index = room_box.current()
        wanted = rooms[index]["id"] if index >= 0 else selected
        try:
            rooms_now = get_rooms(conn)
            plans = get_blocks(conn)
        except Error:
            status.config(text=message + "读取计划失败，请刷新。", fg=RED)
            return
        rooms = rooms_now
        room_box.config(values=[f"{r['id']} · {r['name']} / {r['location']}" for r in rooms])
        room_box.set("")
        if rooms:
            room_box.current(next((i for i, r in enumerate(rooms) if r["id"] == wanted), 0))
        #2. 清除旧索引，重建行号与计划的对应关系。
        records.clear()
        table.delete(*table.get_children())
        now = datetime.now()
        for plan in plans:
            row = str(plan["id"])
            records[row] = plan
            state = plan["status"]
            #3. 仅在展示时区分已结束和已安排，保留原始记录。
            if state == "生效":
                end_time = datetime.strptime(plan["end_time"], "%H:%M").time()
                state = "已结束" if datetime.combine(plan["meeting_date"], end_time) <= now else "已安排"
            values = (shorten(plan["name"], 8), shorten(plan["location"], 8), plan["meeting_date"],
                      plan["start_time"] + "–" + plan["end_time"], plan["kind"],
                      shorten(plan["reason"], 12), state)
            table.insert("", "end", iid=row, values=values,
                         tags=("推荐" if state == "已安排" else "浅色",))
        status.config(text=message or "双击查看完整原因。选中未结束的计划可撤销。", fg=GREEN)

    def save():
        #1. 检查下拉框选择，再按对应的会议室编号提交计划。
        index = room_box.current()
        if index < 0:
            status.config(text="请先添加并选择会议室。", fg=RED)
            return
        try:
            add_block(conn, rooms[index]["id"], day.get(), start.get(), end.get(),
                      kind.get(), reason.get())
        except ValueError as error:
            messagebox.showwarning("未添加停用计划", str(error), parent=dialog)
            return
        except Error:
            status.config(text="保存失败，请检查数据库连接。", fg=RED)
            return
        #2. 保存成功后再清空原因，并更新可预约房间。
        reason.delete(0, "end")
        refresh("已安排停用，预约时将自动避开该时段。")
        on_changed()

    def describe(plan):
        #1. 拼接完整地点、起止时间和原因，供详情和撤销确认共用。
        return (f"{plan['name']} · {plan['location']}\n{plan['meeting_date']}   "
                f"{plan['start_time']}–{plan['end_time']}\n{plan['kind']}：{plan['reason']}")

    def details(event):
        #1. 双击有效数据行时显示未截断的原因。
        row = table.identify_row(event.y)
        if row:
            messagebox.showinfo("计划详情", describe(records[row]), parent=dialog)

    def revoke():
        #1. 先检查选中行和计划状态，再请用户核对待撤销的计划。
        if not table.selection():
            status.config(text="请先选择一条计划。", fg=RED)
            return
        row = table.selection()[0]
        if table.set(row, "状态") != "已安排":
            status.config(text="已结束或已撤销的计划仅供查看。", fg=RED)
            return
        if not messagebox.askyesno("撤销停用计划", describe(records[row]) + "\n\n确认恢复预约？",
                                   parent=dialog, default=messagebox.NO):
            return
        try:
            #2. 数据库再次核实计划是否有效且尚未结束。
            changed = revoke_block(conn, int(row))
        except Error:
            status.config(text="撤销失败，请检查数据库连接。", fg=RED)
            return
        refresh("已撤销停用计划。" if changed else "计划已结束或已撤销。")
        on_changed()

    #3. 绑定查看详情、安排停用和撤销操作，再加载数据。
    table.bind("<Double-1>", details)
    control(second, "安排停用", save, "主操作", 112)
    control(actions, "撤销计划", revoke, "警示", 108)
    control(header, "刷新", refresh)
    refresh()
    return dialog
