"""检查预约申请、核对会议室条件并筛选预约记录。"""

from datetime import datetime


# 旧版的已预约记录没有签到信息，但仍要纳入历史统计。
ACTIVE = ("已预约", "未签到", "已签到")


def validate_people(value):
    """将查询、预约和备选表单中的人数统一转换为正整数。"""
    #1. 清除首尾空格，限制输入长度，避免转换过长的数字。
    value = value.strip()
    if not value.isdecimal() or len(value) > 10:
        raise ValueError("参会人数必须是正整数。")
    #2. 人数为零时不参与容量筛选和评分。
    people = int(value)
    if people < 1:
        raise ValueError("参会人数必须是正整数。")
    return people


def validate_time_slot(day, start, end):
    """查询和预约共用同一套日期、时间检查。"""
    #1. 先检查日期、开始和结束时间是否都填了。
    if not (day.strip() and start.strip() and end.strip()):
        raise ValueError("请填完整预约日期、开始时间和结束时间。")
    #2. 把日期文字转成日期对象，自动识别不存在的日期。
    try:
        meeting_date = datetime.strptime(day.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("请填写有效的日期，格式为 年-月-日。")

    #3. 用 24 小时制读取开始和结束时间。
    try:
        start_time = datetime.strptime(start.strip(), "%H:%M").time()
        end_time = datetime.strptime(end.strip(), "%H:%M").time()
    except ValueError:
        raise ValueError("请按 24 小时制填写时间，例如 09:30。")

    #4. 只接受同一天内尚未开始、时长为正的预约。
    if start_time >= end_time:
        raise ValueError("结束时间必须晚于开始时间，暂不支持跨天预约。")
    if datetime.combine(meeting_date, start_time) <= datetime.now():
        raise ValueError("请选择尚未开始的会议时间。")
    return meeting_date, start_time, end_time


def validate_booking(subject, day, start, end, people, devices):
    """一条预约在同一天内开始和结束，时间精确到分钟。"""
    #1. 清除主题两端的空格，再检查长度。
    subject = subject.strip()
    if not subject or len(subject) > 200:
        raise ValueError("请填写 1 到 200 个字符的会议主题。")

    #2. 复用查询时的日期和时间规则。
    meeting_date, start_time, end_time = validate_time_slot(day, start, end)
    #3. 确保人数能转成正整数。
    people = validate_people(people)

    #4. 用字典组织一条预约，键名对应 bookings 表中的字段。
    return {
        "subject": subject,
        "meeting_date": meeting_date,
        "start_time": start_time,
        "end_time": end_time,
        "participants": people,
        "required_equipment": "、".join(devices),
    }


def check_room_requirements(room, booking):
    """提交前按会议室当前的容量和设备重新核对。"""
    #1. 核对房间是否存在、座位是否足够。
    if room is None:
        raise ValueError("该会议室已被删除，请关闭窗口后重新查询。")
    if booking["participants"] > room["capacity"]:
        raise ValueError(f"这间会议室最多容纳 {room['capacity']} 人，请调整人数或另选会议室。")

    #2. 逐项检查需求，缺少任何一种设备都要提示。
    available = room["equipment"].split("、")
    for device in booking["required_equipment"].split("、"):
        if device and device not in available:
            raise ValueError(f"这间会议室没有{device}，请调整需求或另选会议室。")


def filter_bookings(bookings, keyword="", day_text="", status="全部"):
    """按主题、会议日期和预约状态筛选，返回新列表，保留原来的顺序。"""
    #1. 去掉首尾空格，英文关键词统一转成小写。
    keyword = keyword.strip().lower()
    day_text = day_text.strip()

    #2. 填写了日期才转换。查询历史记录时允许选择过去的日期。
    day = None
    if day_text:
        try:
            day = datetime.strptime(day_text, "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("请输入有效的会议日期，例如 2026-12-23。")

    #3. 逐条检查预约字典，遇到不符合的条件就跳到下一条。
    result = []
    for booking in bookings:
        if keyword and keyword not in booking["subject"].lower():
            continue
        if day is not None and booking["meeting_date"] != day:
            continue
        if status != "全部" and booking["status"] != status:
            continue

        #4. 只有满足所有已填条件的预约，才放进结果列表。
        result.append(booking)

    return result
