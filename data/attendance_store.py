"""用数据库时间执行签到、超时释放和预约表升级。"""

from mysql.connector import Error

from services.attendance import EARLY_MINUTES, GRACE_MINUTES, validate_check_in
from services.booking import ACTIVE

# 状态来自程序内的固定常量，SQL 与 Python 使用同一套有效状态。
OCCUPIED = "status IN (" + ", ".join(f"'{state}'" for state in ACTIVE) + ")"
START = "TIMESTAMP(meeting_date, start_time)"
END = "TIMESTAMP(meeting_date, end_time)"
OPEN = f"DATE_SUB({START}, INTERVAL {EARLY_MINUTES} MINUTE)"
DEADLINE = f"LEAST(DATE_ADD({START}, INTERVAL {GRACE_MINUTES} MINUTE), {END})"


def prepare_attendance(cursor):
    """只扩展一次表结构，保留原编号、取消记录以及没有签到数据的历史会议。"""
    #1. 读取字段清单，区分旧数据库和已升级的数据库。
    cursor.execute("SHOW COLUMNS FROM bookings")
    fields = {row[0]: row[1] for row in cursor.fetchall()}
    changes = []
    if "未签到释放" not in fields["status"]:
        changes.append("MODIFY status ENUM('已预约','已取消','未签到','已签到','未签到释放') "
                       "NOT NULL DEFAULT '未签到'")
    for name, sql_type in (("checked_at", "DATETIME"), ("released_at", "DATETIME"),
                           ("release_reason", "VARCHAR(100)")):
        if name not in fields:
            changes.append(f"ADD COLUMN {name} {sql_type} NULL")
    #2. 合并缺失字段，只在表结构确实需要升级时执行修改。
    if changes:
        cursor.execute("ALTER TABLE bookings " + ", ".join(changes))
    #3. 新版创建的预约默认未签到。只让旧版中尚未开始的会议加入签到流程。
    cursor.execute(f"UPDATE bookings SET status='未签到' WHERE status='已预约' AND {START}>NOW()")


def release_overdue(conn):
    """可反复执行。只释放未签到且截止时刻已到的记录，同时保留原因和处理时间。"""
    #1. 仅更新过期且仍未签到的行，重复补查不会改写释放时间。
    cursor = conn.cursor()
    try:
        cursor.execute(f"""
            UPDATE bookings SET status='未签到释放', released_at=NOW(),
                release_reason=IF({DEADLINE}={END}, '会议结束前未签到', %s)
            WHERE status='未签到' AND {DEADLINE} <= NOW()
        """, (f"开始后 {GRACE_MINUTES} 分钟内未签到",))
        #2. 返回本次实际释放数，已取消或已签到的行不受影响。
        return cursor.rowcount
    finally:
        cursor.close()


def check_in(conn, booking):
    """先锁预约行，再用数据库当前时间判断，避免等待期间错过截止时间。"""
    #1. 锁定当前预约，防止其他窗口在核对期间修改它。
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cursor.execute("""
            SELECT id, room_id, subject, meeting_date, status,
                   TIME_FORMAT(start_time, '%H:%i') AS start_time,
                   TIME_FORMAT(end_time, '%H:%i') AS end_time
            FROM bookings WHERE id=%s FOR UPDATE
        """, (booking["id"],))
        #2. 与列表中的原记录比对，拒绝过期或重复的签到请求。
        row = cursor.fetchone()
        validate_check_in(row, booking)
        #3. 以取得行锁后的数据库时间判断，起点可签到，截止时刻不可签到。
        cursor.execute(f"""
            UPDATE bookings SET status='已签到', checked_at=NOW()
            WHERE id=%s AND status='未签到' AND NOW()>={OPEN} AND NOW()<{DEADLINE}
        """, (booking["id"],))
        #4. 更新失败时先释放行锁，再补查是否已经超时。
        if cursor.rowcount == 0:
            conn.rollback()
            release_overdue(conn)
            raise ValueError(f"不在签到时段内。会前 {EARLY_MINUTES} 分钟开放，截止后自动释放。")
        conn.commit()
    except (ValueError, Error):
        conn.rollback()
        raise
    finally:
        cursor.close()


def released_count(conn):
    #1. 按释放状态计数，供定时器判断其他窗口是否已经处理了超时记录。
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM bookings WHERE status='未签到释放'")
        return cursor.fetchone()[0]
    finally:
        cursor.close()
