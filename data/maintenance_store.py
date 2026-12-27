"""管理维护和清洁时段。单独存表，避免计入会议次数和取消率。"""

from datetime import datetime
from mysql.connector import Error

from services.maintenance import validate_block
from data.attendance_store import OCCUPIED, release_overdue


def create_blocks_table(cursor):
    """首次启动新版时补建停用表，不改变原预约数据。"""
    #1. 单独保存停用计划，按房间、日期和状态建立索引。
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS room_blocks (
            id INT PRIMARY KEY AUTO_INCREMENT,
            room_id INT NOT NULL,
            meeting_date DATE NOT NULL,
            start_time TIME NOT NULL,
            end_time TIME NOT NULL,
            kind ENUM('维护', '清洁') NOT NULL,
            reason VARCHAR(100) NOT NULL,
            status ENUM('生效', '已撤销') NOT NULL DEFAULT '生效',
            CHECK (start_time >= '00:00:00' AND start_time < end_time
                   AND end_time < '24:00:00'),
            INDEX (room_id, meeting_date, status),
            FOREIGN KEY (room_id) REFERENCES rooms(id) ON DELETE RESTRICT
        ) ENGINE=InnoDB
    """)


# 统一使用左闭右开区间，结束时刻可以作为下一场的开始时刻。
BLOCK_CONDITION = """
    meeting_date = %s AND status = '生效'
    AND start_time < %s AND end_time > %s
"""


def get_blocks(conn):
    """返回时分字符串，方便首页把停用和预约放到同一张日程里判断。"""
    #1. 联查房间资料和停用计划，统一返回时分字符串。
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT b.id, b.room_id, r.name, r.location, b.meeting_date,
                   TIME_FORMAT(b.start_time, '%H:%i') AS start_time,
                   TIME_FORMAT(b.end_time, '%H:%i') AS end_time,
                   b.kind, b.reason, b.status
            FROM room_blocks b JOIN rooms r ON b.room_id = r.id
            ORDER BY b.meeting_date DESC, b.start_time DESC, b.id DESC
        """)
        return cursor.fetchall()
    finally:
        cursor.close()


def check_block(cursor, room_id, day, start, end):
    """预约、修改和添加停用计划都要检查已生效的停用时段。"""
    #1. 按开始时间取第一条重叠的生效计划。
    cursor.execute(f"""
        SELECT kind, reason, TIME_FORMAT(start_time, '%H:%i') AS start_time,
               TIME_FORMAT(end_time, '%H:%i') AS end_time
        FROM room_blocks WHERE room_id = %s AND {BLOCK_CONDITION}
        ORDER BY start_time LIMIT 1
    """, (room_id, day, end, start))
    block = cursor.fetchone()
    #2. 向表单提供冲突的具体时间、类型和原因。
    if block:
        raise ValueError(f"{block['start_time']}–{block['end_time']} "
                         f"{block['kind']}：{block['reason']}")


def add_block(conn, room_id, day_text, start_text, end_text, kind, reason):
    """锁定房间后再查重。若影响已有会议，列出会议并保留原预约。"""
    #1. 使用业务层检查时段、停用类型和原因。
    day, start, end, reason = validate_block(day_text, start_text, end_text, kind, reason)

    cursor = conn.cursor(dictionary=True)
    try:
        release_overdue(conn)
        conn.start_transaction()
        #2. 预约也先锁同一行，这样两个窗口无法同时抢到同一时段。
        cursor.execute("SELECT id FROM rooms WHERE id = %s FOR UPDATE", (room_id,))
        if cursor.fetchone() is None:
            raise ValueError("会议室已不存在，请刷新。")
        #3. 检查已有停用计划，再查找会受到影响的有效预约。
        check_block(cursor, room_id, day, start, end)
        cursor.execute(f"""
            SELECT id, subject, TIME_FORMAT(start_time, '%H:%i') AS start_time,
                   TIME_FORMAT(end_time, '%H:%i') AS end_time
            FROM bookings WHERE room_id = %s AND meeting_date = %s
              AND {OCCUPIED} AND start_time < %s AND end_time > %s
            ORDER BY start_time
        """, (room_id, day, end, start))
        meetings = cursor.fetchall()
        #4. 最多列出六条受影响的会议，拒绝覆盖已有安排。
        if meetings:
            lines = [f"编号 {m['id']}  {m['start_time']}–{m['end_time']}  {m['subject'][:24]}"
                     for m in meetings[:6]]
            if len(meetings) > 6:
                lines.append(f"另有 {len(meetings)-6} 场，请在预约记录中查看。")
            raise ValueError(f"影响 {len(meetings)} 场预约，请先改期或调整停用时间。\n"
                             + "\n".join(lines))

        #5. 等待锁期间时间可能已经过去，写入前再检查一次。
        if datetime.combine(day, start) <= datetime.now():
            raise ValueError("停用开始时间已过，请调整。")
        cursor.execute("""
            INSERT INTO room_blocks (room_id, meeting_date, start_time, end_time, kind, reason)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (room_id, day, start, end, kind, reason))
        block_id = cursor.lastrowid
        conn.commit()
        return block_id
    except (ValueError, Error):
        #6. 任何一步失败都撤销本次写入。
        conn.rollback()
        raise
    finally:
        cursor.close()


def revoke_block(conn, block_id):
    """撤销未结束的计划，保留原始时段和原因供查询。"""
    #1. 仅撤销尚未结束的有效计划，保留原记录供查询。
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE room_blocks SET status = '已撤销'
            WHERE id = %s AND status = '生效' AND TIMESTAMP(meeting_date, end_time) > NOW()
        """, (block_id,))
        return cursor.rowcount == 1
    finally:
        cursor.close()
