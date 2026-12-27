"""会议室管理窗口、条件查询及资料编辑。"""

import tkinter as tk
from tkinter import messagebox
from mysql.connector import Error, errorcode

from services.booking import validate_people, validate_time_slot
from ui.booking_form import open_booking_form
from ui.booking_list import open_booking_list
from ui.choice_view import strategy_bar
from data.database import add_room, delete_room, get_bookings, get_room, get_rooms, update_room
from common.dialog_ui import RED, control, data_table, dialog_page, equipment, field, footer, panel
from common.display import put, px
from ui.maintenance_view import open_maintenance
from services.recommend import recommend_rooms
from services.rooms import validate_room
from ui.stats_view import open_stats
from common.theme import INK, MUTED, WHITE, artwork, text


def open_room_form(window, conn, on_saved, room=None):
    """不传 room 时添加，传入会议室字典时修改。"""
    #1. 新增与编辑共用同一个窗口，按钮行为由 room 决定。
    title = "添加会议室" if room is None else "修改会议室"
    dialog, page, header = dialog_page(window, title, "管理",
        "填写房间信息，并勾选实际配备的设备。", 518, 462, fixed=True)
    actions, warning = footer(page)
    warning.config(fg=RED, wraplength=px(257))
    form = panel(page, gap=4, inset=24)

    #2. 名称独占一行，位置和容量放在同一行。
    entries = {}
    first = tk.Frame(form, bg=WHITE)
    first.pack(fill="x", pady=(px(7), px(16)))
    entries["会议室名称"] = field(first, "会议室名称", 0, gap=0)
    second = tk.Frame(form, bg=WHITE)
    second.pack(fill="x", pady=(0, px(16)))
    entries["位置"] = field(second, "位置", 0)
    entries["容量（人）"] = field(second, "容量（人）", 132, gap=0)

    #3. 根据已有配置回填设备，选中后显示对勾。
    text(form, "设备配置（可选）", 13, MUTED).pack(anchor="w")
    checks = tk.Frame(form, bg=WHITE)
    checks.pack(anchor="w", pady=px(8))
    equipment_vars = equipment(checks, {})

    if room is not None:
        entries["会议室名称"].insert(0, room["name"])
        entries["位置"].insert(0, room["location"])
        entries["容量（人）"].insert(0, str(room["capacity"]))
        for device in room["equipment"].split("、"):
            if device in equipment_vars:
                equipment_vars[device].set(True)

    def save():
        try:
            #1. 先检查名称、位置和容量，错误时保留表单。
            name, location, capacity = validate_room(
                entries["会议室名称"].get(), entries["位置"].get(), entries["容量（人）"].get()
            )
            #2. 收集用户勾选的设备。
            selected = []
            for device, checked in equipment_vars.items():
                if checked.get():
                    selected.append(device)
            #3. 添加时插入新记录，修改时按原编号更新。
            if room is None:
                room_id = add_room(conn, name, location, capacity, "、".join(selected))
            else:
                #4. 保留数据库中已有、但当前表单没有对应复选框的设备。
                for device in room["equipment"].split("、"):
                    if device and device not in equipment_vars:
                        selected.append(device)
                room_id = update_room(conn, room["id"], name, location, capacity, "、".join(selected))
        except ValueError as error:
            warning.config(text=str(error))
            return
        except Error:
            warning.config(text="保存失败，请检查数据库连接。")
            return

        #5. 检查是否重名，保存成功后再通知主页面刷新。
        if room_id is None:
            warning.config(text="该位置已有同名会议室，请核对名称和位置。")
            return
        dialog.destroy()
        on_saved(room_id)

    #4. 保存和取消使用不同的颜色。
    control(actions, "保存", save, "主操作", 98)
    control(actions, "取消", dialog.destroy, "次要")
    entries["会议室名称"].focus_set()


def show_rooms(table, rooms):
    """清空表格中的旧行，再把本次查询结果逐行放进去。"""
    #1. 删除上一次查询显示的行，数据库内容不受影响。
    for row in table.get_children():
        table.delete(row)

    #2. 用会议室编号作为表格行标识，方便按编号修改和预约。
    for index, room in enumerate(rooms):
        values = (room["name"], room["location"], room["capacity"], room["equipment"] or "无",
                  room.get("score", "—"), room.get("reason", "—"))
        tag = "浅色" if index % 2 else "普通"
        if index == 0 and "score" in room:
            tag = "推荐"
        table.insert("", "end", iid=str(room["id"]), values=values, tags=(tag,),
                     image=table.images[(room["id"] - 1) % 4])


