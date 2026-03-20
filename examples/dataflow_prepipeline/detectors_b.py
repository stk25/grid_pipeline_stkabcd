"""
Detector Classes Re-implemented with Pattern APIs
===================================================

This module re-implements the GRID-B detector logic from ``detectors.py``
using the pattern APIs defined in ``pattern_api.py``.  Instead of hand-coded
regex scanning, byte manipulation, and per-element calibration loops, each
operation is expressed declaratively through ``ProtocolParser``,
``PacketDecoder``, ``Calibrator``, and related APIs.

The result is the same end-to-end behaviour with a clear separation between
*what* the computation does (pattern configuration) and *how* it is executed
(the pattern API backend).
"""

from abc import ABC, abstractmethod

import os
import re
import struct
import numpy as np
from numba import jit

from pattern_api import (
    ProtocolParser,
    PacketDecoder,
    Calibrator,
    BulkIO,
)


# 校验函数
crc16_ccitt_table = np.array([
    0x0000, 0x1021, 0x2042, 0x3063, 0x4084, 0x50A5, 0x60C6, 0x70E7,
    0x8108, 0x9129, 0xA14A, 0xB16B, 0xC18C, 0xD1AD, 0xE1CE, 0xF1EF,
    0x1231, 0x0210, 0x3273, 0x2252, 0x52B5, 0x4294, 0x72F7, 0x62D6,
    0x9339, 0x8318, 0xB37B, 0xA35A, 0xD3BD, 0xC39C, 0xF3FF, 0xE3DE,
    0x2462, 0x3443, 0x0420, 0x1401, 0x64E6, 0x74C7, 0x44A4, 0x5485,
    0xA56A, 0xB54B, 0x8528, 0x9509, 0xE5EE, 0xF5CF, 0xC5AC, 0xD58D,
    0x3653, 0x2672, 0x1611, 0x0630, 0x76D7, 0x66F6, 0x5695, 0x46B4,
    0xB75B, 0xA77A, 0x9719, 0x8738, 0xF7DF, 0xE7FE, 0xD79D, 0xC7BC,
    0x48C4, 0x58E5, 0x6886, 0x78A7, 0x0840, 0x1861, 0x2802, 0x3823,
    0xC9CC, 0xD9ED, 0xE98E, 0xF9AF, 0x8948, 0x9969, 0xA90A, 0xB92B,
    0x5AF5, 0x4AD4, 0x7AB7, 0x6A96, 0x1A71, 0x0A50, 0x3A33, 0x2A12,
    0xDBFD, 0xCBDC, 0xFBBF, 0xEB9E, 0x9B79, 0x8B58, 0xBB3B, 0xAB1A,
    0x6CA6, 0x7C87, 0x4CE4, 0x5CC5, 0x2C22, 0x3C03, 0x0C60, 0x1C41,
    0xEDAE, 0xFD8F, 0xCDEC, 0xDDCD, 0xAD2A, 0xBD0B, 0x8D68, 0x9D49,
    0x7E97, 0x6EB6, 0x5ED5, 0x4EF4, 0x3E13, 0x2E32, 0x1E51, 0x0E70,
    0xFF9F, 0xEFBE, 0xDFDD, 0xCFFC, 0xBF1B, 0xAF3A, 0x9F59, 0x8F78,
    0x9188, 0x81A9, 0xB1CA, 0xA1EB, 0xD10C, 0xC12D, 0xF14E, 0xE16F,
    0x1080, 0x00A1, 0x30C2, 0x20E3, 0x5004, 0x4025, 0x7046, 0x6067,
    0x83B9, 0x9398, 0xA3FB, 0xB3DA, 0xC33D, 0xD31C, 0xE37F, 0xF35E,
    0x02B1, 0x1290, 0x22F3, 0x32D2, 0x4235, 0x5214, 0x6277, 0x7256,
    0xB5EA, 0xA5CB, 0x95A8, 0x8589, 0xF56E, 0xE54F, 0xD52C, 0xC50D,
    0x34E2, 0x24C3, 0x14A0, 0x0481, 0x7466, 0x6447, 0x5424, 0x4405,
    0xA7DB, 0xB7FA, 0x8799, 0x97B8, 0xE75F, 0xF77E, 0xC71D, 0xD73C,
    0x26D3, 0x36F2, 0x0691, 0x16B0, 0x6657, 0x7676, 0x4615, 0x5634,
    0xD94C, 0xC96D, 0xF90E, 0xE92F, 0x99C8, 0x89E9, 0xB98A, 0xA9AB,
    0x5844, 0x4865, 0x7806, 0x6827, 0x18C0, 0x08E1, 0x3882, 0x28A3,
    0xCB7D, 0xDB5C, 0xEB3F, 0xFB1E, 0x8BF9, 0x9BD8, 0xABBB, 0xBB9A,
    0x4A75, 0x5A54, 0x6A37, 0x7A16, 0x0AF1, 0x1AD0, 0x2AB3, 0x3A92,
    0xFD2E, 0xED0F, 0xDD6C, 0xCD4D, 0xBDAA, 0xAD8B, 0x9DE8, 0x8DC9,
    0x7C26, 0x6C07, 0x5C64, 0x4C45, 0x3CA2, 0x2C83, 0x1CE0, 0x0CC1,
    0xEF1F, 0xFF3E, 0xCF5D, 0xDF7C, 0xAF9B, 0xBFBA, 0x8FD9, 0x9FF8,
    0x6E17, 0x7E36, 0x4E55, 0x5E74, 0x2E93, 0x3EB2, 0x0ED1, 0x1EF0
], dtype=np.uint16)

