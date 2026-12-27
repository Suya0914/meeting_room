"""右侧快捷预约表单：收集条件、显示所选会议室和预约反馈。"""

import tkinter as tk

from services.booking import validate_people, validate_time_slot
from ui.dashboard_cards import action
from common.dialog_ui import equipment
from common.display import put, px
from common.theme import FIELD, GREEN, INK, MUTED, WHITE, button, card, font, text


def read_filters(fields, devices):
    """把右侧表单的内容整理成预约条件。"""
    #1. 复用原有时间校验，人数只能是正整数。
    period = validate_time_slot(fields["日期"].get(), fields["开始"].get(), fields["结束"].get())
    people = validate_people(fields["人数"].get())
    #2. 保留勾选顺序，提交表单时也使用这份设备列表。
    required = [name for name, checked in devices.items() if checked.get()]
    return period, people, required


def entry_box(parent, label, x, y, width, value):
    #1. 字段说明与输入区分开，使用固定留白和圆角背景。
    put(text(parent, label, 13, MUTED), x=x, y=y)
    box = card(parent, FIELD, 10, shadow=False)
    box.configure(bg=WHITE)
    put(box, x=x, y=y+24, width=width, height=36)
    #2. 用字符串变量保存输入，即使输入为空也能由校验函数正常提示。
    variable = tk.StringVar(parent, value=value)
    field = tk.Entry(box, textvariable=variable, font=font(14), fg=INK, bg=FIELD,
                     relief="flat", bd=0, insertbackground=GREEN, selectbackground=GREEN)
    put(field, x=10, rely=.5, relwidth=1, width=-20, anchor="w")
    field.bind("<FocusIn>", lambda e: field.selection_range(0, "end"))
    return variable, field


def create_quick_form(parent, period, reset, submit, update, alternatives):
    #1. 预约主题只在提交时校验，其余字段会影响推荐结果。
    area = card(parent)
    put(area, x=0, y=82, relwidth=1, height=504)
    put(text(area, "快速预约", 20, INK, WHITE, True), x=22, y=18)
    put(button(area, "备选方案", alternatives, color=GREEN, size=13, bold=True), x=171, y=20)
    put(button(area, "重置", reset, color=MUTED, size=13), relx=1, x=-22, y=20, anchor="ne")
    selected = text(area, "请先选择会议室", 15, GREEN, WHITE, True)
    put(selected, x=22, y=58)
    fields = {}
    day, start, end = period
    specs = [
        ("主题", "会议主题", 22, 94, 284, ""),
        ("日期", "预约日期（年-月-日）", 22, 168, 180, day),
        ("人数", "参会人数", 214, 168, 92, "8"),
        ("开始", "开始时间", 22, 242, 136, start),
        ("结束", "结束时间", 170, 242, 136, end),
    ]
    for name, label, x, y, width, value in specs:
        variable, field = entry_box(area, label, x, y, width, value)
        fields[name] = variable
        field.bind("<Return>", lambda e: update())

    #2. 每项设备都有独立的勾选状态。
    put(text(area, "所需设备", 13, MUTED), x=22, y=318)
    checks = tk.Frame(area, bg=WHITE)
    put(checks, x=22, y=340)
    devices = equipment(checks, {})

    #3. 冲突或输入错误直接在表单内显示，保留已填内容。
    notice = card(area, FIELD, 11, shadow=False)
    put(notice, x=22, y=378, width=284, height=48)
    feedback = text(notice, "", 13, GREEN, FIELD, wraplength=262, justify="left", anchor="w")
    put(feedback, x=11, rely=.5, width=262, anchor="w")
    put(action(area, "确认预约", submit, size=15), x=22, y=438, width=284, height=43)

    def notify(message, error=False):
        #1. 只在提示类型改变时重画底色。
        bg, fg = ("#FADADB", "#923F4E") if error else (FIELD, GREEN)
        feedback.config(text=message, bg=bg, fg=fg)
        if notice.fill_color != bg:
            notice.fill_color = bg
            notice.event_generate("<Configure>", width=px(284), height=px(48))

    return fields, devices, selected, notify
