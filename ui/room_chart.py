"""用 Matplotlib 绘制会议室预约统计柱状图、环形图和热力图。"""

from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import MaxNLocator, PercentFormatter

# 与首页图表统一，依次为青绿、黛蓝、杏色、朱红和草绿。
CHART_COLORS = ["#7EAA98", "#8FA9AF", "#DEB28A", "#D78E7B", "#B5B999"]
WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


def draw_booking_chart(ax, rooms, data, ylabel="预约次数", percentage=False):
    """使用表格已有的统计结果，每间会议室对应一根柱子。"""
    #1. 刷新前清除旧图，没有会议室时保留空白画布。
    ax.clear()
    ax.set_aspect("auto")  # 从环形图切换回来时，恢复柱状图的宽高比例。
    if not rooms:
        ax.set_axis_off()
        return
    ax.set_axis_on()

    #2. 按相同顺序收集横轴标签和柱子的高度。
    labels = []
    values = []
    bar_labels = []
    for room in rooms:
        name = room["name"]
        if len(name) > 7:
            name = name[:6] + "…"
        labels.append(f"{room['id']} · {name}")
        value = data[room["id"]]
        if value is None:
            #3. 无数据的会议室只保留横轴位置，不能标成 0%。
            values.append(0)
            bar_labels.append("暂无数据")
        else:
            values.append(value)
            bar_labels.append(f"{value:.1f}%" if percentage else str(value))

    #4. 用数字表示每根柱子的位置，再给这些位置标上编号和名称。
    positions = range(len(rooms))
    bars = ax.bar(positions, values, width=0.52, color=CHART_COLORS)
    ax.set_xlim(-0.6, len(rooms) - 0.4)
    ax.set_ylabel(ylabel, fontfamily="Microsoft YaHei", color="#48695E")

    #5. 利用率用百分比刻度，次数和分钟数用整数刻度。
    if percentage:
        ax.set_ylim(0, max(100, max(values)) * 1.2)
        if max(values) <= 100:
            ax.set_yticks(range(0, 101, 20))
        else:
            #6. 会议室缩容后，历史预约人数可能超过当前容量。
            ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
        ax.yaxis.set_major_formatter(PercentFormatter(xmax=100, decimals=0))
    else:
        ax.set_ylim(0, max(1, max(values) * 1.22))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
    ax.bar_label(bars, labels=bar_labels, padding=4, fontsize=11, color="#324C43",
                 fontfamily="Microsoft YaHei", fontweight="bold")

    #7. 将浅色网格放在柱子后面，便于比较不同会议室。
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#E4EBEF")
    ax.tick_params(length=0, pad=7, colors="#324C43")
    for border in ax.spines.values():
        border.set_visible(False)

    #8. 最后设置横轴中文字体，会议室名称按普通文字显示。
    ax.set_xticks(positions, labels, fontfamily="Microsoft YaHei", fontsize=9, parse_math=False)


def draw_cancellation_chart(ax, stats):
    """用三段圆环区分主动取消、有效预约和超时释放，中心标出整体取消率。"""
    #1. 没有记录时无法计算占比，显示提示，不画空饼图。
    ax.clear()
    ax.set_axis_off()
    if stats["rate"] is None:
        ax.text(0.5, 0.5, "暂无预约记录，无法计算取消率", transform=ax.transAxes,
                ha="center", va="center", fontfamily="Microsoft YaHei", color="#48695E")
        return

    #2. 用实际条数决定扇区大小，淡粉表示已取消，薄荷绿表示有效预约。
    sizes = [stats["cancelled"], stats["active"], stats["released"]]
    colors = [CHART_COLORS[3], CHART_COLORS[0], "#DDA259"]
    wedges, _ = ax.pie(sizes, colors=colors, startangle=90, counterclock=False,
                       wedgeprops={"width": 0.30})

    #3. 在圆环中间显示取消率，保留一位小数。
    ax.text(0, 0.08, f"{stats['rate']:.1f}%", ha="center", va="center",
            fontsize=20, fontweight="bold", color="#324C43")
    ax.text(0, -0.21, "预约取消率", ha="center", va="center",
            fontfamily="Microsoft YaHei", fontsize=11, color="#48695E")

    #4. 把三类记录的条数放在右侧，即使某一类为 0 也能看到。
    labels = [f"已取消   {sizes[0]} 条", f"有效预约   {sizes[1]} 条", f"未签到释放   {sizes[2]} 条"]
    ax.set_xlim(-1.15, 2.6)
    ax.set_ylim(-1.12, 1.12)
    ax.legend(wedges, labels, loc="center left", bbox_to_anchor=(0.64, 0.5),
              frameon=False, labelspacing=1.4, labelcolor="#324C43",
              prop={"family": "Microsoft YaHei", "size": 12})


def draw_peak_heatmap(ax, grid, highest):
    """横轴是小时，纵轴是星期，暖色表示预约更集中。"""
    #1. 清除上一张图，没有有效预约时不标注高峰。
    ax.clear()
    ax.set_aspect("auto")
    if highest == 0:
        ax.set_axis_off()
        ax.text(0.5, 0.5, "暂无有效预约，无法分析高峰时段", transform=ax.transAxes,
                ha="center", va="center", fontfamily="Microsoft YaHei", color="#48695E")
        return
    ax.set_axis_on()

    #2. 从浅蓝过渡到暖黄和珊瑚红，零预约的格子使用浅灰色。
    colors = ["#EEF3F6", CHART_COLORS[1], CHART_COLORS[2], CHART_COLORS[3]]
    palette = LinearSegmentedColormap.from_list("booking_heat", colors)
    ax.imshow(grid, cmap=palette, vmin=0, vmax=highest, aspect="auto", interpolation="nearest")

    #3. 标出 24 个小时和一周 7 天，用白线分隔相邻格子。
    ax.set_xticks(range(24), [f"{hour:02d}" for hour in range(24)], fontsize=9)
    ax.set_yticks(range(7), WEEKDAYS, fontfamily="Microsoft YaHei", fontsize=10)
    ax.set_xlabel("时段起点（小时）", fontfamily="Microsoft YaHei", color="#48695E", labelpad=10)
    ax.set_xticks([x - 0.5 for x in range(25)], minor=True)
    ax.set_yticks([y - 0.5 for y in range(8)], minor=True)
    ax.grid(which="minor", color="white", linewidth=1.5)
    ax.tick_params(which="both", length=0, pad=6, colors="#324C43")
    for border in ax.spines.values():
        border.set_visible(False)

    #4. 在有预约的格子中写出条数，最高值用粗体突出显示。
    for day, row in enumerate(grid):
        for hour, count in enumerate(row):
            if count > 0:
                weight = "bold" if count == highest else "normal"
                ax.text(hour, day, str(count), ha="center", va="center", fontsize=9,
                        color="#162E40", fontweight=weight)
