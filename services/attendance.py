"""定义签到时限，检查预约是否仍可签到。所有时刻以 MySQL 服务器为准。"""

EARLY_MINUTES = 15  # 开会前几分钟可以签到
GRACE_MINUTES = 10  # 开始后宽限几分钟，修改后重启生效
POLL_SECONDS = 30


def validate_check_in(row, booking):
    """对比数据库记录与用户选中的预约。"""
    #1. 防止旧窗口继续办理已经变更的预约。
    if not row or any(row[key] != booking[key] for key in row):
        raise ValueError("预约信息已变更，请刷新并核对。")
    #2. 拒绝重复签到、已取消和已释放的预约。
    if row["status"] != "未签到":
        raise ValueError("只有未签到的预约可办理签到。")
