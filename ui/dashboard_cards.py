"""主界面的展示组件：导航、数字卡片、会议室卡片和预约记录。"""

import tkinter as tk
from datetime import timedelta

from common.display import logical, put, px
from common.theme import (
    GREEN, ICONS, INK, MUTED, NAV, STATES, WHITE,
    artwork, button, card, icon, pill, rounded, set_pill, shorten, text,
)


def action(parent, title, command, bg=GREEN, fg=WHITE, size=14):
    """用圆角底图包住按钮。"""
    #1. 按钮文字和圆角背景共用一次点击操作。
    area = card(parent, bg, 13, shadow=False)
    item = button(area, title, command, bg, fg, size, True)
    put(item, x=9, y=3, relwidth=1, width=-18, relheight=1, height=-6)
    area.bind("<Button-1>", lambda event: item.invoke())
    return area


def navigation(parent, actions, edit_profile):
    """图标只占一列，鼠标停留或键盘聚焦时才显示中文名称。"""
    #1. 使用浅色胶囊标出首页，其余入口用圆形按钮。
    rail = tk.Frame(parent, bg=NAV)
    put(rail, x=0, y=0, relheight=1, width=88)
    logo = card(rail, GREEN, 16, shadow=False)
    put(logo, x=22, y=26, width=44, height=44)
    put(icon(logo, "日期", WHITE, GREEN, 23), relx=.5, rely=.5, anchor="center")
    put(tk.Frame(rail, bg="#DCE4D9"), x=22, y=96, width=44, height=1)
    tip = text(parent, "", 13, WHITE, GREEN)
    tip.config(padx=10, pady=6)

    def show_tip(item, title):
        #1. 把说明放在当前图标旁，并移到其他控件上方。
        tip.config(text=title)
        put(tip, x=82, y=logical(item.winfo_y())+22, anchor="w")
        tip.lift()

    #2. 子窗口打开期间高亮对应入口，关闭后恢复首页。
    buttons = []
    active = rounded(px(64), px(44), "#CDE4D8", 22)
    normal = rounded(px(44), px(44), "#FAFBF7", 22)

    def highlight(index):
        #1. 用不同宽度的背景标出当前入口。
        for i, item in enumerate(buttons):
            item.config(image=active if i == index else normal)
            item.place_configure(width=px(64 if i == index else 44))

    def navigate(index, command):
        #1. 打开子窗口时高亮相应入口，关闭后恢复首页状态。
        tip.place_forget()
        highlight(index)
        command()
        dialog = parent.grab_current()
        if isinstance(dialog, tk.Toplevel):
            dialog.bind("<Destroy>", lambda e: highlight(0) if e.widget == dialog else None, add="+")
        else:
            highlight(0)

    #3. 把图标、回调函数和悬停说明一一对应。
    for i, (title, symbol, command) in enumerate(actions + [("本机资料", None, edit_profile)]):
        item = tk.Button(rail, bg=NAV, activebackground=NAV, relief="flat", bd=0,
                         highlightthickness=0, cursor="hand2", command=command, takefocus=True)
        if symbol:
            buttons.append(item)
            item.config(command=lambda i=i, call=command: navigate(i, call),
                        text=ICONS[symbol], font=("Segoe MDL2 Assets", -px(20)),
                        compound="center", fg=GREEN, activeforeground=GREEN)
            put(item, relx=.5, y=122+i*64, anchor="n", height=44)
        else:
            item.base = artwork("avatar", 44)
            item.config(image=item.base)
            put(item, relx=.5, rely=1, y=-28, anchor="s", width=44, height=44)
        for event in ("<Enter>", "<FocusIn>"):
            item.bind(event, lambda e, title=title: show_tip(e.widget, title))
        for event in ("<Leave>", "<FocusOut>", "<Button-1>"):
            item.bind(event, lambda e: tip.place_forget())
        item.bind("<Return>", lambda e: e.widget.invoke())
    highlight(0)


def summary_cards(parent):
    """显示所选时段全校会议室的供给和占用情况。"""
    #1. 分别建立总数、空闲和占用卡片，保留数值标签以便刷新。
    result = []
    items = [("会议室总数", "管理", "#F2E8DC", "#85592D"),
             ("时段空闲", "空闲", "#DEEEE7", "#287355"),
             ("占用或停用", "占用", "#EBE8F1", "#6C599B")]
    #2. 保持卡片顺序与首页刷新时的三个数值一致。
    for i, (title, symbol, bg, fg) in enumerate(items):
        area = card(parent)
        put(area, relx=i/3, rely=0, relwidth=1/3, width=-6, x=3, relheight=1)
        disc = card(area, bg, 20, shadow=False)
        put(disc, x=19, rely=.46, width=40, height=40, anchor="w")
        put(icon(disc, symbol, fg, bg, 19), relx=.5, rely=.5, anchor="center")
        put(text(area, title, 13, MUTED), x=72, y=12)
        number = text(area, "—", 24, INK, WHITE, True)
        put(number, x=72, y=30)
        result.append(number)
    return result


