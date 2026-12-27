"""给已通过时段、容量和设备筛选的会议室评分，不访问数据库和界面。"""


from services.room_stats import sum_minutes_by_room
from services.rooms import matching_rooms

STRATEGIES = ("座位优先", "均衡使用", "位置优先")


def recent_minutes(rooms, bookings, day):
    """按所选日期及之前六天的有效预约分钟数衡量负载。"""
    #1. 只保留候选房间在所选日期及前六天内的记录。
    room_ids = {room["id"] for room in rooms}
    recent = [b for b in bookings if b["room_id"] in room_ids
              and 0 <= (day - b["meeting_date"]).days < 7]
    return sum_minutes_by_room(rooms, recent)


def score_room(room, people, required):
    """返回百分制推荐分和推荐理由。人数必须是正整数。"""
    #1. 计算座位利用率，并记录本次会议剩余的座位数。
    capacity = room["capacity"]
    seat_ratio = people / capacity
    reason = f"余 {capacity - people} 座"

    #2. 没有设备需求时，座位利用率占全部分值。
    if not required:
        return round(100 * seat_ratio, 1), reason

    #3. 已满足全部需求，再计算会用到的设备占比。
    devices = set(room["equipment"].split("、"))
    device_ratio = len(required) / len(devices)
    #4. 按座位 80 分、设备 20 分加权，保留一位小数。
    score = 80 * seat_ratio + 20 * device_ratio
    reason += f" · 设备用 {len(required)}/{len(devices)} 种"
    return round(score, 1), reason


def rank_rooms(rooms, people, required, strategy="座位优先", location="", minutes=None):
    """先看偏好，再看匹配分。偏好不改变容量、设备和空闲要求。"""
    #1. 复制每个候选房间，分别计算匹配得分和偏好顺序。
    ranked = []
    keyword = location.strip().casefold()
    for room in rooms:
        candidate = room.copy()
        score, reason = score_room(room, people, required)
        #2. 偏好值越小越靠前。原评分独立显示，便于解释推荐次序。
        priority = 0
        if strategy == "均衡使用":
            priority = minutes[room["id"]]
            reason = f"七日已约 {priority} 分钟"
        elif strategy == "位置优先" and keyword:
            matched = keyword in room["location"].casefold()
            priority = 0 if matched else 1
            reason = "位置匹配" if matched else "其他位置"
        candidate["priority"] = priority
        candidate["score"] = score
        candidate["reason"] = reason
        ranked.append(candidate)

    #3. 先比较偏好值，再按匹配分降序、容量和编号升序排列。
    return sorted(ranked, key=lambda r: (r["priority"], -r["score"], r["capacity"], r["id"]))

def recommend_rooms(free, bookings, day, people, required, strategy, location):
    """首页、管理页和备选方案共用的筛选与排序流程。"""
    #1. 在空闲房间中按容量和设备筛选。条件不完整时只查询，不评分。
    candidates = matching_rooms(free, people, required)
    if people is None or day is None:
        return candidates

    #2. 只有均衡使用策略需要累计所选日及前六天的有效预约分钟数。
    minutes = None
    if strategy == "均衡使用":
        minutes = recent_minutes(candidates, bookings, day)

    #3. 用统一的排序规则生成匹配分和推荐理由。
    return rank_rooms(candidates, people, set(required), strategy, location, minutes)
