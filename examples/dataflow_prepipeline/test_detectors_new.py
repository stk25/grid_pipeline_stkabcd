
"""
单元测试模块，用于测试detectors_new.py中的GRID11BDetectorNew和GRID09DetectorNew类

测试覆盖以下功能：
1. 类的初始化
2. 数据包提取功能
3. 数据包解码功能
4. 数据校准功能
5. 能量转换功能
"""

import unittest
import numpy as np
import os
import struct
import tempfile
from unittest.mock import patch, MagicMock

# 导入被测试的类
from detectors_new import GRID11BDetectorNew, GRID09DetectorNew
from detectors import checksum_11b



# #%%

class TestGRID11BDetectorNew(unittest.TestCase):
    """测试GRID11BDetectorNew类的功能"""

    def setUp(self):
        """在测试前创建GRID11BDetectorNew实例"""
        self.detector = GRID11BDetectorNew()

    def test_initialization(self):
        """测试GRID11BDetectorNew的初始化"""
        self.assertEqual(self.detector.detector_name, 'GRID-11B')
        self.assertEqual(self.detector.short_name, '11B')
        self.assertEqual(self.detector.source_pattern, 'JL1PT02A03_*')
        self.assertEqual(self.detector.gagg_channels, [0, 1, 2])
        self.assertIsNotNone(self.detector.lvds_parser)
        self.assertIsNotNone(self.detector.app_parser)
        self.assertIsNotNone(self.detector.tte_parser)
        self.assertIsNotNone(self.detector.spec_parser)
        self.assertIsNotNone(self.detector.hk_parser)
        self.assertIsNotNone(self.detector.event_decoder)
        self.assertIsNotNone(self.detector.spec_decoder)
        self.assertIsNotNone(self.detector.hk_decoder)
        self.assertIsNotNone(self.detector.adc_calibrator)
        self.assertIsNone(self.detector.energy_calibrator)

    def test_find_and_unpack_lvds_packets(self):
        """测试LVDS数据包提取功能"""
        # 创建一个测试LVDS帧
        # 帧头: ëW
        # 数据长度: 100 (big-endian, 2 bytes)
        # 数据: 100 bytes of zeros
        # 校验和: 计算的校验和
        # 帧尾: ½Y¿
        data_length = 100
        payload = b'\x00' * data_length
        checksum_data = struct.pack('>H', data_length + 1) + payload
        checksum = checksum_11b(checksum_data)

        frame = (
            b'\xeb\x90\x57\x16' +  # 帧头
            struct.pack('>H', data_length) +  # 数据长度
            b'\x00\x00\x00\x00\x00\x00' +  # 填充
            payload +  # 载荷
            struct.pack('>H', checksum) +  # 校验和
            b'\x00' * (2042 - 10 - data_length - 2) +  # 填充
            b'\x10\xbd\x59\xbf'  # 帧尾
        )

        # 确保帧的长度是2048字节
        self.assertEqual(len(frame), 2048)

        # 测试提取
        result = self.detector.find_and_unpack_lvds_packets(frame)
        # 结果应该是载荷部分
        self.assertEqual(result, payload)

    def test_find_and_unpack_app_packets(self):
        """测试应用层数据包提取功能"""
        # 创建测试应用层数据包
        # 帧头: GRID
        # 帧类型: 0x03 (HK) 或 0x04 (SCI)
        # 数据长度: 10 bytes
        # 载荷: 10 bytes
        # 校验和: 计算的校验和
        # 帧尾: 773w

        # HK包
        data_length = 10
        hk_payload = b'\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09'
        hk_frame = (
            b'\x47\x52\x49\x44' +  # 帧头
            b'\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00' +  # 填充
            b'\x03' +  # 帧类型: HK
            b'\x00' +  # 填充
            struct.pack('>I', data_length) +  # 数据长度
            hk_payload +  # 载荷
            struct.pack('>H', checksum_11b(b'\x00\x00\x00\x00' + hk_payload)) +  # 校验和
            b'\x37\x37\x33\x77'  # 帧尾
        )

        # SCI包
        sci_payload = b'\x0a\x0b\x0c\x0d\x0e\x0f\x10\x11\x12\x13'
        sci_frame = (
            b'\x47\x52\x49\x44' +  # 帧头
            b'\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00' +  # 填充
            b'\x04' +  # 帧类型: SCI
            b'\x00' +  # 填充
            struct.pack('>I', data_length) +  # 数据长度
            sci_payload +  # 载荷
            struct.pack('>H', checksum_11b(b'\x00\x00\x00\x00' + sci_payload)) +  # 校验和
            b'\x37\x37\x33\x77'  # 帧尾
        )

        # 测试提取
        app_data = hk_frame + sci_frame
        result = self.detector.find_and_unpack_app_packets(app_data)

        # 检查结果
        self.assertIn('hk', result)
        self.assertIn('sci', result)
        self.assertEqual(result['hk'], hk_payload)
        self.assertEqual(result['sci'], sci_payload)

    def test_calibrate_adc(self):
        """测试ADC校准功能"""
        # 测试通道0-2，应该返回原始值
        for channel in [0, 1, 2]:
            adc_value = 100
            result = self.detector.calibrate_adc(adc_value, channel)
            self.assertEqual(result, float(adc_value))

        # 测试通道3，应该返回NaN
        adc_value = 100
        result = self.detector.calibrate_adc(adc_value, 3)
        self.assertTrue(np.isnan(result))

    def test_adc_to_energy(self):
        """测试ADC到能量的转换功能"""
        # 测试通道0-2，没有能量校准器时应该返回ADC校准值
        for channel in [0, 1, 2]:
            adc_calibrated = 100.0
            result = self.detector.adc_to_energy(adc_calibrated, channel)
            self.assertEqual(result, adc_calibrated)

        # 测试通道3，应该返回NaN
        adc_calibrated = 100.0
        result = self.detector.adc_to_energy(adc_calibrated, 3)
        self.assertTrue(np.isnan(result))

    def test_calibrate_adc_vectorized(self):
        """测试向量化的ADC校准功能"""
        adc_values = np.array([100, 200, 300, 400])
        channels = np.array([0, 1, 2, 3])

        result = self.detector.calibrate_adc_vectorized(adc_values, channels)

        # 通道0-2应该返回原始值
        self.assertEqual(result[0], 100)
        self.assertEqual(result[1], 200)
        self.assertEqual(result[2], 300)
        # 通道3应该返回NaN
        self.assertTrue(np.isnan(result[3]))

    def test_adc_to_energy_vectorized(self):
        """测试向量化的ADC到能量转换功能"""
        adc_calibrated = np.array([100.0, 200.0, 300.0, 400.0])
        channels = np.array([0, 1, 2, 3])

        result = self.detector.adc_to_energy_vectorized(adc_calibrated, channels)

        # 通道0-2应该返回ADC校准值
        self.assertEqual(result[0], 100.0)
        self.assertEqual(result[1], 200.0)
        self.assertEqual(result[2], 300.0)
        # 通道3应该返回NaN
        self.assertTrue(np.isnan(result[3]))

    @patch('detectors_new.BulkIO.read')
    def test_extract_packets(self, mock_read):
        """测试完整的数据包提取流程"""
        # 模拟读取文件返回空数据
        mock_read.return_value = b''

        # 创建临时文件
        with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
            tmp_file.write(b'')
            tmp_file_path = tmp_file.name

        try:
            # 测试提取
            result = self.detector.extract_packets(tmp_file_path)

            # 检查结果
            self.assertIn('EVENTS', result)
            self.assertIn('SPECTRA', result)
            self.assertIn('HOUSEKEEPING', result)

            # 由于没有数据，应该返回空数组
            self.assertEqual(len(result['EVENTS'][0]), 0)  # UTC数组
            self.assertEqual(len(result['SPECTRA'][0]), 0)  # UTC数组
            self.assertEqual(len(result['HOUSEKEEPING'][0]), 0)  # UTC数组
        finally:
            # 清理临时文件
            os.unlink(tmp_file_path)


