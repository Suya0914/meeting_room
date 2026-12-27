"""校园会议室工作台：连接导航、房间卡片和快捷预约表单。"""

import tkinter as tk
from datetime import date
from tkinter import messagebox

from mysql.connector import Error

from services import attendance
from data.attendance_store import released_count, release_overdue
from services.booking import validate_booking
from ui.choice_view import conflict_text, offer_choices, strategy_bar
from data.maintenance_store import get_blocks
from ui.maintenance_view import open_maintenance
from ui.booking_list import open_booking_list
from ui.dashboard_cards import (
    booking_digest, create_week_chart, navigation, room_card, summary_cards,
)
from data.database import add_booking, get_bookings, get_rooms
from services.overview import daily_bookings, default_period, room_options, weekly_data
from ui.profile_view import profile_card
from ui.quick_form import create_quick_form, read_filters
from ui.room_form import open_room_form
from ui.stats_view import open_stats
from common.landscape import landscape
from common.display import center, put, px
from common.theme import GREEN, INK, MUTED, PAPER, WHITE, button, card, pill, set_pill, shorten, text


def monitor_attendance(window, conn, refresh):
    """Tkinter 事件循环运行时定期补查，退出程序后由下一次启动补查。"""
    #1. 其他窗口查询或另一台客户端也可能先完成补查，不能只看本次更新行数。
    last_count = released_count(conn)

    def refresh_dialogs(parent):
        #1. 逐层查找已打开的子窗口，只通知注册过刷新函数的页面。
        for child in parent.winfo_children():
            if child.winfo_class() == "Toplevel":
                if hasattr(child, "refresh_bookings"):
                    child.refresh_bookings()
                refresh_dialogs(child)

    def tick():
        #1. 先释放超时预约，再检查累计释放数是否变化。
        nonlocal last_count
        try:
            release_overdue(conn)
            current = released_count(conn)
            if current != last_count:
                last_count = current
                refresh()
                #2. 子窗口可注册刷新函数，联动更新已打开的列表和统计。
                refresh_dialogs(window)
        except Error:
            refresh()
        finally:
            #3. 不论检查是否成功，都安排下一次检查。
            window.after(attendance.POLL_SECONDS * 1000, tick)

    #2. 首次延时检查由首页发起，后续由定时回调安排。
    window.after(attendance.POLL_SECONDS * 1000, tick)


def create_workspace(window):
    """窗口较小时给整个工作台加滚动条，避免截掉表单和图表。"""
    #1. 三栏布局需要一定的最小内容尺寸。
    center(window, 1340, 886)
    window.minsize(px(900), px(570))
    canvas = tk.Canvas(window, bg=PAPER, highlightthickness=0)
    canvas.grid(row=0, column=0, sticky="nsew")
    window.rowconfigure(0, weight=1)
    window.columnconfigure(0, weight=1)
    vertical = tk.Scrollbar(window, command=canvas.yview)
    horizontal = tk.Scrollbar(window, orient="horizontal", command=canvas.xview)
    canvas.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    page = tk.Frame(canvas, bg=PAPER)
    landscape(page, home=True)
    item = canvas.create_window(0, 0, window=page, anchor="nw")

    #2. 窗口放大后同步扩展内容，不再需要时隐藏滚动条。
    def resize(event):
        #1. 内容至少保留三栏所需的宽度，较小的窗口通过滚动条查看。
        width, height = max(px(1150), event.width), max(px(824), event.height)
        canvas.itemconfigure(item, width=width, height=height)
        canvas.configure(scrollregion=(0, 0, width, height))
        if event.width < width:
            horizontal.grid(row=1, column=0, sticky="ew")
        else:
            horizontal.grid_remove()
        if event.height < height:
            vertical.grid(row=0, column=1, sticky="ns")
        else:
            vertical.grid_remove()

    canvas.bind("<Configure>", resize)
    window.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-int(e.delta/120), "units"))
    return page


