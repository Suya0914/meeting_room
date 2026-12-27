"""会议室的输入检查和筛选规则。这个模块不依赖数据库或图形界面。"""


def validate_room(name, location, capacity_text):
    """检查表单内容，返回去掉首尾空格的名称、位置和整数容量。"""
    #1. 去掉输入内容两端的空格。
    name = name.strip()
    location = location.strip()
    capacity_text = capacity_text.strip()
    #2. 名称和位置必填，长度不能超过数据库字段限制。
    if not name or not location:
        raise ValueError("请填写会议室名称和位置。")
    if len(name) > 100 or len(location) > 100:
        raise ValueError("名称和位置各不能超过 100 个字符。")
    #3. 检查容量能否存为正整数。
    if not capacity_text.isdecimal():
        raise ValueError("容量必须是正整数，例如 20。")
    #4. rooms 表的 capacity 是 MySQL 有符号 INT。
    if len(capacity_text) > 10 or not 1 <= int(capacity_text) <= 2147483647:
        raise ValueError("容量应在 1 到 2147483647 之间。")
    return name, location, int(capacity_text)


def filter_by_capacity(rooms, people):
    """从会议室列表中找出座位足够的房间，保留原列表。"""
    #1. 用新列表收集满足人数要求的房间。
    matches = []
    for room in rooms:
        #2. 座位数等于人数时也保留这间会议室。
        if room["capacity"] >= people:
            matches.append(room)
    return matches


def filter_by_equipment(rooms, required):
    """只保留具备全部所需设备的会议室。没有勾选设备时，所有房间都符合。"""
    matches = []
    for room in rooms:
        #1. 按顿号拆成完整的设备名称，区分白板和电子白板。
        available = room["equipment"].split("、")
        #2. 检查需求集合是否为现有设备的子集。
        if required.issubset(available):
            matches.append(room)
    return matches

def matching_rooms(rooms, people, required):
    """允许管理页只按设备查询，输入人数后再限制容量。"""
    #1. 人数留空时，保留所有容量的房间。
    if people is not None:
        rooms = filter_by_capacity(rooms, people)
    #2. 用集合判断每种所需设备是否都已配备。
    return filter_by_equipment(rooms, set(required))