def room_status(room, busy, preferred, selected):
    """用淡粉提示选中房间的冲突，其余占用房间标成浅紫色。"""
    #1. 先判断停用或占用，再区分推荐房间与其他空闲房间。
    if room["id"] in busy:
        if "kind" in busy[room["id"]]:
            return busy[room["id"]]["kind"]
        return "时段冲突" if selected else "已占用"
    #2. 未占用的房间中只标记当前策略的首选房间。
    if room["id"] == preferred:
        return "推荐"
    return "空闲"


def room_card(parent, room, busy, preferred, selected, choose):
    #1. 房间状态决定底色、徽标和插图。
    state = room_status(room, busy, preferred, selected)
    tint, fg, _ = STATES[state]
    bg = "#FFF3EF" if state == "时段冲突" else WHITE
    area = card(parent, bg, radius=20, outline="#DBC4AF" if selected else "#FFFFFF")
    pill = card(area, tint, radius=12, shadow=False)
    pill.configure(bg=bg)
    put(pill, x=20, y=15, width=85 if len(state)>2 else 65, height=24)
    put(text(pill, "● " + state, 12, fg, tint, True), relx=.5, rely=.5, anchor="center")
    picture = tk.Label(area, bg=bg, bd=0)
    put(picture, relx=1, rely=.53, x=-12, anchor="e")
    title = text(area, "", 19, INK, bg, True)
    put(title, x=20, y=43)
    location = text(area, "", 13, INK, bg)
    put(location, x=20, y=74)
    equipment = text(area, "", 12, MUTED, bg)
    put(equipment, x=20, y=96)

    #2. 右侧图案按卡片宽度缩放，长名称在表单和管理页可以查看。
    def adjust(event):
        width = logical(event.width)
        #1. 插图颜色按会议室编号分配，不随预约状态变化。
        image = artwork("room" + str((room["id"] - 1) % 4), min(152, max(88, width // 3)))
        picture.config(image=image)
        picture.image = image
        available = max(124, width - logical(image.width()) - 42)
        title.config(text=shorten(room["name"], available // 20))
        #2. 给容量单独留位置，窗口较窄时只缩短地点。
        seats = f" · {room['capacity']} 人"
        location.config(text=shorten(room["location"], max(4, (available - 58) // 13)) + seats)
        equipment.config(text=shorten(room["equipment"] or "无额外设备", available // 12))
    area.bind("<Configure>", adjust, add="+")

    #3. 显示具体占用时段或推荐理由，点击整张卡片即可选择。
    if room["id"] in busy:
        item = busy[room["id"]]
        detail = f"{item['start_time']}–{item['end_time']} {item.get('kind', '已预约')}"
    elif "score" in room:
        detail = f"{room['score']} 分  ·  {room['reason']}"
    else:
        detail = "人数或设备不符"
    detail_label = text(area, detail, 12, fg, bg, True)
    put(detail_label, x=20, rely=1, y=-21, anchor="w")
    if selected:
        put(icon(area, "选中", fg, bg, 15), relx=1, y=26, x=-25, anchor="center")
    area.configure(takefocus=True)
    area.bind("<Return>", lambda e: choose(room["id"]))
    for child in [area, *area.winfo_children(), *pill.winfo_children()]:
        child.configure(cursor="hand2")
        child.bind("<Button-1>", lambda e: choose(room["id"]))
    return area


def booking_digest(parent, bookings, open_list):
    """只展示当天有效的会议，按开始时间排序。"""
    #1. 当天安排过多时，可到完整预约记录查看。
    for child in parent.winfo_children():
        child.destroy()
    put(text(parent, "今日预约", 18, INK, WHITE, True), x=22, y=16)
    put(button(parent, "全部记录  ›", open_list, color=GREEN, size=13), relx=1, x=-20, y=16, anchor="ne")
    if not bookings:
        put(icon(parent, "记录", "#94ABA1", WHITE, 27), relx=.5, rely=.48, anchor="center")
        notice = "今日数据暂不可用" if bookings is None else "今天暂无预约"
        put(text(parent, notice, 14, MUTED), relx=.5, rely=.71, anchor="center")
        return

    #2. 只显示放得下的完整行，放大窗口时自动补上后面的安排。
    body = tk.Frame(parent, bg=WHITE)
    put(body, x=22, y=54, relwidth=1, width=-44, relheight=1, height=-64)
    rows = []
    for index, booking in enumerate(bookings[:5]):
        bg, fg, _ = STATES[("空闲", "已占用", "推荐")[index % 3]]
        row = tk.Frame(body, bg=WHITE)
        rows.append(row)
        tag = card(row, bg, radius=12, shadow=False)
        put(tag, x=0, y=2, width=61, height=42)
        put(text(tag, booking["start_time"], 14, fg, bg, True), relx=.5, rely=.5, anchor="center")
        put(text(row, shorten(booking["subject"], 13), 14, INK, WHITE, True), x=74, y=1)
        info = f"{shorten(booking['room_name'], 9)}  ·  {booking['participants']} 人"
        put(text(row, info, 12, MUTED), x=74, y=24)
        for child in [row, *row.winfo_children(), *tag.winfo_children()]:
            child.configure(cursor="hand2")
            child.bind("<Button-1>", lambda event: open_list())

    def arrange(event=None):
        #1. 按可用高度逐行放置日程，隐藏放不下的行。
        for i, row in enumerate(rows):
            if body.winfo_height() >= px((i+1)*56):
                put(row, x=0, relwidth=1, y=i*56, height=49)
            else:
                row.place_forget()

    body.bind("<Configure>", arrange)
    arrange()


def create_week_chart(parent, open_stats):
    """本周趋势用同一批数据切换折线图、柱状图和饼图。"""
    #1. 创建图表区域，保留上一次的图表选择。
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.ticker import MaxNLocator
    chart = card(parent)
    put(chart, x=6, y=1, relwidth=1, width=-12, relheight=1)
    put(text(chart, "七日预约趋势", 17, INK, WHITE, True), x=22, y=14)
    caption = text(chart, "", 12, MUTED)
    put(caption, x=145, y=18)
    #2. Matplotlib 会自动读取系统比例，这里只设置基础分辨率。
    figure = Figure(figsize=(6.8, 1.38), dpi=100, facecolor=WHITE)
    figure.subplots_adjust(left=.065, right=.965, top=.85, bottom=.24)
    ax = figure.add_subplot(111)
    canvas = FigureCanvasTkAgg(figure, master=chart)
    put(canvas.get_tk_widget(), x=17, y=49, relwidth=1, width=-34, relheight=1, height=-68)
    mode = "折线图"
    tabs = {}
    first_day = None
    amounts = []
    cancelled = released = 0

    def draw(choice):
        #1. 饼图显示七日有效、取消和释放情况，其他图显示每天有效的场次。
        nonlocal mode
        mode = choice
        for title, tab in tabs.items():
            set_pill(tab, "#E2F1E8" if title == mode else WHITE, GREEN if title == mode else MUTED)
        ax.clear()
        ax.set_facecolor(WHITE)
        ax.set_axis_off()
        if first_day is None:
            caption.config(text="")
            canvas.draw_idle()
            return
        total = sum(amounts)
        last_day = first_day + timedelta(days=6)
        caption.config(text=f"{first_day:%m/%d} – {last_day:%m/%d}   ·   有效 {total} 场")
        if mode == "饼图":
            if total + cancelled + released:
                wedges, _ = ax.pie([total, cancelled, released], colors=["#78BCA5", "#EFA6A6", "#DDA259"],
                                   startangle=90, radius=1.15)
                ax.legend(wedges, [f"有效  {total} 场", f"已取消  {cancelled} 场", f"未签到释放  {released} 场"], frameon=False,
                          loc="center left", bbox_to_anchor=(.64, .5),
                          prop={"family": "Microsoft YaHei", "size": 10}, labelcolor=INK)
                ax.set_xlim(-1.3, 3.1)
            else:
                ax.text(.5, .5, "这七天暂无预约", ha="center", va="center", transform=ax.transAxes,
                        fontfamily="Microsoft YaHei", color=MUTED)
        else:
            #2. 日期沿横轴依次排开，纵轴按整数场次标注。
            ax.set_axis_on()
            ax.set_aspect("auto")
            days = range(7)
            if mode == "折线图":
                ax.fill_between(days, amounts, color="#E5F0E9")
                ax.plot(days, amounts, color="#518475", linewidth=2.3, marker="o",
                        markersize=6, markerfacecolor=WHITE, markeredgewidth=2, clip_on=False)
            else:
                ax.bar(days, amounts, width=.54, color=["#86B4A3", "#D8AC83", "#91AEB5", "#DB9C8E"] * 2)
            ax.set_xticks(days, [(first_day + timedelta(days=i)).strftime("%m/%d") for i in days])
            ax.set_xlim(-.38, 6.38)
            ax.set_ylim(0, max(1, max(amounts) * 1.15))
            ax.yaxis.set_major_locator(MaxNLocator(nbins=3, integer=True))
            ax.set_axisbelow(True)
            ax.grid(axis="y", color="#E8EEEB", linestyle="--")
            ax.tick_params(length=0, labelsize=9, pad=6, colors=MUTED)
            for spine in ax.spines.values():
                spine.set_visible(False)
        canvas.draw_idle()

    def update(day, values, cancelled_count, released_count=0):
        #1. 日期或数据变化后，保持原图表类型并重绘。
        nonlocal first_day, amounts, cancelled, released
        if (day, values, cancelled_count, released_count) == (first_day, amounts, cancelled, released):
            return
        first_day, amounts, cancelled, released = day, values, cancelled_count, released_count
        draw(mode)

    for index, name in enumerate(("折线图", "柱状图", "饼图")):
        tab = pill(chart, name, lambda name=name: draw(name), 58)
        put(tab, relx=1, x=-255 + index*62, y=13, width=58, height=30)
        tabs[name] = tab
    put(button(chart, "详情 ›", open_stats, color=GREEN, size=13), relx=1, x=-64, y=13, height=28)
    return update
