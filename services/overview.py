"""首页的数据处理：选择预约时段、区分状态、筛选推荐、整理近期日程。"""

from datetime import datetime, timedelta

from services.booking import ACTIVE
from services.recommend import recommend_rooms


def default_period():
    """优先选择下一个整点，傍晚后默认选择次日上午。"""
    #1. 取下一个整点，傍晚之后默认安排到次日上午。
    start = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    if start.hour >= 18:
        start = (start + timedelta(days=1)).replace(hour=9)
    elif start.hour < 8:
        start = start.replace(hour=8)
    end = start + timedelta(hours=1)
    return start.date().isoformat(), start.strftime("%H:%M"), end.strftime("%H:%M")


def busy_rooms(bookings, blocks, period):
    """以房间编号为键，查出当前时段的冲突；停用原因优先显示。"""
    #1. 将时刻转成补零的时分字符串，统一比较预约与停用时段。
    day, start, end = period
    start, end = start.strftime("%H:%M"), end.strftime("%H:%M")
    busy = {}
    #2. 先检查预约，再检查停用，令停用原因优先显示。
    for records, active in ((bookings, ACTIVE), (blocks, ("生效",))):
        for item in records:
            if item["status"] not in active or item["meeting_date"] != day:
                continue
            if item["start_time"] < end and item["end_time"] > start:
                busy[item["room_id"]] = item
    return busy


def room_options(rooms, bookings, period, people, required, blocks=(),
                 strategy="座位优先", location=""):
    """全部会议室均可查看，可预约的会议室才参与推荐。"""
    #1. 合并有效预约与停用计划，找出尚未占用的会议室。
    busy = busy_rooms(bookings, blocks, period)
    free = [room for room in rooms if room["id"] not in busy]
    #2. 只给空闲房间评分，排序规则由推荐模块统一维护。
    ranked = recommend_rooms(free, bookings, period[0], people, required, strategy, location)

    #3. 按推荐顺序展示符合要求的会议室，其余房间仍可在“全部”中查看。
    ranked_ids = {room["id"] for room in ranked}
    others = [room for room in rooms if room["id"] not in ranked_ids]
    return ranked + others, busy


def daily_bookings(bookings, day):
    """只统计指定日期有效的会议。"""
    #1. 筛出当天有效的预约，按开始时间和编号排序。
    active = []
    for booking in bookings:
        if booking["status"] in ACTIVE and booking["meeting_date"] == day:
            active.append(booking)
    return sorted(active, key=lambda b: (b["meeting_date"], b["start_time"], b["id"]))


def weekly_data(bookings, first_day):
    """从选定日期开始，统计连续七天的预约数量和取消情况。"""
    #1. 使用日期之差作为列表下标，七天都没有预约时仍显示完整日期。
    amounts = [0] * 7
    cancelled = released = 0
    for booking in bookings:
        index = (booking["meeting_date"] - first_day).days
        if 0 <= index < 7:
            if booking["status"] == "已取消":
                cancelled += 1
            elif booking["status"] == "未签到释放":
                released += 1
            else:
                amounts[index] += 1
    #2. 折线图和柱状图用每天的数量，饼图分别显示有效、取消和释放的数量。
    return amounts, cancelled, released
