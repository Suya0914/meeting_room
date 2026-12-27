"""用 Python 分析会议室和预约数据。"""

from datetime import datetime
from services.booking import ACTIVE


def count_bookings_by_room(rooms, bookings):
    """返回一个字典：键是会议室编号，值是该会议室有效的预约次数。"""
    #1. 给每间会议室设置初始值 0，没被预约过的会议室也能出现在结果中。
    counts = {}
    for room in rooms:
        room_id = room["id"]
        counts[room_id] = 0

    #2. 逐条检查预约，只统计有效预约。
    for booking in bookings:
        if booking["status"] not in ACTIVE:
            continue

        #3. 用会议室编号找到对应的计数，每条预约加 1 次。
        room_id = booking["room_id"]
        counts[room_id] += 1

    #4. 所有预约都检查完后，再返回统计结果。
    return counts


def sum_minutes_by_room(rooms, bookings):
    """按会议室编号累计有效的预约时长，单位为分钟。"""
    #1. 给每间会议室设置初始值 0 分钟。
    minutes = {}
    for room in rooms:
        minutes[room["id"]] = 0

    #2. 跳过已取消和已释放的预约，统计范围与预约次数保持一致。
    for booking in bookings:
        if booking["status"] not in ACTIVE:
            continue

        #3. 每场会议都在同一天内，把“时:分”字符串转换成 datetime 对象。
        start = datetime.strptime(booking["start_time"], "%H:%M")
        end = datetime.strptime(booking["end_time"], "%H:%M")

        #4. 两个时间相减得到 timedelta 对象，再把总秒数换算成整数分钟。
        duration = end - start
        meeting_minutes = int(duration.total_seconds() // 60)

        #5. 这次加的是会议持续的分钟数，而不是固定加 1。
        room_id = booking["room_id"]
        minutes[room_id] += meeting_minutes

    return minutes


def format_minutes(total_minutes):
    """把总分钟数显示为小时和分钟，累计超过 24 小时也不归零。"""
    #1. 整除得到完整小时数，取余得到不足一小时的分钟数。
    hours = total_minutes // 60
    minutes = total_minutes % 60

    #2. 不足一小时或正好整点时，省略值为 0 的部分。
    if hours == 0:
        return f"{minutes} 分钟"
    if minutes == 0:
        return f"{hours} 小时"
    return f"{hours} 小时 {minutes} 分钟"


def average_seat_usage(rooms, bookings):
    """按当前容量计算各会议室的平均座位利用率，每场有效的预约权重相同。"""
    #1. 按会议室编号记录容量，并为每间会议室准备一个空列表。
    capacities = {}
    rates = {}
    for room in rooms:
        room_id = room["id"]
        capacities[room_id] = room["capacity"]
        rates[room_id] = []

    #2. 计算每场预约的座位利用率，放入对应会议室的列表。
    for booking in bookings:
        if booking["status"] not in ACTIVE:
            continue
        room_id = booking["room_id"]
        rate = booking["participants"] / capacities[room_id] * 100
        rates[room_id].append(rate)

    #3. 分组求平均，只在最后保留一位小数，避免每场都舍入带来误差。
    averages = {}
    for room_id, room_rates in rates.items():
        if room_rates:
            average = sum(room_rates) / len(room_rates)
            averages[room_id] = round(average, 1)
        else:
            #4. 没有预约时不能除以 0，用 None 表示暂无数据。
            averages[room_id] = None

    return averages


def cancellation_stats(bookings):
    """计算所有会议室的整体取消率，每条预约只计一次。"""
    #1. 取出全部预约的数量，已取消的记录也在分母中。
    total = len(bookings)
    cancelled = released = 0

    #2. 遍历预约列表，分别累计主动取消与未签到释放。
    for booking in bookings:
        if booking["status"] == "已取消":
            cancelled += 1
        elif booking["status"] == "未签到释放":
            released += 1

    #3. 没有预约时不做除法，区分“暂无数据”和“取消率为 0%”。
    if total == 0:
        rate = None
    else:
        rate = round(cancelled / total * 100, 1)

    #4. 返回原始数量和百分比，画图时用数量，显示时用百分比。
    return {
        "total": total,
        "cancelled": cancelled,
        "released": released,
        "active": total - cancelled - released,
        "rate": rate,
    }


def count_bookings_by_hour(bookings):
    """按星期和小时累计预约数。一场会议在覆盖的每个小时内只计一次。"""
    #1. 创建 7 行、24 列的二维列表。每次循环都新建一行，避免各行互相影响。
    grid = []
    for day in range(7):
        grid.append([0] * 24)

    #2. 跳过已取消和已释放的预约。weekday() 用 0 表示周一，6 表示周日。
    for booking in bookings:
        if booking["status"] not in ACTIVE:
            continue
        day = booking["meeting_date"].weekday()
        start = datetime.strptime(booking["start_time"], "%H:%M")
        end = datetime.strptime(booking["end_time"], "%H:%M")

        #3. range 不包含终点。11:00 结束不占 11 点这一格，11:01 结束则要计入。
        stop_hour = end.hour
        if end.minute > 0:
            stop_hour += 1

        #4. 用星期选行，用小时选列，给该场会议覆盖的每一格加 1。
        for hour in range(start.hour, stop_hour):
            grid[day][hour] += 1

    return grid


def find_peak_hours(grid):
    """找出最高预约数和所有并列的高峰时段。"""
    #1. 依次检查每一行和每一列，保留星期和小时两个下标。
    highest = 0
    peaks = []
    for day, row in enumerate(grid):
        for hour, count in enumerate(row):
            #2. 发现更高的值就替换原结果；遇到并列值则追加，排除零预约。
            if count > highest:
                highest = count
                peaks = [(day, hour)]
            elif count == highest and count > 0:
                peaks.append((day, hour))

    return highest, peaks
