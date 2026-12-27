"""在独立窗口中展示会议室统计结果。"""

import tkinter as tk
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from mysql.connector import Error

from data.database import get_bookings, get_rooms
from common.dialog_ui import MINT, PINK, PLUM, RED, control, data_table, dialog_page, panel
from common.display import put, px
from common.theme import GREEN, INK, MUTED, PAPER, WHITE, card, icon, pill, set_pill, text
from ui.room_chart import WEEKDAYS, draw_booking_chart, draw_cancellation_chart, draw_peak_heatmap
from services.room_stats import (
    average_seat_usage, cancellation_stats, count_bookings_by_hour, count_bookings_by_room,
    find_peak_hours, format_minutes, sum_minutes_by_room,
)


def peak_summary(highest, peaks):
    """显示高峰的星期和时间，并列较多时提示用户查看图中的红色格子。"""
    #1. 没有预约时，不能把所有 0 都当作高峰。
    if not peaks:
        return "暂无高峰时段。"

    #2. 只在提示栏列出前三个时段，图中仍显示全部并列结果。
    labels = []
    for day, hour in peaks[:3]:
        labels.append(f"{WEEKDAYS[day]} {hour:02d}:00–{hour + 1:02d}:00")
    times = "、".join(labels)
    if len(peaks) > 3:
        times += f" 等 {len(peaks)} 个时段"
    return f"高峰：{times}。每个高峰时段累计 {highest} 场预约。"