class TestGRID09DetectorNew(unittest.TestCase):
    """测试GRID09DetectorNew类的功能"""

    def setUp(self):
        """在测试前创建GRID09DetectorNew实例"""
        self.detector = GRID09DetectorNew()

    def test_initialization(self):
        """测试GRID09DetectorNew的初始化"""
        self.assertEqual(self.detector.detector_name, 'GRID-09')
        self.assertEqual(self.detector.short_name, '09')
        self.assertEqual(self.detector.source_pattern, 'onorbit_*')
        self.assertEqual(self.detector.gagg_channels, [0, 1, 2, 3])
        self.assertEqual(self.detector.crystal_freq, 2.0e7)
        self.assertIsNotNone(self.detector.tte_parser)
        self.assertIsNotNone(self.detector.hk_parser)
        self.assertIsNotNone(self.detector.highflux_50ms_parser)
        self.assertIsNotNone(self.detector.highflux_1s_parser)
        self.assertIsNotNone(self.detector.highflux_50ms_decoder)
        self.assertIsNotNone(self.detector.highflux_1s_decoder)
        self.assertIsNotNone(self.detector.event_first_decoder)
        self.assertIsNotNone(self.detector.event_tail_decoder)
        self.assertIsNotNone(self.detector.hk_decoder)
        self.assertIsNotNone(self.detector.adc_calibrator)
        self.assertIsNone(self.detector.energy_calibrator)

    def test_find_and_unpack_lvds_packets(self):
        """测试GRID09的LVDS数据包提取功能"""
        # GRID09没有LVDS封装，应该直接返回原始数据
        test_data = b'\x00\x01\x02\x03'
        result = self.detector.find_and_unpack_lvds_packets(test_data)
        self.assertEqual(result, test_data)

    def test_find_and_unpack_app_packets(self):
        """测试GRID09的应用层数据包提取功能"""
        # GRID09没有应用层封装，SCI和HK数据在原始数据中交错
        test_data = b'\x00\x01\x02\x03'
        result = self.detector.find_and_unpack_app_packets(test_data)

        self.assertIn('hk', result)
        self.assertIn('sci', result)
        self.assertEqual(result['hk'], test_data)
        self.assertEqual(result['sci'], test_data)

    def test_decode_signed12(self):
        """测试12位有符号数解码功能"""
        # 测试正数
        positive_value = 0x0FFF  # 最大正数
        result = GRID09DetectorNew._decode_signed12(np.array([positive_value]))
        self.assertEqual(result[0], -1)  # 0x0FFF在12位有符号中表示-1

        # 测试负数
        negative_value = 0x0800  # 最小负数
        result = GRID09DetectorNew._decode_signed12(np.array([negative_value]))
        self.assertEqual(result[0], -2048)  # 0x0800在12位有符号中表示-2048

        # 测试零
        zero_value = 0x0000
        result = GRID09DetectorNew._decode_signed12(np.array([zero_value]))
        self.assertEqual(result[0], 0)

    def test_convert_vmon_raw_to_volt_vectorized(self):
        """测试VMON原始值转换为电压的功能"""
        # 测试最大值
        max_value = 4095  # 12位ADC最大值
        result = GRID09DetectorNew._convert_vmon_raw_to_volt_vectorized(np.array([max_value]))
        expected = max_value / 4096.0 * 3.3 * 11.0
        self.assertAlmostEqual(result[0], expected)

        # 测试零值
        zero_value = 0
        result = GRID09DetectorNew._convert_vmon_raw_to_volt_vectorized(np.array([zero_value]))
        self.assertAlmostEqual(result[0], 0.0)

    def test_convert_imon_raw_to_microamp_vectorized(self):
        """测试IMON原始值转换为微安的功能"""
        # 测试最大值
        max_value = 4095  # 12位ADC最大值
        result = GRID09DetectorNew._convert_imon_raw_to_microamp_vectorized(np.array([max_value]))
        expected = max_value / 4096.0 * 3.3 * 1000.0
        self.assertAlmostEqual(result[0], expected)

        # 测试零值
        zero_value = 0
        result = GRID09DetectorNew._convert_imon_raw_to_microamp_vectorized(np.array([zero_value]))
        self.assertAlmostEqual(result[0], 0.0)

    def test_compute_sipm_bias_vectorized(self):
        """测试SiPM偏置电压计算功能"""
        # 测试零电流情况
        vmon_v = 30.0
        imon_uA = 0.0
        result = GRID09DetectorNew._compute_sipm_bias_vectorized(
            np.array([vmon_v]), np.array([imon_uA])
        )
        self.assertAlmostEqual(result[0], vmon_v)

        # 测试非零电流情况
        vmon_v = 30.0
        imon_uA = 1000.0  # 1mA
        result = GRID09DetectorNew._compute_sipm_bias_vectorized(
            np.array([vmon_v]), np.array([imon_uA])
        )
        # Vdrop = I * R = 1mA * 1.1kOhm = 1.1V
        expected = vmon_v - (imon_uA * 1.0e-6) * 1.1e3
        self.assertAlmostEqual(result[0], expected)

    def test_calibrate_adc(self):
        """测试GRID09的ADC校准功能"""
        # GRID09的所有通道都应该返回原始值
        for channel in [0, 1, 2, 3]:
            adc_value = 100
            result = self.detector.calibrate_adc(adc_value, channel)
            self.assertEqual(result, float(adc_value))

    def test_adc_to_energy(self):
        """测试GRID09的ADC到能量转换功能"""
        # GRID09没有能量校准器时应该返回ADC校准值
        for channel in [0, 1, 2, 3]:
            adc_calibrated = 100.0
            result = self.detector.adc_to_energy(adc_calibrated, channel)
            self.assertEqual(result, adc_calibrated)

    @patch('detectors_new.BulkIO.read')
    def test_extract_packets(self, mock_read):
        """测试GRID09的完整数据包提取流程"""
        # 模拟读取文件返回空数据
        mock_read.return_value = b''

        # 创建临时文件
        with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
            tmp_file.write(b'')
            tmp_file_path = tmp_file.name

        try:
            # 测试提取
            result = self.detector.extract_packets(tmp_file_path)

            # 检查结果
            self.assertIn('EVENTS', result)
            self.assertIn('HIGHFLUX50MS', result)
            self.assertIn('HIGHFLUX1S', result)
            self.assertIn('HOUSEKEEPING', result)

            # 由于没有数据，应该返回空数组
            self.assertEqual(len(result['EVENTS'][0]), 0)  # UTC数组
            self.assertEqual(len(result['HIGHFLUX50MS'][0]), 0)  # UTC数组
            self.assertEqual(len(result['HIGHFLUX1S'][0]), 0)  # UTC数组
            self.assertEqual(len(result['HOUSEKEEPING'][0]), 0)  # UTC数组
        finally:
            # 清理临时文件
            os.unlink(tmp_file_path)


if __name__ == '__main__':
    unittest.main()
    