"""程序入口，负责连接数据库、装配窗口和退出清理。"""

import tkinter as tk
from tkinter import messagebox
from mysql.connector import Error

from ui.dashboard import create_dashboard
from data.database import connect_database, init_database
from common.display import enable_hd
from ui.profile_view import ask_value
from ui.room_form import open_management
from common.theme import setup_theme


def main():
    #1. 先隐藏主窗口，让用户输入本机数据库密码。
    enable_hd()
    window = tk.Tk()
    window.title("会议室预约与资源分配管理系统")
    setup_theme(window)
    window.withdraw()
    password = ask_value(window, "校园会议室预约", "请输入本机数据库密码", password=True)
    if password is None:
        window.destroy()
        return

    #2. 连接 MySQL，初始化三张业务表并补查超时预约。
    conn = None
    try:
        conn = connect_database(password)
        init_database(conn)
        #3. 创建界面，显示主窗口并等待用户操作。
        create_dashboard(window, conn, lambda refresh, prefs: open_management(window, conn, refresh, prefs))
        window.deiconify()
        window.mainloop()
    except Error:
        messagebox.showerror("数据库连接失败", "请检查数据库服务、账号、密码和建库权限。", parent=window)
        window.destroy()
    finally:
        #4. 退出时关闭数据库连接。
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()