def create_dashboard(window, conn, open_management):
    #1. 左侧导航固定，中间随窗口伸缩，右侧留给预约表单和记录卡片。
    page = create_workspace(window)
    center = tk.Frame(page, bg=PAPER)
    put(center, x=110, y=20, relwidth=1, width=-479, relheight=1, height=-40)
    side = tk.Frame(page, bg=PAPER)
    put(side, relx=1, x=-20, y=24, width=328, relheight=1, height=-44, anchor="ne")
    activity, edit_profile = profile_card(side, window)
    digest = card(side)
    put(digest, x=0, y=596, relwidth=1, relheight=1, height=-596)
    put(text(center, "校园会议室预约", 31, "#292B26", PAPER, True), x=9, y=0)
    connection = text(center, "正在连接", 13, MUTED, PAPER)
    put(connection, relx=1, x=-112, y=18, anchor="ne")
    period_label = text(center, "", 14, MUTED, PAPER)
    put(period_label, x=10, y=49)
    bar, mode, location = strategy_bar(center)
    put(bar, relx=1, x=-12, y=41, anchor="ne")
    metrics = tk.Frame(center, bg=PAPER)
    put(metrics, x=0, y=82, relwidth=1, height=82)
    numbers = summary_cards(metrics)
    put(text(center, "会议室一览", 19, INK, PAPER, True), x=10, y=181)
    grid = tk.Frame(center, bg=PAPER)
    put(grid, x=0, y=226, relwidth=1, height=332)
    chart = tk.Frame(center, bg=PAPER)
    put(chart, x=0, y=570, relwidth=1, relheight=1, height=-570)
    update_chart = create_week_chart(chart, lambda: open_stats(window, conn))

    #2. 保存本窗口的原始数据。选中、翻页和切换分类都不需要访问数据库。
    rooms, bookings, blocks = [], [], []
    selected = None
    manual_choice = False
    category = "全部"
    page_index = 0
    tabs = {}
    pending = None
    connected = False

    def choose(room_id):
        #1. 记住用户的手动选择，避免重绘时跳回首选房间。
        nonlocal selected, manual_choice
        selected, manual_choice = room_id, True
        render()

    def change_page(step):
        #1. 翻页后取消上一页的手动选择。
        nonlocal page_index, manual_choice
        manual_choice = False
        page_index += step
        render()

    def filter_cards(name):
        #1. 切换分类时从第一页重新显示。
        nonlocal category, page_index, manual_choice
        category, page_index, manual_choice = name, 0, False
        render()

    def show_records():
        #1. 将当前推荐偏好传给预约记录，改期时沿用该偏好。
        open_booking_list(window, conn, refresh, (mode.get(), location.get()))

    def show_help():
        #1. 说明选房、备选、维护和签到的操作顺序。
        messagebox.showinfo("使用帮助",
            "1. 在右侧填写日期、时间、人数和设备，系统会自动更新推荐。\n\n"
            "2. 均衡使用优先选择所选日及前六天预约分钟数较少的房间。位置优先可填楼名，留空按匹配分排序。\n\n"
            "3. 选中房间后，点“备选方案”可换房或换时段。核对后点击“确认预约”。\n\n"
            "4. 在“维护与清洁”安排停用。若影响已有会议，请先到“预约记录”改期。\n\n"
            "5. 在“预约记录”选中会议，按提示点击“会议签到”。超时未签到将释放，关闭程序期间在下次启动补查。", parent=window)

    def render():
        nonlocal selected, page_index, pending, manual_choice
        #1. 输入变化时先清理旧结果，不把上一个时段的推荐用于当前预约。
        if pending is not None:
            window.after_cancel(pending)
            pending = None
        for child in grid.winfo_children():
            if child != getattr(grid, "wall", None):
                child.destroy()
        for name, tab in tabs.items():
            set_pill(tab, GREEN if name == category else WHITE, WHITE if name == category else MUTED)
        try:
            if not connected:
                raise ValueError("数据未加载，请点击刷新。")
            period, people, required = read_filters(fields, devices)
        except ValueError as error:
            for label in numbers:
                label.config(text="—")
            selected_label.config(text="等待有效的预约条件")
            period_label.config(text="请在右侧调整预约条件")
            pager.config(text="—")
            put(text(grid, str(error), 15, MUTED, PAPER), relx=.5, rely=.5, anchor="center")
            notify(str(error), True)
            previous.config(state="disabled")
            following.config(state="disabled")
            update_chart(None, [], 0)
            return

        #2. 计算当前时段的空闲数量和推荐顺序，保留选中项供用户核对。
        day, start, end = period
        period_label.config(text=f"{day.year}年{day.month}月{day.day}日   ·   星期{'一二三四五六日'[day.weekday()]}    {start:%H:%M} – {end:%H:%M}   ·   {people} 人")
        ordered, busy = room_options(rooms, bookings, period, people, required,
                                     blocks, mode.get(), location.get())
        matches = [room for room in ordered if "score" in room]
        preferred = matches[0]["id"] if matches else None
        for label, value in zip(numbers, (len(rooms), len(rooms)-len(busy), len(busy))):
            label.config(text=f"{value} 间")
        #3. 先筛选再分页。自动推荐随条件变化，手动选中的房间尽量保留。
        visible = ordered
        if category == "可预约":
            visible = matches
        elif category == "不可用":
            visible = [r for r in ordered if r["id"] in busy]
        pages = max(1, (len(visible) + 3) // 4)
        if manual_choice:
            ids = [room["id"] for room in visible]
            if selected in ids:
                page_index = ids.index(selected) // 4
            else:
                manual_choice = False
        page_index = min(max(page_index, 0), pages - 1)
        shown = visible[page_index*4:page_index*4+4]
        if not manual_choice:
            selected = preferred if page_index == 0 and category != "不可用" else None
        current = next((r for r in shown if r["id"] == selected), None)
        if current:
            selected_label.config(text="已选  ·  " + shorten(current["name"], 14))
            if selected in busy:
                item = busy[selected]
                notify(shorten(conflict_text(item), 26) + "，可查看备选方案。", True)
            elif "score" not in current:
                notify("该房间容量或设备不符合需求，请重新选择。", True)
            else:
                notify(f"匹配评分 {current['score']} 分  ·  {current['reason']}")
        else:
            selected_label.config(text="尚未选择会议室")
            if not rooms:
                notify("请先添加会议室。", True)
            elif not matches:
                notify("暂无匹配房间。选中占用或停用的房间可查看备选方案。", True)
            elif category == "不可用":
                notify("点击房间查看冲突时段，或切换到“可预约”。")
            else:
                notify("请点击卡片选择会议室。")

        #4. 网格每页放四间房，空位不填充虚构数据。
        pager.config(text=f"{page_index + 1} / {pages}")
        previous.config(state="normal" if page_index else "disabled")
        following.config(state="normal" if page_index + 1 < pages else "disabled")
        for index, room in enumerate(shown):
            area = room_card(grid, room, busy, preferred, room["id"] == selected, choose)
            put(area, relx=(index % 2)*.5, rely=(index // 2)*.5, x=6, y=2,
                       relwidth=.5, width=-12, relheight=.5, height=-5)
        if not visible:
            put(text(grid, "此分类暂无会议室", 15, MUTED, PAPER), relx=.5, rely=.48, anchor="center")
        elif len(visible) % 4 == 3 and page_index == pages-1 and category == "全部":
            add = card(grid, "#F0EFE7", radius=20, shadow=False)
            put(add, relx=.5, rely=.5, x=9, y=2, relwidth=.5, width=-18, relheight=.5, height=-11)
            link = button(add, "＋  添加会议室", add_room, "#F0EFE7", GREEN, 16, True)
            put(link, relx=.5, rely=.5, anchor="center")
            add.bind("<Button-1>", lambda event: add_room())
            add.config(cursor="hand2")

        #5. 七日趋势以所选日期为起点。
        update_chart(day, *weekly_data(bookings, day))

    def refresh():
        nonlocal rooms, bookings, blocks, connected, selected
        #1. 手动刷新或新增、修改后重新读取真实数据。
        try:
            blocks = get_blocks(conn)
            bookings = get_bookings(conn)
            rooms = get_rooms(conn)
        except Error:
            rooms, bookings, blocks = [], [], []
            connected = False
            connection.config(text="●  连接异常", fg="#923F4E")
        else:
            connected = True
            connection.config(text="●  数据已连接", fg=GREEN)
        if not any(r["id"] == selected for r in rooms):
            selected = None
        #2. 右栏只统计今天的有效预约，不随表单日期变化。
        today = daily_bookings(bookings, date.today())
        people = sum(item["participants"] for item in today)
        activity.config(text=f"全校今日  ·  {len(today)} 场预约  ·  {people} 人次" if connected else "今日数据暂不可用")
        booking_digest(digest, today if connected else None, show_records)
        render()

    def add_room():
        #1. 把保存后的定位操作交给表单回调。
        def saved(room_id):
            #1. 根据数据库刚生成的编号定位新增会议室。
            nonlocal selected, category, page_index, manual_choice
            selected, category, page_index, manual_choice = room_id, "全部", 0, True
            refresh()
        open_room_form(window, conn, saved)

    def schedule(*args):
        nonlocal pending, page_index
        #1. 连续输入时稍等片刻，只在停下后更新一次。
        if pending is not None:
            window.after_cancel(pending)
        page_index = 0
        pending = window.after(320, render)

    def reset():
        #1. 恢复默认时段和推荐策略，清除手动选择与输入内容。
        nonlocal selected, category, page_index, manual_choice
        selected, category, page_index, manual_choice = None, "全部", 0, False
        for name, value in zip(("日期", "开始", "结束"), default_period()):
            fields[name].set(value)
        mode.set("座位优先")
        location.set("")
        fields["人数"].set("8")
        fields["主题"].set("")
        for variable in devices.values():
            variable.set(False)
        refresh()

    def apply_choice(room, slot):
        #1. 回到全部房间，防止新选的会议室被当前分类隐藏。
        nonlocal selected, manual_choice, category
        selected, manual_choice, category = room["id"], True, "全部"
        fields["开始"].set(slot[1].strftime("%H:%M"))
        fields["结束"].set(slot[2].strftime("%H:%M"))
        refresh()

    def alternatives(only_conflict=False):
        #1. 先处理尚未完成的表单更新，再读取当前预约条件。
        if pending is not None:
            render()
        try:
            period, people, required = read_filters(fields, devices)
        except ValueError as error:
            notify(str(error), True)
            return
        if selected is None:
            notify("请先在“全部”中选中要换房或改期的会议室。", True)
            return
        #2. 把选中的方案交给回填函数，用户仍需确认。
        offer_choices(window, conn, selected, period, people, required,
                      (mode.get(), location.get()), apply_choice, only_conflict=only_conflict)

    def change_strategy(*args):
        #1. 用户更换偏好后取消手动选房，让新策略决定首选。
        nonlocal manual_choice, category
        manual_choice, category = False, "全部"
        schedule()

    def submit():
        nonlocal selected, manual_choice, category
        #1. 提交时直接读取当前输入框，不能使用上次绘图时的旧条件。
        if pending is not None:
            previous_id = selected
            render()
            if previous_id != selected:
                notify("推荐已更新，请核对会议室后再次确认。")
                return
        if not connected:
            notify("请刷新数据后再预约。", True)
            return
        booking = None
        try:
            _, people, required = read_filters(fields, devices)
            if selected is None:
                raise ValueError("请先选择会议室。")
            booking = validate_booking(fields["主题"].get(), fields["日期"].get(),
                                       fields["开始"].get(), fields["结束"].get(),
                                       str(people), required)
            #2. 复用原来的事务和冲突检查，写入失败时保留表单。
            booking_id = add_booking(conn, selected, booking)
        except ValueError as error:
            #3. 即使别的窗口刚刚占用了房间，也保留用户尝试提交的目标。
            if booking:
                manual_choice, category = True, "全部"
            refresh()
            notify(shorten(str(error), 35), True)
            if booking and selected is not None:
                alternatives(only_conflict=True)
            return
        except Error:
            notify("预约提交失败，请检查数据库连接后刷新。", True)
            return
        #4. 预约完成后更新会议室状态、趋势和近期记录。
        fields["主题"].set("")
        selected, manual_choice = None, False
        refresh()
        notify(f"预约成功，编号 {booking_id}。可在预约记录中查看。")

    #3. 把各个操作与导航栏、分类按钮和表单关联起来。
    navigation(page, [
        ("预约首页", "首页", refresh),
        ("会议室管理", "管理", lambda: open_management(refresh, (mode.get(), location.get()))),
        ("预约记录", "记录", show_records),
        ("数据统计", "统计", lambda: open_stats(window, conn)),
        ("添加会议室", "添加", add_room),
        ("维护与清洁", "停用", lambda: open_maintenance(window, conn, refresh, selected)),
        ("使用帮助", "帮助", show_help),
    ], edit_profile)
    put(button(center, "刷新数据", refresh, PAPER, GREEN, 14, True), relx=1, x=-12, y=14, anchor="ne")
    for i, name in enumerate(("全部", "可预约", "不可用")):
        tab = pill(center, name, lambda name=name: filter_cards(name), 65, PAPER)
        put(tab, x=136+i*72, y=179, width=65, height=30)
        tabs[name] = tab
    previous = button(center, "", lambda: change_page(-1), PAPER, GREEN, 15, symbol="上一页")
    put(previous, relx=1, x=-112, y=182, width=28, height=28)
    following = button(center, "", lambda: change_page(1), PAPER, GREEN, 15, symbol="下一页")
    put(following, relx=1, x=-38, y=182, width=28, height=28)
    pager = text(center, "—", 13, MUTED, PAPER)
    put(pager, relx=1, x=-61, y=195, anchor="center")
    fields, devices, selected_label, notify = create_quick_form(side, default_period(), reset, submit, render, alternatives)
    mode.trace_add("write", change_strategy)
    location.trace_add("write", change_strategy)
    for name, variable in fields.items():
        if name != "主题":
            variable.trace_add("write", schedule)
    for variable in devices.values():
        variable.trace_add("write", schedule)
    refresh()
    monitor_attendance(window, conn, refresh)
