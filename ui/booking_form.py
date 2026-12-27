"""新增预约和修改预约共用的表单。"""

import tkinter as tk
from datetime import date, timedelta

from mysql.connector import Error

from services.booking import validate_booking, validate_people, validate_time_slot
from ui.choice_view import offer_choices
from data.database import add_booking, update_booking
from common.dialog_ui import MINT, RED, control, dialog_page, equipment, field, footer, panel
from common.display import put, px
from common.theme import GREEN, MUTED, WHITE, card, shorten, text


def open_booking_form(window, conn, room, people, devices, on_saved, time_slot=None, original=None,
                      preferences=("座位优先", "")):
    #1. 让新增和修改预约使用相同布局。
    title = "预约会议室" if original is None else f"修改预约 · 编号 {original['id']}"
    dialog, page, header = dialog_page(window, title, "日期",
        "会议时间使用 24 小时制，须在同一天内结束。", 548, 592, fixed=True)
    actions, warning = footer(page)
    warning.config(fg=RED, wraplength=px(198))
    form = panel(page, gap=4, inset=23)

    #2. 用浅绿色信息卡显示当前会议室的容量和设备。
    room_info = card(form, MINT, 14, shadow=False)
    room_info.config(height=px(73))
    room_info.pack(fill="x", pady=(px(3), px(14)))
    name_label = text(room_info, "", 16, GREEN, MINT, True)
    info_label = text(room_info, "", 13, GREEN, MINT)
    put(name_label, x=15, y=10)
    put(info_label, x=15, y=40)

    def show_room():
        #1. 换房后同时更新名称、地点、容量和设备。
        name_label.config(text=shorten(room["name"], 13) + "  ·  " + shorten(room["location"], 13))
        info_label.config(text=f"容量 {room['capacity']} 人     现有设备：{shorten(room['equipment'], 19) or '无'}")

    show_room()

    #3. 修改时回填原主题和时段；新增时使用查询时段或明天上午。
    subject_text = ""
    if original is not None:
        subject_text = original["subject"]
        day_text = original["meeting_date"].isoformat()
        start_text, end_text = original["start_time"], original["end_time"]
    elif time_slot is None:
        day_text = (date.today() + timedelta(days=1)).isoformat()
        start_text, end_text = "09:00", "10:00"
    else:
        day, start, end = time_slot
        day_text = day.isoformat()
        start_text, end_text = start.strftime("%H:%M"), end.strftime("%H:%M")
    #4. 用三行输入区展示主题、日期与人数、起止时间。
    first = tk.Frame(form, bg=WHITE)
    first.pack(fill="x", pady=(0, px(12)))
    subject = field(first, "会议主题", 0, gap=0)
    second = tk.Frame(form, bg=WHITE)
    second.pack(fill="x", pady=(0, px(12)))
    day = field(second, "预约日期（年-月-日）", 0)
    participants = field(second, "参会人数", 145, gap=0)
    third = tk.Frame(form, bg=WHITE)
    third.pack(fill="x", pady=(0, px(14)))
    start = field(third, "开始时间", 0)
    end = field(third, "结束时间", 0, gap=0)
    for item, value in ((subject, subject_text), (day, day_text), (participants, people),
                        (start, start_text), (end, end_text)):
        item.insert(0, value)

    #5. 回填查询或预约中的设备，允许继续调整。
    text(form, "所需设备（可选）", 13, MUTED).pack(anchor="w")
    checks = tk.Frame(form, bg=WHITE)
    checks.pack(anchor="w", pady=px(7))
    equipment_vars = equipment(checks, {})
    for name, checked in equipment_vars.items():
        checked.set(name in devices)

    def close_form():
        #1. 关闭表单后由 make_modal 恢复父窗口。
        dialog.destroy()

    def apply_choice(new_room, period):
        #1. 保留主题、人数和设备需求，只替换会议室与起止时间。
        nonlocal room
        room = new_room
        show_room()
        for entry, value in ((start, period[1]), (end, period[2])):
            entry.delete(0, "end")
            entry.insert(0, value.strftime("%H:%M"))
        warning.config(text="已填入方案，请核对后保存。", fg=GREEN)

    def alternatives(only_conflict=False):
        #1. 先检查时段和人数，查找备选时允许暂不填写主题。
        try:
            period = validate_time_slot(day.get(), start.get(), end.get())
            amount = validate_people(participants.get())
        except ValueError as error:
            warning.config(text=str(error), fg=RED)
            return
        #2. 修改时跳过原编号，避免将自己当作冲突。
        required = [name for name, flag in equipment_vars.items() if flag.get()]
        exclude_id = original["id"] if original else None
        offer_choices(dialog, conn, room["id"], period, amount, required, preferences,
                      apply_choice, exclude_id, only_conflict)

    def submit():
        warning.config(fg=RED)
        booking = None
        #1. 收集复选框里被勾选的设备名称。
        selected = [name for name, checked in equipment_vars.items() if checked.get()]
        try:
            #2. 检查表单并将输入整理为预约字典。
            booking = validate_booking(
                subject.get(), day.get(), start.get(), end.get(), participants.get(), selected
            )
            #3. 新增时插入一条记录，修改时更新原预约。
            if original is None:
                booking_id = add_booking(conn, room["id"], booking)
            else:
                booking_id = update_booking(conn, original, booking, room["id"])
        except ValueError as error:
            warning.config(text=shorten(str(error), 34))
            if booking:
                alternatives(only_conflict=True)
            return
        except Error:
            warning.config(text="预约提交失败，请检查数据库连接。")
            return
        #4. 保存成功后关闭表单，通知打开它的窗口刷新。
        close_form()
        booking["room_name"] = room["name"]
        on_saved(booking_id, booking)

    #6. 根据操作显示按钮文字。
    submit_text = "确认预约" if original is None else "保存修改"
    control(actions, submit_text, submit, "主操作", 110)
    control(actions, "备选方案", alternatives, width=94)
    control(actions, "取消", close_form, "次要", 62)
    subject.focus_set()