def create_page(window, conn, preferences=("座位优先", "")):
    #1. 分开管理操作和筛选条件，表格只显示本次查询结果。
    window, page, header = dialog_page(window, "会议室管理", "管理",
        "维护会议室资料，或按人数、设备和时段查找合适的房间。", 1130, 714)
    filters = panel(page, 139)
    bar = tk.Frame(filters, bg=WHITE)
    bar.pack(fill="x")
    people_text = tk.StringVar()
    entry = field(bar, "参会人数", 100, people_text)

    #2. 日期和时段可以同时留空，填写后才排除时间冲突。
    time_entries = []
    time_vars = []
    for title, width in (("预约日期（年-月-日）", 170), ("开始时间", 110), ("结束时间", 110)):
        value = tk.StringVar()
        time_vars.append(value)
        time_entries.append(field(bar, title, width, value))
    options = tk.Frame(bar, bg=WHITE, width=px(272), height=px(62))
    options.pack(side="left")
    put(text(options, "所需设备", 13, MUTED), x=1, y=0)
    checks = tk.Frame(options, bg=WHITE)
    put(checks, x=0, y=26)
    equipment_vars = equipment(checks, {})
    tools = tk.Frame(filters, bg=WHITE)
    tools.pack(fill="x", pady=(px(7), 0))
    strategy, mode, location = strategy_bar(tools, preferences)
    strategy.pack(side="left")
    text(tools, "填人数和时段后查询推荐", 13, MUTED).pack(side="left", padx=px(12))

    #3. 固定底部操作区，主操作与删除使用不同颜色。
    actions, status = footer(page)
    content = panel(page, gap=4)
    top = tk.Frame(content, bg=WHITE)
    top.pack(fill="x", pady=(0, px(10)))
    text(top, "会议室清单", 17, INK, WHITE, True).pack(side="left")
    results = tk.Frame(content, bg=WHITE)
    results.pack(fill="both", expand=True)

    #4. 使用会议室编号标记每一行，图片只是辅助识别。
    columns = ("会议室名称", "位置", "容量（人）", "设备", "匹配分", "推荐理由")
    table = data_table(results, columns, (120, 114, 82, 160, 78, 194), "房间", 78)
    table.images = [artwork("room" + str(i), 55) for i in range(4)]

    def clear_recommendations(*args):
        #1. 查看当前表格是否显示了匹配分。
        rows = table.get_children()
        if rows and table.set(rows[0], "匹配分") != "—":
            #2. 查询条件已改变，清空不再适用的推荐结果。
            show_rooms(table, [])
            status.config(text="条件已改变，请重新查询。", foreground="#41695E")

    for variable in [mode, location, people_text, *time_vars, *equipment_vars.values()]:
        variable.trace_add("write", clear_recommendations)

    def read_time_slot():
        #1. 取出日期和起止时间，去掉首尾空格。
        day, start, end = [value.get().strip() for value in time_vars]
        #2. 全空时不限时段，只填部分内容时交给校验函数提示。
        if not (day or start or end):
            return None
        return validate_time_slot(day, start, end)

    def search(confirmation=""):
        try:
            #1. 整理可选条件，人数或完整时段可以留空。
            time_slot = read_time_slot()
            amount = people_text.get().strip()
            people = validate_people(amount) if amount else None
            required = [name for name, flag in equipment_vars.items() if flag.get()]

            #2. 先由数据库排除时段冲突，仅在均衡排序时读取预约明细。
            free = get_rooms(conn, time_slot)
            day = time_slot[0] if time_slot else None
            bookings = []
            if day and people is not None and mode.get() == "均衡使用":
                bookings = get_bookings(conn)

            #3. 调用与首页相同的筛选和排序函数。
            rooms = recommend_rooms(free, bookings, day, people, required, mode.get(), location.get())
        except (ValueError, Error) as error:
            #4. 条件有误或查询失败时，清除上次结果并给出提示。
            show_rooms(table, [])
            message = str(error) if isinstance(error, ValueError) else "读取会议室日程失败，请重试。"
            status.config(text=confirmation + message, foreground="#B42318")
            return

        #5. 显示查询结果，并在提示栏说明首选会议室。
        show_rooms(table, rooms)
        if time_slot is not None:
            day, start, end = time_slot
            message = f"{day}  {start:%H:%M}–{end:%H:%M}  有 {len(rooms)} 间符合条件的空闲会议室。"
            if rooms and people is not None:
                best = rooms[0]
                message += f"首选「{best['name']}」 · {best['score']} 分。"
            elif rooms:
                message += "填写人数后可获得推荐。"
        elif rooms:
            message = f"共 {len(rooms)} 间会议室。尚未按预约时段筛选。"
        else:
            message = "没有符合条件的会议室，请调整参会人数或所需设备。"
        status.config(text=confirmation + message, foreground="#41695E")

    def reset_filters():
        #1. 清空人数和时段。
        mode.set("座位优先")
        location.set("")
        entry.delete(0, tk.END)
        for field in time_entries:
            field.delete(0, tk.END)
        #2. 取消设备勾选并重新查询。
        for checked in equipment_vars.values():
            checked.set(False)
        search()

    def refresh_after_save(room_id):
        #1. 清空原条件，避免刚保存的房间被筛选条件隐藏。
        reset_filters()
        #2. 通过数据库编号找到对应行并滚动到该行。
        row = str(room_id)
        if table.exists(row):
            table.selection_set(row)
            table.see(row)
            status.config(text="已保存会议室，已清空筛选条件并选中该记录。")
        else:
            status.config(text="会议室已保存，列表刷新失败，请重新查询。", foreground="#B42318")

    def open_add_form():
        #1. 不传原房间资料，表单按新增模式打开。
        open_room_form(window, conn, refresh_after_save)

    def get_selected_id():
        """用表格行标识取得主键，筛选后也不会变。"""
        #1. 读取选中行，没有选中时先提示用户。
        selected = table.selection()
        if not selected:
            status.config(text="请先在表格中选中一间会议室。", foreground="#B42318")
            return None
        #2. 把表格中的字符串编号转成整数。
        return int(selected[0])

    def get_selected_room():
        #1. 从表格读取选中行的主键。
        room_id = get_selected_id()
        if room_id is None:
            return None
        #2. 按主键重新查询，获取会议室的最新信息。
        try:
            room = get_room(conn, room_id)
        except Error:
            status.config(text="读取会议室失败。", foreground="#B42318")
            return None
        if room is None:
            status.config(text="这间会议室已不存在，请重新查询。", foreground="#B42318")
        return room

    def open_edit_form():
        #1. 读取选中的会议室，取得原有信息。
        room = get_selected_room()
        #2. 将原有信息传给共用表单，进入修改模式。
        if room is not None:
            open_room_form(window, conn, refresh_after_save, room)

    def book_selected_room():
        #1. 先确定要预约的会议室。
        room = get_selected_room()
        if room is None:
            return
        #2. 从主页面读取时段和设备，传给预约表单。
        try:
            time_slot = read_time_slot()
        except ValueError as error:
            status.config(text=str(error), foreground="#B42318")
            return
        devices = [name for name, checked in equipment_vars.items() if checked.get()]

        #3. 定义预约成功后的操作，显示编号并更新空闲列表。
        def show_confirmation(booking_id, booking):
            #1. 把时间格式化为“时:分”，拼成预约成功提示。
            start = booking["start_time"].strftime("%H:%M")
            end = booking["end_time"].strftime("%H:%M")
            message = f"预约成功，编号 {booking_id}。{booking['room_name']}  {booking['meeting_date']}  {start}–{end}"
            #2. 有查询时段时重新检查空闲情况，否则只显示提示。
            if time_slot is not None:
                search(confirmation=message + "\n")
            else:
                status.config(text=message, foreground="#146344")

        #4. 打开表单，传入查询条件和上面的回调函数。
        open_booking_form(window, conn, room, entry.get().strip(), devices, show_confirmation, time_slot,
                          preferences=(mode.get(), location.get()))

    def confirm_delete():
        #1. 确认选中了会议室，再取得它的编号。
        room_id = get_selected_id()
        if room_id is None:
            return

        #2. 显示名称和位置，只有用户明确确认后才继续。
        row = str(room_id)
        name = table.set(row, "会议室名称")
        location = table.set(row, "位置")
        confirmed = messagebox.askyesno(
            "确认删除会议室",
            f"确定要删除「{name}」吗？\n位置：{location}\n\n删除后无法撤销。",
            parent=window, icon="warning", default=messagebox.NO,
        )
        if not confirmed:
            return

        #3. 尝试删除，若外键保护了预约历史则说明原因。
        try:
            deleted = delete_room(conn, room_id, name, location)
        except Error as error:
            if error.errno == errorcode.ER_ROW_IS_REFERENCED_2:
                message = "该会议室有关联的预约或停用记录，为保留历史记录，不能删除。"
            else:
                message = "删除失败，请重新查询。"
            status.config(text=message, foreground="#B42318")
            return

        if not deleted:
            status.config(text="会议室已变更或不存在，请重新查询。", foreground="#B42318")
            return

        #4. 删除成功后重新计算推荐，避免继续显示原来的首选。
        search(confirmation="已删除会议室。")

    def manage_blocks():
        #1. 有选中行时将该房间带入停用窗口，否则由用户选择。
        row = table.selection()
        open_maintenance(window, conn, search, int(row[0]) if row else None)

    #5. 为筛选区和选中行绑定各自的操作。
    control(top, "维护与清洁", manage_blocks, width=114)
    control(header, "添加会议室", open_add_form, "主操作", 118)
    control(header, "预约记录", lambda: open_booking_list(window, conn, search, (mode.get(), location.get())), width=98)
    control(header, "预约统计", lambda: open_stats(window, conn), width=98)
    control(actions, "预约会议室", book_selected_room, "主操作", 112)
    control(actions, "修改会议室", open_edit_form, width=112)
    control(actions, "删除会议室", confirm_delete, "警示", 112)
    control(tools, "查询", search, "主操作")
    control(tools, "重置", reset_filters, "次要")
    control(top, "刷新", search, width=74)
    table.bind("<Double-1>", lambda e: open_edit_form() if table.identify_row(e.y) else None)
    for item in [entry, *time_entries]:
        item.bind("<Return>", lambda event: search())
    window.refresh_bookings = search
    entry.focus_set()
    search()
    return window


def open_management(window, conn, refresh, preferences):
    """关闭管理窗口后同步首页。"""
    #1. 等管理窗口关闭后再刷新首页，显示最新的房间资料。
    dialog = create_page(window, conn, preferences)
    dialog.wait_window()
    refresh()
