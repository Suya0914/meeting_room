"""连接本机 MySQL，管理会议室和预约数据。"""

import mysql.connector

from services.booking import check_room_requirements
from data.attendance_store import OCCUPIED, prepare_attendance, release_overdue
from data.maintenance_store import BLOCK_CONDITION, check_block, create_blocks_table

DB_USER = "root"  # 如果平时用其他 MySQL 账号，在这里修改用户名。
DB_PORT = 3306


def connect_database(password):
    """先连接 MySQL 服务，此时项目数据库可能还没有创建。"""
    #1. 连接本机服务，暂不指定数据库以支持首次启动。
    return mysql.connector.connect(
        host="127.0.0.1", port=DB_PORT, user=DB_USER, password=password,
        charset="utf8mb4", autocommit=True, connection_timeout=5,
    )


def init_database(conn):
    """先准备会议室表，再创建引用它的预约表。"""
    cursor = conn.cursor()
    try:
        #1. 创建项目数据库，并将它设为当前数据库。
        cursor.execute("CREATE DATABASE IF NOT EXISTS python_meeting_room CHARACTER SET utf8mb4")
        cursor.execute("USE python_meeting_room")

        #2. 检查会议室表是否存在，避免重启时重复插入示例。
        cursor.execute("SHOW TABLES LIKE 'rooms'")
        if cursor.fetchone() is None:
            cursor.execute("""
                CREATE TABLE rooms (
                    id INT PRIMARY KEY AUTO_INCREMENT,
                    name VARCHAR(100) NOT NULL,
                    location VARCHAR(100) NOT NULL,
                    capacity INT NOT NULL CHECK (capacity > 0),
                    equipment VARCHAR(255) NOT NULL
                )
            """)
            #3. 仅在首次创建会议室表时写入三条示例。
            sample_rooms = [
                ("明德会议室", "教学楼 101", 10, "投影仪、白板"),
                ("求知会议室", "教学楼 202", 20, "投影仪、音响"),
                ("创新会议室", "综合楼 301", 50, "投影仪、音响、白板"),
            ]
            cursor.executemany(
                "INSERT INTO rooms (name, location, capacity, equipment) VALUES (%s, %s, %s, %s)",
                sample_rooms,
            )

        #4. 补建预约表和停用表，避免重复写入示例房间。
        create_bookings_table(cursor)
        create_blocks_table(cursor)
        #5. 升级旧表后再处理关闭程序期间积压的未签到记录。
        prepare_attendance(cursor)
        release_overdue(conn)
    finally:
        cursor.close()


def create_bookings_table(cursor):
    """一间会议室可以有多条预约。取消时保留记录，供历史查询和统计使用。"""
    #1. 用外键关联房间，分别保存签到时间、释放时间和释放原因。
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INT PRIMARY KEY AUTO_INCREMENT,
            room_id INT NOT NULL,
            subject VARCHAR(200) NOT NULL,
            meeting_date DATE NOT NULL,
            start_time TIME NOT NULL,
            end_time TIME NOT NULL,
            participants INT NOT NULL CHECK (participants > 0),
            required_equipment VARCHAR(255) NOT NULL DEFAULT '',
            status ENUM('已预约','已取消','未签到','已签到','未签到释放') NOT NULL DEFAULT '未签到',
            checked_at DATETIME NULL,
            released_at DATETIME NULL,
            release_reason VARCHAR(100) NULL,

            CHECK (CHAR_LENGTH(TRIM(subject)) > 0),
            CHECK (start_time >= '00:00:00' AND start_time < end_time
                   AND end_time < '24:00:00'),
            FOREIGN KEY (room_id) REFERENCES rooms(id) ON DELETE RESTRICT
        ) ENGINE=InnoDB
    """)


# 查询空闲房间和提交预约时共用这段条件。占位符依次对应日期、新结束、新开始。
CONFLICT_CONDITION = f"""
    meeting_date = %s AND {OCCUPIED}
    AND start_time < %s AND end_time > %s
