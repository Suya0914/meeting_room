"""预约记录窗口，查看预约，修改或取消尚未开始的会议。"""

import tkinter as tk
from tkinter import messagebox, ttk

from mysql.connector import Error

from services.booking import ACTIVE, filter_bookings
from services.attendance import EARLY_MINUTES, GRACE_MINUTES
from data.attendance_store import check_in
from ui.booking_form import open_booking_form
from data.database import cancel_booking, get_bookings, get_editable_booking, get_room
from common.dialog_ui import control, data_table, dialog_page, field, footer, panel
from common.display import put, px
from common.theme import GREEN, INK, MUTED, PAPER, WHITE, font, rounded, shorten, text


def show_bookings(table, bookings):
    """刷新表格，每条预约显示一行。"""
    #1. 清除界面上的旧行，避免连续刷新时出现重复记录。
    for row in table.get_children():
        table.delete(row)

    #2. 合并起止时间，按表头顺序排列各个字段。
    for i, booking in enumerate(bookings):
        period = f"{booking['start_time']}–{booking['end_time']}"
        values = (
            booking["id"], booking["subject"], booking["room_name"], booking["location"],
            booking["meeting_date"], period, booking["participants"],
            booking["required_equipment"] or "无", booking["status"],
        )
        #3. 同一间会议室可以有多场会议，所以行标识要使用预约编号。
        state = booking["status"]
        tag = "取消" if state not in ACTIVE else ("浅色" if i % 2 else "普通")
        table.insert("", "end", iid=str(booking["id"]), values=values, tags=(tag,),
                     text="  " + ("历史预约" if state == "已预约" else state), image=table.dots[state])


