"""
测试：验证日期过滤修复

问题：用户设置的日期范围（例如 2026-01-03 到 2026-02-02）与实际过滤不一致
原因：之前 max_cursor 被强制设置为 0，导致总是从最新作品开始翻页
修复：正确地设置 max_cursor 为结束日期时间戳，min_cursor 为开始日期时间戳

核心库的翻页逻辑：
- max_cursor: 当前翻页游标（开始时为结束日期，往后逐渐减小）
- min_cursor: 停止点（当 max_cursor < min_cursor 时停止翻页）
"""

from f2.utils.utils import interval_2_timestamp, timestamp_2_str


def test_date_range_filter():
    """测试日期范围过滤"""
    # 用户设置的时间范围
    interval = "2026-01-03|2026-02-02"

    # 修复后的逻辑
    min_cursor = interval_2_timestamp(
        interval, date_type="start"
    )  # 2026-01-03 00:00:00
    max_cursor = interval_2_timestamp(interval, date_type="end")  # 2026-02-02 23:59:59

    # 验证
    min_time_str = timestamp_2_str(min_cursor)
    max_time_str = timestamp_2_str(max_cursor)

    print(f"测试用例：日期范围过滤")
    print(f"用户设置的时间范围: {interval}")
    print(f"转换结果:")
    print(f"  min_cursor (停止点): {min_cursor} -> {min_time_str}")
    print(f"  max_cursor (翻页起点): {max_cursor} -> {max_time_str}")
    print()

    # 验证时间戳正确
    assert (
        "2026-01-03 00-00-00" in min_time_str
    ), f"Expected '2026-01-03 00-00-00' in {min_time_str}"
    assert (
        "2026-02-02 23-59-59" in max_time_str
    ), f"Expected '2026-02-02 23-59-59' in {max_time_str}"

    # 验证 min_cursor 小于 max_cursor
    assert (
        min_cursor < max_cursor
    ), f"min_cursor ({min_cursor}) should be < max_cursor ({max_cursor})"

    print("✅ 所有验证通过！")
    print()
    print("翻页流程：")
    print(f"1. 开始翻页，从 {max_time_str} 开始")
    print(f"2. 继续翻页，作品时间逐渐变早")
    print(f"3. 当翻到的作品时间早于 {min_time_str} 时停止")
    print()


if __name__ == "__main__":
    test_date_range_filter()
