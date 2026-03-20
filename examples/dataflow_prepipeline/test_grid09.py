#!/usr/bin/env python3
"""
GRID-09特征量模式数据解析测试脚本
"""

import os
import sys
from detectors_new import GRID09DetectorNew

def test_grid09_feature_mode():
    """测试GRID-09特征量模式数据解析"""

    # 创建GRID-09探测器实例
    detector = GRID09DetectorNew()

    # 测试数据文件路径
    test_file = 'grid-09onorbit_test2.dat'

    if not os.path.exists(test_file):
        print(f"错误：测试文件 {test_file} 不存在")
        return False

    print(f"开始处理文件: {test_file}")
    print(f"文件大小: {os.path.getsize(test_file) / (1024*1024):.2f} MB")

    # 提取数据包
    print("\n=== 阶段1: 数据包提取 ===")
    valid_frame_data = detector.extract_packets(test_file)

    # 打印提取结果统计
    events_count = len(valid_frame_data.get('EVENTS', [[], [], [], 512])[2]) if 'EVENTS' in valid_frame_data else 0
    hk_count = len(valid_frame_data.get('HOUSEKEEPING', [[], [], [], 498])[2]) if 'HOUSEKEEPING' in valid_frame_data else 0
    hf50ms_count = len(valid_frame_data.get('HIGHFLUX50MS', [[], [], [], [], [], [], 510])[5]) if 'HIGHFLUX50MS' in valid_frame_data else 0
    hf1s_count = len(valid_frame_data.get('HIGHFLUX1S', [[], [], [], [], [], [], 510])[5]) if 'HIGHFLUX1S' in valid_frame_data else 0

    print(f"EVENTS包数量: {events_count}")
    print(f"HOUSEKEEPING包数量: {hk_count}")
    print(f"HIGHFLUX50MS包数量: {hf50ms_count}")
    print(f"HIGHFLUX1S包数量: {hf1s_count}")

    # 解包事件数据
    print("\n=== 阶段2: 数据解包 ===")

    # 解包EVENTS
    if 'EVENTS' in valid_frame_data:
        events_packets = valid_frame_data['EVENTS'][2]
        if events_packets:
            print(f"\n解包EVENTS数据包...")
            events_data = detector.unpack_packets('EVENTS', events_packets)
            print(f"  事件总数: {len(events_data['UTC'][2])}")
            print(f"  通道范围: {events_data['CHANNEL'][2].min()} - {events_data['CHANNEL'][2].max()}")
            print(f"  ADC值范围: {events_data['ADC_VALUE'][2].min()} - {events_data['ADC_VALUE'][2].max()}")

    # 解包HOUSEKEEPING
    if 'HOUSEKEEPING' in valid_frame_data:
        hk_packets = valid_frame_data['HOUSEKEEPING'][2]
        if hk_packets:
            print(f"\n解包HOUSEKEEPING数据包...")
            hk_data = detector.unpack_packets('HOUSEKEEPING', hk_packets)
            print(f"  星务记录数: {len(hk_data['UTC'][2])}")
            print(f"  SiPM温度0范围: {hk_data['SIPM_TEMP0'][2].min()*0.0625:.2f} - {hk_data['SIPM_TEMP0'][2].max()*0.0625:.2f} C")
            print(f"  SiPM温度1范围: {hk_data['SIPM_TEMP1'][2].min()*0.0625:.2f} - {hk_data['SIPM_TEMP1'][2].max()*0.0625:.2f} C")
            print(f"  SiPM温度2范围: {hk_data['SIPM_TEMP2'][2].min()*0.0625:.2f} - {hk_data['SIPM_TEMP2'][2].max()*0.0625:.2f} C")
            print(f"  SiPM温度3范围: {hk_data['SIPM_TEMP3'][2].min()*0.0625:.2f} - {hk_data['SIPM_TEMP3'][2].max()*0.0625:.2f} C")

    # 解包HIGHFLUX50MS
    if 'HIGHFLUX50MS' in valid_frame_data:
        hf50ms_packets = valid_frame_data['HIGHFLUX50MS'][5]
        if hf50ms_packets:
            print(f"\n解包HIGHFLUX50MS数据包...")
            hf50ms_data = detector._unpack_highflux_50ms(hf50ms_packets)
            print(f"  50ms时间bin总数: {len(hf50ms_data['UTC'][2])}")
            print(f"  有效时间bin数: {hf50ms_data['VALIDBIN'][2].sum()}")
            print(f"  通道分布: {[(ch, (hf50ms_data['CHANNEL'][2]==ch).sum()) for ch in range(4)]}")
            print(f"  计数范围: {hf50ms_data['COUNT'][2].min()} - {hf50ms_data['COUNT'][2].max()}")

    # 解包HIGHFLUX1S
    if 'HIGHFLUX1S' in valid_frame_data:
        hf1s_packets = valid_frame_data['HIGHFLUX1S'][5]
        if hf1s_packets:
            print(f"\n解包HIGHFLUX1S数据包...")
            hf1s_data = detector._unpack_highflux_1s(hf1s_packets)
            print(f"  1s时间bin总数: {len(hf1s_data['UTC'][2])}")
            print(f"  有效时间bin数: {hf1s_data['VALIDBIN'][2].sum()}")
            print(f"  通道分布: {[(ch, (hf1s_data['CHANNEL'][2]==ch).sum()) for ch in range(4)]}")
            print(f"  计数范围: {hf1s_data['COUNT'][2].min()} - {hf1s_data['COUNT'][2].max()}")

    print("\n=== 测试完成 ===")
    return True

if __name__ == "__main__":
    success = test_grid09_feature_mode()
    sys.exit(0 if success else 1)