@jit(nopython=True)
def crc16_xmodem_nd(data):
    """
    CRC-16 XMODEM checksum calculation.
    
    Args:
        data: numpy array, dtype=np.uint8
        
    Returns:
        CRC-16 checksum value
    """
    data = data.reshape(-1, data.shape[-1])
    crc_result = np.zeros(data.shape[0], dtype=np.uint16)
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            crc_result[i] = (crc_result[i]<<8) ^ crc16_ccitt_table[(crc_result[i]>>8) ^ data[i, j]]
    return crc_result

def checksum_b(data: bytes) -> int:
    """
    Calculate GRID-B checksum (simple byte sum with 16-bit truncation).
    
    Args:
        data: bytes to checksum
        
    Returns:
        16-bit checksum value
    """
    arr = np.frombuffer(data, dtype=np.uint8)
    total = int(np.sum(arr.astype(np.uint64)))
    total = total & 0xFFFF
    return total

# ============================================================================
# GRID-B Detector — Pattern-API Implementation
# ============================================================================

class GRIDBDetectorNew(ABC):
    """GRID-B Detector re-implemented with pattern APIs.

    All frame parsing, packet decoding, and calibration operations are
    expressed through declarative API configurations.
    """

    def __init__(self,
                 detector_name,
                 short_name,
                 source_pattern,
                 gagg_channels,
                 output_path):
        self.detector_name = detector_name
        self.short_name = short_name
        self.source_pattern = source_pattern  # TODO: 该属性在后续未使用, 疑似被 PipelineConfig 中的 input_pattern 替代
        self.gagg_channels = gagg_channels  # TODO: 该属性在后续未使用, 疑似后续使用了硬编码
        self.output_path = output_path  # TODO: 该属性在后续未使用, 被 PipelineConfig 中的 output_path 替代

        # 长周期与短周期的能谱区间个数
        self.long_num = 82
        self.short_num = 8
        # 长周期与短周期的能谱区间边界
        self.bin_edges_long = [
            46, 102, 149, 153, 158,
            163, 172, 177, 185, 191,
            203, 211, 219, 231, 235,
            241, 250, 265, 277, 284,
            301, 308, 310, 321, 330,
            332, 337, 342, 347, 352,
            358, 361, 362, 366, 370,
            373, 378, 380, 385, 388,
            394, 397, 402, 407, 411,
            424, 428, 433, 442, 455,
            468, 479, 490, 515, 543,
            558, 606, 651, 739, 851,
            903, 1031, 1222, 1323, 1485,
            1602, 1793, 1863, 1959, 2236,
            2596, 2822, 2970, 3086, 3238,
            3501, 3818, 4253, 5144, 11062,
            13000, 15000, np.inf
        ]
        self.bin_edges_short = [
            32, 149, 271, 367, 465, 1528, 2886, 5259, np.inf
        ]
        # 短周期每秒的时间区间个数
        self.short_time_num = 20

        # TODO: 确认 10B 的晶振频率与 11B 是否相同
        self.crystal_freq = 99998665

        # 11B 相较于 10B 改变的部分
        timestamp_bytes = 8
        if short_name == '11B':
            timestamp_bytes = 4

        # ── Protocol Parsers (Stage 1) ──────────────────────────────────

        # LVDS parser
        self.lvds_parser = ProtocolParser(
            frame_pattern=b'\xeb\x90\x57\x16.{2040}\x10\xbd\x59\xbf',
            frame_size=2048,
            header_spec={
                'data_length': {
                    'offset': 4, 'size': 2, 'endian': 'big',
                    'transform': lambda v: v + 1,
                },
            },
            checksum={
                'func': checksum_b,
                'data_range': (4, 2042),
                'stored_offset': 2042,
                'stored_size': 2,
            },
            filters=[
                lambda h: 4 < h['data_length'] <= 2036,
            ],
            payload_range=(
                10,
                lambda h: 6 + h['data_length'],
            ),
        )

        # Application-layer parser (variable-length)
        self.app_parser = ProtocolParser(
            frame_pattern=b'\x47\x52\x49\x44.{14}',
            frame_size=None,
            header_spec={
                'data_length': {'offset': 14, 'size': 4, 'endian': 'big'},
                'frame_type':  {'offset': 12, 'size': 1, 'endian': 'big'},
            },
        )

        # TTE (event) parser
        self.tte_parser = ProtocolParser(
            frame_pattern=b'\x1c\x1c\x22\x88.{520}\xcc\x11\x88\x22',
            frame_size=528,
            header_spec={
                'utc':       {'offset': 4,  'size': 4, 'endian': 'big'},
                'timestamp': {'offset': 28, 'size': timestamp_bytes, 'endian': 'big'},
            },
            crc={
                'func': crc16_xmodem_nd,
                'data_range': (0, 522),
                'stored_offset': 522,
                'stored_size': 2,
            },
            filters=[lambda h: h['utc'] != 0],
        )

        # Spectra parser
        self.spec_parser = ProtocolParser(
            frame_pattern=(
                re.escape(bytes([0x3f, 0x3f, 0x44, 0xcc]))
                + b'.{520}'
                + re.escape(bytes([0x33, 0xff, 0xcc, 0x44]))
            ),
            frame_size=528,
            header_spec={
                'utc':       {'offset': 4,  'size': 4, 'endian': 'big'},
                'timestamp': {'offset': 30, 'size': 8, 'endian': 'big'},
                # TODO: 确认这里是否需要校验能谱区间个数
                'long_num':  {'offset': 26, 'size': 2, 'endian': 'big'},
                'short_num': {'offset': 28, 'size': 2, 'endian': 'big'},
            },
            crc={
                'func': crc16_xmodem_nd,
                'data_range': (0, 522),
                'stored_offset': 522,
                'stored_size': 2,
            },
            filters=[
                lambda h: h['utc'] != 0,
                lambda h: h['long_num'] == self.long_num,
                lambda h: h['short_num'] == self.short_num,
            ]
        )

        # Housekeeping parser
        self.hk_parser = ProtocolParser(
            frame_pattern=(
                re.escape(bytes([0x1a, 0x2b, 0x3c, 0x4d]))
                + b'.{183}'
            ),
            frame_size=187,
            header_spec={
                'utc': {'offset': 4, 'size': 4, 'endian': 'big'},
            },
            crc={
                'func': crc16_xmodem_nd,
                'data_range': (0, 185),
                'stored_offset': 185,
                'stored_size': 2,
            },
            filters=[
                lambda h: h['utc'] != 0,
            ],
        )

        # ── Packet Decoders (Stage 2) ───────────────────────────────────

        self.event_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC',              'offset': 4,  'dtype': 'uint32_be',
             'scope': 'header'},
            {'name': 'TIMESTAMP_REF',    'offset': 12, 'dtype': 'uint64_be',
             'scope': 'header'},
            {'name': 'CHANNEL',          'offset': 20, 'dtype': 'uint16_be',
             'scope': 'header'},
            {'name': 'TIMESTAMP_OFFSET', 'offset': 0,  'dtype': f'uint{8 * timestamp_bytes}_be',
             'scope': 'event', 'event_offset': 28, 'event_stride': 12,
             'event_count': 41},
            {'name': 'ADC_MAX',          'offset': timestamp_bytes,  'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 28, 'event_stride': 12,
             'event_count': 41},
            {'name': 'ADC_BASE',         'offset': timestamp_bytes + 2,  'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 28, 'event_stride': 12,
             'event_count': 41,
             'transform': lambda v: np.round(v.astype(np.float64) / 4.0).astype(np.int32)},
        ])

        self.spec_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC',              'offset': 4,  'dtype': 'uint32_be'},
            {'name': 'TIMESTAMP_REF',    'offset': 12, 'dtype': 'uint64_be'},
            {'name': 'TIMESTAMP_OFFSET', 'offset': 30, 'dtype': 'uint64_be'},
            {'name': 'CHANNEL',          'offset': 20, 'dtype': 'uint16_be'},
            {'name': 'EVENT_NUM',        'offset': 22, 'dtype': 'uint32_be'},
            {'name': 'LONG_SPECTRA',     'offset': 38, 'dtype': 'uint16_be',
             'repeat': 82},
            {'name': 'SHORT_SPECTRA',    'offset': 202, 'dtype': 'uint16_be',
             'repeat': 160, 'reshape': (20, 8)},
        ])

        # ── Calibrators (Stage 3) ──────────────────────────────────────

        self.adc_calibrator = Calibrator(
            func='identity_with_mask',
            coefficients={0: 'passthrough', 1: 'passthrough',
                          2: 'passthrough', 3: 'nan'},
            channel_field='CHANNEL',
        )

        # Energy calibrator is configured after ec_coef loading
        self.energy_calibrator = None

    # ================================================================
    # Stage 1 — Packet Extraction
    # ================================================================

    def find_and_unpack_lvds_packets(self, data_lvds: bytes) -> bytes:
        """Parse and validate LVDS frames using ``ProtocolParser``."""
        results = self.lvds_parser.parse(data_lvds)
        return b''.join(r['payload'] for r in results)

    def find_and_unpack_app_packets(self, data_app: bytes) -> dict:
        """Parse application-layer frames using ``ProtocolParser``."""
        hk_data = []
        sci_data = []

        # Variable-length parsing via finditer
        results = self.app_parser.parse_variable(
            data_app,
            length_spec={
                'header_field': 'data_length',
                'total_len': lambda dl: 24 + dl,
            },
        )

        for r in results:
            frame = r['frame']
            total_len = len(frame)

            # Tail validation
            if frame[total_len - 4:total_len] != b'\x37\x37\x33\x77':
                continue

            # Checksum validation
            stored = struct.unpack('>H', frame[total_len - 6:total_len - 4])[0]
            computed = checksum_b(frame[4:total_len - 6])
            if stored != computed:
                continue

            frame_type = r['headers']['frame_type']
            data_length = r['headers']['data_length']
            payload = frame[18:18 + data_length]

            if frame_type == 0x03:
                hk_data.append(payload)
            elif frame_type == 0x04:
                sci_data.append(payload)

        return {'hk': b''.join(hk_data), 'sci': b''.join(sci_data)}

    def find_and_classify_tte_frames(self, data_sci: bytes, valid_frame_data: dict):
        """Find and classify TTE frames using ``ProtocolParser``."""
        results = self.tte_parser.parse_batch(data_sci)

        if not results:
            valid_frame_data['EVENTS'] = [[], [], [], 528]
            return

        utcs = [r['headers']['utc'] for r in results]
        timestamps = [r['headers']['timestamp'] for r in results]
        packets = [r['frame'] for r in results]
        valid_frame_data['EVENTS'] = [utcs, timestamps, packets, 528]

    def find_and_classify_spec_frames(self, data_sci: bytes, valid_frame_data: dict):
        """Find and classify SPEC frames using ``ProtocolParser``."""
        results = self.spec_parser.parse_batch(data_sci)

        if not results:
            valid_frame_data['SPECTRA'] = [[], [], [], 528]
            return

        utcs = [r['headers']['utc'] for r in results]
        timestamps = [r['headers']['timestamp'] for r in results]
        packets = [r['frame'] for r in results]
        valid_frame_data['SPECTRA'] = [utcs, timestamps, packets, 528]

    def find_and_handle_hk_frames(self, data_hk: bytes, valid_frame_data: dict):
        """Find and handle HK frames using ``ProtocolParser``."""
        results = self.hk_parser.parse_batch(data_hk)

        if not results:
            valid_frame_data['HOUSEKEEPING'] = [[], [], [], 187]
            return

        utcs = [r['headers']['utc'] for r in results]
        packets = [r['frame'] for r in results]
        valid_frame_data['HOUSEKEEPING'] = [utcs, [], packets, 187]

    def extract_packets(self, filename: str) -> dict:
        """Full extraction pipeline using pattern APIs."""
        raw_data = BulkIO.read(filename, fmt='binary')
        data_app = self.find_and_unpack_lvds_packets(raw_data)
        data_frame = self.find_and_unpack_app_packets(data_app)
        valid_frame_data = {}
        self.find_and_classify_tte_frames(data_frame['sci'], valid_frame_data)
        self.find_and_classify_spec_frames(data_frame['sci'], valid_frame_data)
        self.find_and_handle_hk_frames(data_frame['hk'], valid_frame_data)
        return valid_frame_data

    # ================================================================
    # Stage 2 — Packet Decoding
    # ================================================================

    def unpack_packets(self, packet_type: str, raw_packets) -> dict:
        """Decode raw packets using ``PacketDecoder``.

        Returns the same ``{field: [format, unit, data]}`` structure as the
        original ``detectors.py`` for compatibility with downstream FITS I/O.
        """
        if packet_type == 'EVENTS':
            return self._unpack_events(raw_packets)
        elif packet_type == 'SPECTRA':
            return self._unpack_spectra(raw_packets)
        elif packet_type == 'HOUSEKEEPING':
            return self._unpack_hk(raw_packets)
        else:
            raise ValueError(f"Unknown packet type: {packet_type}")

    def _unpack_events(self, raw_packets) -> dict:
        decoded = self.event_decoder.decode(raw_packets)
        # Compute derived field: ADC_VALUE = ADC_MAX - ADC_BASE
        adc_value = decoded['ADC_MAX'].astype(np.int32) - decoded['ADC_BASE']
        return {
            'UTC':              ['J', 's',  decoded['UTC']],
            'TIMESTAMP_REF':    ['K', '',   decoded['TIMESTAMP_REF']],
            'TIMESTAMP_OFFSET': ['J', '',   decoded['TIMESTAMP_OFFSET']],
            'CHANNEL':          ['I', '',   decoded['CHANNEL']],
            'ADC_VALUE':        ['I', '',   adc_value],
        }

    def _unpack_spectra(self, raw_packets) -> dict:
        decoded = self.spec_decoder.decode(raw_packets)
        return {
            'UTC':              ['J', 's',  decoded['UTC']],
            'TIMESTAMP_REF':    ['K', '',   decoded['TIMESTAMP_REF']],
            'TIMESTAMP_OFFSET': ['J', '',   decoded['TIMESTAMP_OFFSET']],
            'CHANNEL':          ['I', '',   decoded['CHANNEL']],
            'EVENT_NUM':        ['J', '',   decoded['EVENT_NUM']],
            'LONG_SPECTRA':     ['I', '',   decoded['LONG_SPECTRA']],
            'SHORT_SPECTRA':    ['I', '',   decoded['SHORT_SPECTRA']],
        }

    @abstractmethod
    def _unpack_hk(self, raw_packets) -> dict:
        raise NotImplementedError

    # ================================================================
    # Stage 3 — Calibration
    # ================================================================

    def read_ec_coef(self, ec_coef_dir=None):
        """Load energy calibration coefficients using ``BulkIO``."""
        if ec_coef_dir is None:
            ec_coef_dir = os.path.join(
                os.path.dirname(__file__), '..', '..', 'grid_pre_pipline',
                'docs', '\u6e29\u5ea6\u504f\u538b\u6807\u5b9a\u6570\u636e', '03B'
            )

        ec_low = {}
        ec_high = {}
        for channel in range(4):
            filename = f'20230903214430_ec_coef_sci_ch{channel}.json'
            path = os.path.join(ec_coef_dir, filename)
            coef = BulkIO.read(path, fmt='json')
            ec_low[channel] = coef['EC_low']
            ec_high[channel] = coef['EC_high']

        # Build the piecewise-polynomial Calibrator
        coefficients = {
            ch: {
                'low':  {'poly': ec_low[ch],  'threshold': 50.2},
                'high': {'poly': ec_high[ch]},
            }
            for ch in [0, 1, 2]
        }
        self.energy_calibrator = Calibrator(
            func='piecewise_polynomial',
            coefficients=coefficients,
            channel_field='CHANNEL',
        )

    def calibrate_adc(self, adc_value, channel):
        """Single-value ADC calibration."""
        return np.nan if channel == 3 else float(adc_value)

    def calibrate_adc_vectorized(self, adc_values, channels):
        """Vectorized ADC calibration using ``Calibrator``."""
        return self.adc_calibrator.calibrate(adc_values, channels)

    def adc_to_energy(self, adc_calibrated, channel):
        """Single-value ADC-to-energy conversion."""
        if channel == 3:
            return np.nan
        if self.energy_calibrator is None:
            return float(adc_calibrated)
        result = self.energy_calibrator.calibrate(
            np.array([adc_calibrated]), np.array([channel])
        )
        return float(result[0])

    def adc_to_energy_vectorized(self, adc_calibrated, channels):
        """Vectorized ADC-to-energy conversion using ``Calibrator``."""
        if self.energy_calibrator is None:
            adc_calibrated = np.asarray(adc_calibrated, dtype=np.float64)
            channels = np.asarray(channels)
            energies = np.full(len(adc_calibrated), np.nan)
            valid = channels != 3
            energies[valid] = adc_calibrated[valid]
            return energies
        return self.energy_calibrator.calibrate(adc_calibrated, channels)
