"""冲突时优先保留原时段，也为想使用原会议室的人保留改期选项。"""

from datetime import datetime

from services.overview import busy_rooms, room_options
from services.rooms import matching_rooms


def nearby_periods(period):
    """从原时刻向前后每次移动半小时。相同距离优先推迟，起止时间同步移动。"""
    #1. 把起止时刻换算为当天的分钟数，便于整体平移。
    day, start, end = period
    first = start.hour * 60 + start.minute
    last = end.hour * 60 + end.minute
    now = datetime.now()
    #2. 按半小时逐步扩大范围，同样距离时先考虑推迟。
    for distance in range(30, 1440, 30):
        for offset in (distance, -distance):
            if first + offset < 0 or last + offset >= 1440:
                continue
            new_start = start.replace(hour=(first+offset)//60, minute=(first+offset)%60)
            new_end = end.replace(hour=(last+offset)//60, minute=(last+offset)%60)
            #3. 排除已经开始的时段，按需返回候选时间。
            if datetime.combine(day, new_start) > now:
                yield day, new_start, new_end


def find_choices(rooms, bookings, blocks, room_id, period, people, required,
                 strategy="座位优先", location="", exclude_id=None):
    """返回当前冲突和至多三个备选。修改预约时不与自己冲突。"""
    #1. 修改时先排除原预约，再按当前需求寻找同一时段的其他房间。
    if exclude_id is not None:
        bookings = [b for b in bookings if b["id"] != exclude_id]
    ordered, busy = room_options(rooms, bookings, period, people, required,
                                 blocks, strategy, location)
    others = [(r, period) for r in ordered if "score" in r and r["id"] != room_id]

    #2. 原房间也必须满足人数和设备。只遍历当天该房间的记录，循环中不查数据库。
    original = [r for r in rooms if r["id"] == room_id]
    original = matching_rooms(original, people, required)
    nearby = []
    if original:
        meetings = [b for b in bookings if b["room_id"] == room_id and b["meeting_date"] == period[0]]
        plans = [b for b in blocks if b["room_id"] == room_id and b["meeting_date"] == period[0]]
        #3. 从最近的时段开始查找，找到三条就停止。
        for slot in nearby_periods(period):
            if not busy_rooms(meetings, plans, slot):
                nearby.append((original[0], slot))
                if len(nearby) == 3:
                    break

    #4. 两类均有结果时，为原房间至少留一个名额。
    if nearby:
        others = others[:2]
    return busy.get(room_id), (others + nearby)[:3]