"""


def get_rooms(conn, time_slot=None):
    """给定时段时，排除已预约和停用的会议室。"""
    if time_slot is not None:
        release_overdue(conn)
    cursor = conn.cursor(dictionary=True)
    try:
        #1. 准备基础查询，不填时段时读取所有会议室。
        sql = "SELECT id, name, location, capacity, equipment FROM rooms"
        params = ()
        #2. 指定时段后，用 NOT EXISTS 排除有冲突预约的房间。
        if time_slot is not None:
            day, start, end = time_slot
            sql += f"""
                WHERE NOT EXISTS (
                    SELECT 1 FROM bookings
                    WHERE bookings.room_id = rooms.id AND {CONFLICT_CONDITION}
                ) AND NOT EXISTS (
                    SELECT 1 FROM room_blocks
                    WHERE room_blocks.room_id = rooms.id AND {BLOCK_CONDITION}
                )
            """
            params = (day, end, start, day, end, start)
        #3. 按编号排序，每间会议室返回一个字典。
        cursor.execute(sql + " ORDER BY id", params)
        return cursor.fetchall()
    finally:
        cursor.close()


def get_room(conn, room_id):
    """根据主键读取一间会议室，查不到时返回 None。"""
    cursor = conn.cursor(dictionary=True)
    try:
        #1. 按主键定位记录，(room_id,) 是只含一个元素的元组。
        cursor.execute(
            "SELECT id, name, location, capacity, equipment FROM rooms WHERE id = %s",
            (room_id,),
        )
        #2. 取出唯一一行，查不到时返回 None。
        return cursor.fetchone()
    finally:
        cursor.close()


def room_exists(conn, name, location, exclude_id=None):
    """检查同名同位置的记录。修改时排除当前会议室。"""
    #1. 按名称和位置查重，允许不同地点使用同一名称。
    sql = "SELECT id FROM rooms WHERE name = %s AND location = %s"
    params = [name, location]
    #2. 编辑时排除本条记录，否则只修改容量也会被判为重复。
    if exclude_id is not None:
        sql += " AND id <> %s"
        params.append(exclude_id)

    #3. 只需知道有没有重复记录，找到一行就可以停止。
    cursor = conn.cursor()
    try:
        cursor.execute(sql + " LIMIT 1", params)
        return cursor.fetchone() is not None
    finally:
        cursor.close()


def add_room(conn, name, location, capacity, equipment):
    """同名且同位置时返回 None，保存成功时返回新会议室的编号。"""
    #1. 先检查同一地点是否已有同名会议室。
    if room_exists(conn, name, location):
        return None

    cursor = conn.cursor()
    try:
        #2. 分别传入 SQL 和数据，名称中的单引号也能正确保存。
        sql = "INSERT INTO rooms (name, location, capacity, equipment) VALUES (%s, %s, %s, %s)"
        cursor.execute(sql, (name, location, capacity, equipment))
        #3. 把新生成的编号交给界面，用来选中新行。
        return cursor.lastrowid
    finally:
        cursor.close()


def update_room(conn, room_id, name, location, capacity, equipment):
    """修改指定编号的会议室，保留原编号。"""
    #1. 排除当前编号后再查重。
    if room_exists(conn, name, location, exclude_id=room_id):
        return None

    cursor = conn.cursor()
    try:
        #2. 用 WHERE 限定编号，只更新选中的会议室。
        sql = """
            UPDATE rooms
            SET name = %s, location = %s, capacity = %s, equipment = %s
            WHERE id = %s
        """
        cursor.execute(sql, (name, location, capacity, equipment, room_id))
        #3. 受影响行数为 0 时，区分内容没变和记录已被删除。
        if cursor.rowcount == 0 and get_room(conn, room_id) is None:
            raise ValueError("这间会议室已不存在，请关闭窗口后重新查询。")
        return room_id
    finally:
        cursor.close()


def delete_room(conn, room_id, name, location):
    """按主键删除，同时核对用户在确认框里看到的名称和位置。"""
    cursor = conn.cursor()
    try:
        #1. 核对编号、名称和位置，避免误删已变更的房间。
        sql = "DELETE FROM rooms WHERE id = %s AND name = %s AND location = %s"
        cursor.execute(sql, (room_id, name, location))
        #2. 只有一行被删除才向界面报告成功。
        return cursor.rowcount == 1
    finally:
        cursor.close()


def has_conflict(cursor, room_id, booking, exclude_id=None):
    """新增时检查所有有效预约，修改时跳过正在修改的那一条。"""
    #1. 找出同一会议室、同一天内与新时段重叠的有效预约。
    sql = f"SELECT id FROM bookings WHERE room_id = %s AND {CONFLICT_CONDITION}"
    params = [room_id, booking["meeting_date"], booking["end_time"], booking["start_time"]]
    #2. 修改时排除当前预约编号，避免只改主题也被判为冲突。
    if exclude_id is not None:
        sql += " AND id <> %s"
        params.append(exclude_id)
    #3. 找到一条其他预约就能确定冲突。
    cursor.execute(sql + " LIMIT 1", params)
    return cursor.fetchone() is not None


def check_availability(cursor, room_id, booking, exclude_id=None):
    """新增和修改共用同一套检查，在保存预约的事务内调用。"""
    #1. 锁定会议室，其他人同时保存这间房的预约时需要等待。
    cursor.execute("SELECT capacity, equipment FROM rooms WHERE id = %s FOR UPDATE", (room_id,))
    #2. 按最新的容量和设备检查，再判断时段是否冲突。
    check_room_requirements(cursor.fetchone(), booking)
    check_block(cursor, room_id, booking["meeting_date"], booking["start_time"], booking["end_time"])
    if has_conflict(cursor, room_id, booking, exclude_id):
        raise ValueError("该时段与已有预约重叠，请调整时间或另选会议室。")


def add_booking(conn, room_id, booking):
    """将检查和写入放在同一事务中，成功后返回预约编号。"""
    cursor = conn.cursor(dictionary=True)
    try:
        #1. 开启事务，让冲突检查和预约写入一起完成。
        release_overdue(conn)
        conn.start_transaction()
        #2. 新增时没有要排除的预约编号。
        check_availability(cursor, room_id, booking)

        #3. 写入预约，编号和预约状态使用数据库默认值。
        sql = """
            INSERT INTO bookings
                (room_id, subject, meeting_date, start_time, end_time, participants, required_equipment)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(sql, (
            room_id, booking["subject"], booking["meeting_date"], booking["start_time"],
            booking["end_time"], booking["participants"], booking["required_equipment"],
        ))
        #4. 取得预约编号并提交事务，其他连接就能读到新记录。
        booking_id = cursor.lastrowid
        conn.commit()
        return booking_id
    except (ValueError, mysql.connector.Error):
        #5. 检查或写入失败时回滚，再把错误交给表单提示。
        conn.rollback()
        raise
    finally:
        cursor.close()


