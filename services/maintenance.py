"""检查维护和清洁计划的输入。"""

from services.booking import validate_time_slot


def validate_block(day_text, start_text, end_text, kind, reason):
    #1. 检查同日时段、停用类型和原因长度。
    day, start, end = validate_time_slot(day_text, start_text, end_text)
    reason = reason.strip()
    if kind not in ("维护", "清洁") or not 1 <= len(reason) <= 100:
        raise ValueError("请选择维护或清洁，填写 1 到 100 个字的原因。")
    #2. 返回已经转换的日期、时间和去除首尾空格的原因。
    return day, start, end, reason