def open_booking_list(window, conn, on_changed, preferences=("座位优先", "")):
    """查看全部预约，修改或取消后通知主窗口重新查询可用会议室。"""
    #1. 右上角显示全校预约概况，筛选时只改变下方列表。
    dialog, page, header = dialog_page(window, "预约记录", "记录",
        f"会前 {EARLY_MINUTES} 分钟开放签到，开始后 {GRACE_MINUTES} 分钟或会议结束时截止，以较早者为准。", 1150, 748)
    overview = text(header, "", 14, GREEN, PAPER, True)
    control(header, "关闭", dialog.destroy, "次要", 72)
    overview.pack(side="right", padx=px(12))

    #2. 把筛选条件集中在白色卡片里。
    filters = panel(page, 98)
    keyword_entry = field(filters, "会议主题", 0)
    day_entry = field(filters, "会议日期（年-月-日）", 198)
    group = tk.Frame(filters, bg=WHITE, width=px(150), height=px(62))
    group.pack(side="left", padx=(0, px(12)))
    put(text(group, "预约状态", 13, MUTED), x=1, y=0)
    status_box = ttk.Combobox(group, values=("全部", "未签到", "已签到", "已取消", "未签到释放", "历史预约"),
                              state="readonly", font=font(14))
    put(status_box, y=25, relwidth=1, height=37)
    status_box.current(0)
    tools = tk.Frame(filters, bg=WHITE)
    tools.pack(side="right", anchor="s", pady=(0, px(2)))

    #3. 固定底部操作区，数据较多时仅滚动列表。
    bar, status = footer(page)
    content = panel(page, gap=4)
    top = tk.Frame(content, bg=WHITE)
    top.pack(fill="x", pady=(0, px(10)))
    title = text(top, "全部预约", 17, INK, WHITE, True)
    title.pack(side="left")
    body = tk.Frame(content, bg=WHITE)
    body.pack(fill="both", expand=True)

    #4. 第一列用彩色圆点和文字显示状态，原始状态值保留给取消校验。
    columns = ("预约编号", "会议主题", "会议室", "位置", "日期", "时段", "人数", "所需设备", "状态")
    widths = (68, 148, 108, 98, 105, 110, 54, 143, 0)
    table = data_table(body, columns, widths, "状态", 116, hidden=("状态",))
    table.dots = {"未签到": rounded(px(11), px(11), "#6083A1", 6),
                  "已签到": rounded(px(11), px(11), "#50A581", 6),
                  "未签到释放": rounded(px(11), px(11), "#DDA259", 6),
                  "已预约": rounded(px(11), px(11), "#50A581", 6),
                  "已取消": rounded(px(11), px(11), "#D98794", 6)}
    table.heading("预约编号", text="编号")

    def selected_info(event):
        #1. 选中后在操作区显示编号和主题摘要，避免修改错行。
        rows = table.selection()
        if rows:
            row = rows[0]
            subject = shorten(table.set(row, "会议主题"), 26)
            item = next(b for b in all_bookings if b["id"] == int(row))
            #2. 区分签到时间、释放原因和升级前的历史预约。
            detail = item["status"]
            if item["checked_at"]:
                detail = f"签到时间 {item['checked_at']}"
            elif item["released_at"]:
                detail = f"{item['released_at']} 释放 · {item['release_reason']}"
            elif detail == "已预约":
                detail = "升级前的历史预约，无签到记录"
            status.config(text=f"编号 {row} · {subject}\n{detail}", fg=GREEN)

    table.bind("<<TreeviewSelect>>", selected_info)

    #5. 保存本窗口最近一次读取的完整列表，反复筛选时复用它。
    all_bookings = None

    def apply_filters(notice=""):
        #1. 读取界面上的三个条件，交给 Python 函数筛选。
        if all_bookings is None:
            status.config(text="预约记录尚未加载，请点击刷新。", foreground="#B42318")
            return
        try:
            state = status_box.get()
            if state == "历史预约":
                state = "已预约"
            result = filter_bookings(all_bookings, keyword_entry.get(), day_entry.get(), state)
        except ValueError as error:
            title.config(text="预约清单")
            show_bookings(table, [])
            status.config(text=notice + str(error), foreground="#B42318")
            day_entry.focus_set()
            return

        #2. 只更新表格显示，区分没有预约和没有匹配结果。
        show_bookings(table, result)
        title.config(text=f"预约清单   ·   {len(result)} 条")
        if not all_bookings:
            message = "暂无预约记录。请在首页选择会议室并点击“确认预约”。"
        elif not result:
            message = "没有符合条件的预约，请调整条件或点击重置。"
        else:
            message = f"共 {len(all_bookings)} 条预约，当前显示 {len(result)} 条。"
        status.config(text=notice + message, foreground="#41695E")

    def reset_filters():
        #1. 清空关键词和日期，将状态恢复为“全部”。
        keyword_entry.delete(0, tk.END)
        day_entry.delete(0, tk.END)
        status_box.current(0)
        #2. 重新显示完整列表。
        apply_filters()

    def refresh(notice=""):
        #1. 用 nonlocal 更新外层窗口里的完整列表。
        nonlocal all_bookings
        try:
            all_bookings = get_bookings(conn)
            states = [item["status"] for item in all_bookings]
            overview.config(text=f"已签到 {states.count('已签到')}  ·  主动取消 {states.count('已取消')}  ·  "
                                 f"超时释放 {states.count('未签到释放')}")
        except Error:
            overview.config(text="")
            all_bookings = None
            show_bookings(table, [])
            status.config(text=notice + "读取预约失败，请重试。", foreground="#B42318")
            return
        #2. 刷新、修改或取消后，继续按当前条件筛选。
        apply_filters(notice)

    def edit_selected():
        #1. 从表格取得预约编号，不能用会议室编号代替。
        selected = table.selection()
        if not selected:
            status.config(text="请先选中一条预约记录。", foreground="#B42318")
            return

        #2. 重新读取原预约和对应的会议室，已开始或已取消的预约不能修改。
        try:
            original = get_editable_booking(conn, int(selected[0]))
            if original is None:
                refresh("仅能修改尚未开始且未签到的预约。\n")
                return
            room = get_room(conn, original["room_id"])
        except Error:
            status.config(text="读取预约信息失败，请刷新后重试。", foreground="#B42318")
            return
        if room is None:
            refresh("找不到原会议室，请重新查询。\n")
            return

        #3. 保存后重新选中原编号，并通知主窗口更新空闲时段和推荐分。
        def after_edit(booking_id, booking):
            #1. 按当前条件重新筛选，修改后的记录仍可见时恢复选中状态。
            refresh(f"已修改编号 {booking_id} 的预约，会议日期为 {booking['meeting_date']}。\n")
            row = str(booking_id)
            if table.exists(row):
                table.selection_set(row)
                table.see(row)
            on_changed()

        #4. 复用预约表单，将原人数、设备、主题和时段带入。
        devices = original["required_equipment"].split("、")
        open_booking_form(dialog, conn, room, original["participants"], devices, after_edit, original=original, preferences=preferences)

    def confirm_cancel():
        #1. 取得选中行的预约编号，排除没有选中和已经取消的情况。
        selected = table.selection()
        if not selected:
            status.config(text="请先选中一条预约记录。", foreground="#B42318")
            return
        row = selected[0]
        if table.set(row, "状态") != "未签到":
            status.config(text="仅能取消尚未开始且未签到的预约。", foreground="#41695E")
            return

        #2. 显示会议主题、地点和时段，方便用户核对。
        subject = table.set(row, "会议主题")
        room = table.set(row, "会议室")
        location = table.set(row, "位置")
        day = table.set(row, "日期")
        period = table.set(row, "时段")
        confirmed = messagebox.askyesno(
            "确认取消预约",
            f"确定取消编号 {row} 的预约「{subject}」吗？\n"
            f"{room}（{location}）\n{day}  {period}\n\n取消后将释放该时段，保留预约记录。",
            parent=dialog, default=messagebox.NO,
        )
        if not confirmed:
            return

        #3. 让数据库在更新时核对状态和开始时间，以免误报取消成功。
        try:
            cancelled = cancel_booking(conn, int(row))
        except Error:
            status.config(text="取消预约失败，请刷新后重试。", foreground="#B42318")
            return

        #4. 刷新预约记录，再按主窗口原有的条件重新查询空闲会议室。
        if cancelled:
            refresh(f"已取消编号 {row} 的预约。\n")
        else:
            refresh("未能取消：会议已开始或预约记录已变更。\n")
        on_changed()

    def sign_selected():
        #1. 通过选中行的预约编号定位原记录，避免给同一房间的其他会议签到。
        rows = table.selection()
        if not rows:
            status.config(text="请先选择一条未签到的预约。", fg="#B42318")
            return
        row = rows[0]
        item = next(b for b in all_bookings if b["id"] == int(row))
        #2. 将原记录交给签到模块复核，操作完成后同步列表和首页。
        try:
            check_in(conn, item)
        except ValueError as error:
            refresh()
            status.config(text=str(error), fg="#B42318")
        except Error:
            status.config(text="签到失败，请刷新后重试。", fg="#B42318")
            return
        else:
            refresh(f"编号 {row} 签到成功。\n")
        on_changed()

    dialog.refresh_bookings = refresh
    control(top, "会议签到", sign_selected, "主操作", 108)
    #6. 筛选、刷新和单条记录的操作各自就近放置。
    control(tools, "筛选", apply_filters, "主操作")
    control(tools, "重置", reset_filters, "次要", 74)
    for entry in (keyword_entry, day_entry):
        entry.bind("<Return>", lambda event: apply_filters())
    status_box.bind("<<ComboboxSelected>>", lambda event: apply_filters())
    control(top, "刷新", refresh, width=74)
    control(bar, "修改预约", edit_selected, "主操作", 112)
    control(bar, "取消预约", confirm_cancel, "警示", 112)
    table.bind("<Double-1>", lambda e: edit_selected() if table.identify_row(e.y) else None)
    refresh()