def get_bookings(conn):
    """查询全部预约，包括已取消的记录，按会议日期和开始时间倒序排列。"""
    release_overdue(conn)
    #1. 使用字典游标，界面就可以通过字段名读取每项数据。
    cursor = conn.cursor(dictionary=True)
    try:
        #2. 用预约表的 room_id 匹配会议室表的 id，取出房间名称和位置。
        sql = """
            SELECT b.id, b.room_id, b.subject, r.name AS room_name, r.location, b.meeting_date,
                   TIME_FORMAT(b.start_time, '%H:%i') AS start_time,
                   TIME_FORMAT(b.end_time, '%H:%i') AS end_time,
                   b.participants, b.required_equipment, b.status,
                   b.checked_at, b.released_at, b.release_reason
            FROM bookings AS b
            JOIN rooms AS r ON b.room_id = r.id
            ORDER BY b.meeting_date DESC, b.start_time DESC, b.id DESC
        """
        #3. 执行查询，取回所有匹配的行。没有预约时返回空列表。
        cursor.execute(sql)
        return cursor.fetchall()
    finally:
        #4. 只关闭本次查询的游标，主窗口还要继续使用数据库连接。
        cursor.close()


def cancel_booking(conn, booking_id):
    """只取消尚未开始的有效预约，保留原记录供查询和统计。"""
    cursor = conn.cursor()
    try:
        #1. 按预约编号定位，只修改“未签到”且开始时间晚于现在的记录。
        sql = """
            UPDATE bookings
            SET status = '已取消'
            WHERE id = %s AND status = '未签到'
              AND TIMESTAMP(meeting_date, start_time) > NOW()
        """
        #2. 传入预约编号，连接已开启自动提交。
        cursor.execute(sql, (booking_id,))
        #3. 恰好更新了一行才表示本次取消成功。
        return cursor.rowcount == 1
    finally:
        cursor.close()


def get_editable_booking(conn, booking_id, lock=False):
    """读取可修改的预约，已取消或已开始时返回 None。"""
    #1. 只取原预约的字段，时间格式与表单一致。
    sql = """
        SELECT id, room_id, subject, meeting_date, participants, required_equipment,
               TIME_FORMAT(start_time, '%H:%i') AS start_time,
               TIME_FORMAT(end_time, '%H:%i') AS end_time
        FROM bookings
        WHERE id = %s AND status = '未签到'
          AND TIMESTAMP(meeting_date, start_time) > NOW()
    """
    #2. 打开表单时只读，提交修改时才锁住这条预约。
    if lock:
        sql += " FOR UPDATE"
    cursor = conn.cursor(dictionary=True)
    try:
        #3. 按预约编号查询，最多返回一条记录。
        cursor.execute(sql, (booking_id,))
        return cursor.fetchone()
    finally:
        cursor.close()


def update_booking(conn, original, booking, room_id=None):
    """可采纳备选会议室，始终保留原预约编号。"""
    if room_id is None:
        room_id = original["room_id"]
    booking_id = original["id"]
    cursor = conn.cursor(dictionary=True)
    try:
        #1. 开启事务，检查人数、设备和时间，排除当前预约编号。
        release_overdue(conn)
        conn.start_transaction()
        check_availability(cursor, room_id, booking, exclude_id=booking_id)

        #2. 与打开表单时的记录比较，避免覆盖别人刚保存的修改或取消操作。
        current = get_editable_booking(conn, booking_id, lock=True)
        if current is None or current != original:
            raise ValueError("会议已开始或预约已变更，请关闭表单并刷新预约记录。")

        #3. 按原编号更新，一并保存确认过的会议室。
        sql = """
            UPDATE bookings
            SET room_id = %s, subject = %s, meeting_date = %s, start_time = %s, end_time = %s,
                participants = %s, required_equipment = %s
            WHERE id = %s
        """
        cursor.execute(sql, (
            room_id, booking["subject"], booking["meeting_date"], booking["start_time"],
            booking["end_time"], booking["participants"], booking["required_equipment"], booking_id,
        ))
        #4. 提交修改，返回原编号供界面定位。
        conn.commit()
        return booking_id
    except (ValueError, mysql.connector.Error):
        #5. 如果检查或更新失败，回滚事务，保留原预约。
        conn.rollback()
        raise
    finally:
        cursor.close()