def open_stats(window, conn):
    """展示各会议室的预约情况、整体取消率和高峰时段。"""
    #1. 顶部展示全校概况，五个统计指标都可以直接点击。
    dialog, page, header = dialog_page(window, "预约统计", "统计",
        "全校会议室 · 全部日期", 1080, 820)
    strip = tk.Frame(page, bg=PAPER, height=px(84))
    strip.pack(fill="x", pady=(0, px(6)))
    labels = []
    items = [("有效预约", MINT, GREEN, "记录"), ("预约总时长", PLUM, "#506975", "占用"),
             ("预约取消率", PINK, RED, "折线图")]
    for i, (name, bg, color, symbol) in enumerate(items):
        box = card(strip, bg, 18)
        put(box, relx=i/3, relwidth=1/3, x=2, width=-4, relheight=1)
        put(icon(box, symbol, color, bg, 24), x=22, rely=.46, anchor="w")
        put(text(box, name, 13, color, bg), x=62, y=11)
        value = text(box, "—", 21, INK, bg, True)
        put(value, x=62, y=32)
        labels.append(value)

    status = text(page, "", 13, GREEN, PAPER, anchor="w")
    status.pack(side="bottom", fill="x", padx=px(6), pady=(px(6), 0))
    content = panel(page, gap=0)
    choices = tk.Frame(content, bg=WHITE)
    choices.pack(fill="x")
    metrics = ("预约次数", "预约总时长", "平均座位利用率", "预约取消率", "会议高峰时段")
    metric = tk.StringVar(dialog, value=metrics[0])
    tabs = {}
    note = text(content, "", 13, MUTED)
    note.pack(anchor="w", padx=px(9), pady=(px(10), px(3)))

    #2. 图表与表格按可用高度分配空间，切换到环形图或热力图时图表铺满。
    plots = tk.Frame(content, bg=WHITE)
    plots.pack(fill="both", expand=True)
    plots.grid_propagate(False)
    plots.columnconfigure(0, weight=1)
    plots.rowconfigure(0, weight=1)
    chart_frame = tk.Frame(plots, bg=WHITE)
    chart_frame.grid(row=0, column=0, sticky="nsew")
    chart_area = tk.Canvas(chart_frame, width=px(640), height=px(220), highlightthickness=0, bg=WHITE)
    figure = Figure(figsize=(7.4, 2.65), dpi=100, tight_layout=True, facecolor=WHITE)
    ax = figure.add_subplot(111)
    canvas = FigureCanvasTkAgg(figure, master=chart_area)
    chart_item = chart_area.create_window(0, 0, anchor="nw", window=canvas.get_tk_widget())
    scroll = ttk.Scrollbar(chart_frame, orient="horizontal", command=chart_area.xview)
    chart_area.configure(xscrollcommand=scroll.set)
    chart_area.pack(fill="both", expand=True)

    #3. 明细表与图表中使用相同的编号和统计数据。
    body = tk.Frame(plots, bg=WHITE, height=px(204))
    body.grid(row=1, column=0, sticky="ew", pady=(px(6), 0))
    body.grid_propagate(False)
    columns = ("编号", "会议室名称", "位置", "预约次数", "预约总时长", "平均座位利用率")
    table = data_table(body, columns, (60, 135, 128, 95, 146, 135))
    table.configure(style="Stats.Treeview")
    ttk.Style(dialog).configure("Stats.Treeview", rowheight=px(39))

    def fit_table(event):
        #1. 小窗口至少留出一行明细，其他记录可以滚动查看。
        height = min(px(200), max(px(82), event.height * 2 // 5))
        body.configure(height=height)

    plots.bind("<Configure>", fit_table)

    #4. 保留本次统计结果，切换图表时不需要重新读取预约。
    rooms = []
    counts = {}
    minutes = {}
    seat_usage = {}
    cancellations = None
    hour_grid = []

    def show_metric(event=None):
        #1. 取消率和高峰时段统计全部会议室，不需要按房间展示表格。
        selected = metric.get()
        for name, tab in tabs.items():
            set_pill(tab, GREEN if name == selected else WHITE, WHITE if name == selected else MUTED)
        if selected in ("预约取消率", "会议高峰时段"):
            body.grid_remove()
        else:
            body.grid()
        resize_chart()
        if cancellations is None:
            #2. 读取失败时保留错误提示，避免把读取失败显示为 0 条预约。
            for label in labels:
                label.config(text="—")
            note.config(text="")
            ax.clear()
            ax.set_axis_off()
            canvas.draw_idle()
            return

        #3. 高峰时段按星期和小时汇总，取消率按预约状态汇总。
        if selected == "会议高峰时段":
            note.config(text="全部日期、全部会议室。每场有效的预约在覆盖的每小时各计 1 次，空白为 0，红色为最高值。")
            highest, peaks = find_peak_hours(hour_grid)
            draw_peak_heatmap(ax, hour_grid, highest)
            status.config(text=peak_summary(highest, peaks), foreground=GREEN)
            canvas.draw_idle()
            return
        if selected == "预约取消率":
            note.config(text="全部会议室、全部日期：预约取消率 = 主动取消条数 ÷ 全部预约条数 × 100%，超时释放单列。")
            draw_cancellation_chart(ax, cancellations)
            status.config(text=f"全部预约共 {cancellations['total']} 条，其中未签到释放 {cancellations['released']} 条。", foreground=GREEN)
            canvas.draw_idle()
            return

        #4. 其他三个指标按会议室比较，只统计有效的预约。
        note.config(text="统计全部日期的预约，含尚未开始的会议，不含主动取消和未签到释放的预约。")
        if selected == "平均座位利用率":
            note.config(text="全部日期的有效预约，按每场预约人数占当前座位数的比例求平均，每场权重相同。")
            draw_booking_chart(ax, rooms, seat_usage, "平均座位利用率", percentage=True)
        elif selected == "预约总时长":
            draw_booking_chart(ax, rooms, minutes, "预约总时长（分钟）")
        else:
            draw_booking_chart(ax, rooms, counts)
        #5. 切回柱状图时，恢复有效预约的次数和时长汇总。
        if rooms:
            total = sum(counts.values())
            total_duration = format_minutes(sum(minutes.values()))
            message = f"共 {len(rooms)} 间会议室，合计 {total} 次预约，预约总时长 {total_duration}。"
        else:
            message = "暂无会议室，请先在主窗口添加会议室。"
        status.config(text=message, foreground=GREEN)
        canvas.draw_idle()

    def resize_chart(event=None):
        #1. 为每间会议室留出标签宽度，窗口较宽时铺满可用空间。
        visible_width = chart_area.winfo_width()
        if visible_width <= 1 or chart_area.winfo_height() <= 1:
            return
        width = visible_width
        if metric.get() not in ("预约取消率", "会议高峰时段"):
            width = max(visible_width, px(80 + 160 * len(table.get_children())))
        height = chart_area.winfo_height()
        chart_area.itemconfigure(chart_item, width=width, height=height)
        chart_area.configure(scrollregion=(0, 0, width, height))
        #2. 会议室较多时显示横向滚动条，避免名称挤在一起。
        if width > visible_width:
            scroll.pack(side="bottom", before=chart_area, fill="x")
        else:
            scroll.pack_forget()

    def refresh():
        #1. 更新外层窗口中保存的数据，让切换图表时也能读到新结果。
        nonlocal rooms, counts, minutes, seat_usage, cancellations, hour_grid
        for row in table.get_children():
            table.delete(row)
        try:
            bookings = get_bookings(conn)
            rooms = get_rooms(conn)
        except Error:
            rooms = []
            counts = {}
            minutes = {}
            seat_usage = {}
            cancellations = None
            hour_grid = []
            show_metric()
            status.config(text="读取统计数据失败，请刷新重试。", foreground="#B42318")
            return

        #2. 用会议室编号把三个指标对应到同一行，缺少样本时显示“暂无数据”。
        counts = count_bookings_by_room(rooms, bookings)
        minutes = sum_minutes_by_room(rooms, bookings)
        seat_usage = average_seat_usage(rooms, bookings)
        for index, room in enumerate(rooms):
            room_id = room["id"]
            duration = format_minutes(minutes[room_id])
            rate = seat_usage[room_id]
            rate_text = "暂无数据" if rate is None else f"{rate:.1f}%"
            values = (room_id, room["name"], room["location"], counts[room_id], duration, rate_text)
            table.insert("", "end", values=values, tags=("浅色" if index % 2 else "普通",))

        #3. 用同一批预约统计取消率和各时段预约数，保留当前选择的指标。
        cancellations = cancellation_stats(bookings)
        hour_grid = count_bookings_by_hour(bookings)
        labels[0].config(text=f"{cancellations['active']} 场")
        labels[1].config(text=format_minutes(sum(minutes.values())))
        rate = cancellations["rate"]
        labels[2].config(text="暂无数据" if rate is None else f"{rate:.1f}%")
        show_metric()

    #5. 切换指标只重绘图表，点击刷新才重新统计。
    def choose(name):
        #1. 更新指标后用已有数据重绘，避免反复查询。
        metric.set(name)
        show_metric()

    for name in metrics:
        item = pill(choices, name, lambda name=name: choose(name), 122)
        item.pack(side="left", padx=px(3))
        tabs[name] = item
    chart_area.bind("<Configure>", resize_chart)
    dialog.refresh_bookings = refresh
    control(header, "关闭", dialog.destroy, "次要", 74)
    control(header, "刷新", refresh, "主操作", 88)
    refresh()
