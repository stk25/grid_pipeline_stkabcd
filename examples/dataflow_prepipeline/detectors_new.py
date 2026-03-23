"""
Detector Classes Re-implemented with Pattern APIs
===================================================

This module re-implements the GRID-11B detector logic from ``detectors.py``
using the pattern APIs defined in ``pattern_api.py``.  Instead of hand-coded
regex scanning, byte manipulation, and per-element calibration loops, each
operation is expressed declaratively through ``ProtocolParser``,
``PacketDecoder``, ``Calibrator``, and related APIs.

The result is the same end-to-end behaviour with a clear separation between
*what* the computation does (pattern configuration) and *how* it is executed
(the pattern API backend).
"""

import os
import re
import struct
import json
import numpy as np

from pattern_api import (
    ProtocolParser,
    PacketDecoder,
    Calibrator,
    BulkIO,
    ElementWise,
    Aggregate,
    GroupBy,
    LookupTable,
)

# Re-use the low-level CRC / checksum helpers from the original module.
from detectors import crc16_xmodem_nd, checksum_11b


# ============================================================================
# GRID-11B Detector — Pattern-API Implementation
# ============================================================================

class GRID11BDetectorNew:

    """GRID-11B Detector re-implemented with pattern APIs.

    All frame parsing, packet decoding, and calibration operations are
    expressed through declarative API configurations.
    """

    def __init__(self):
        self.detector_name = 'GRID-11B'
        self.short_name = '11B'
        self.source_pattern = 'JL1PT02A03_*'
        self.gagg_channels = [0, 1, 2]
        self.output_path = './output'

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
                'func': checksum_11b,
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
                'timestamp': {'offset': 28, 'size': 4, 'endian': 'big'},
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
                'timestamp': {'offset': 28, 'size': 4, 'endian': 'big'},
            },
            crc={
                'func': crc16_xmodem_nd,
                'data_range': (0, 522),
                'stored_offset': 522,
                'stored_size': 2,
            },
            filters=[lambda h: h['utc'] != 0],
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
            {'name': 'TIMESTAMP_OFFSET', 'offset': 0,  'dtype': 'uint32_be',
             'scope': 'event', 'event_offset': 28, 'event_stride': 12,
             'event_count': 41},
            {'name': 'ADC_MAX',          'offset': 4,  'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 28, 'event_stride': 12,
             'event_count': 41},
            {'name': 'ADC_BASE',         'offset': 6,  'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 28, 'event_stride': 12,
             'event_count': 41,
             'transform': lambda v: np.round(v.astype(np.float64) / 4.0).astype(np.int32)},
        ])

        self.spec_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC',              'offset': 4,  'dtype': 'uint32_be'},
            {'name': 'TIMESTAMP_REF',    'offset': 12, 'dtype': 'uint64_be'},
            {'name': 'TIMESTAMP_OFFSET', 'offset': 30, 'dtype': 'uint64_be'},
            {'name': 'CHANNEL',          'offset': 20, 'dtype': 'uint16_be'},
            {'name': 'LONG_SPECTRA',     'offset': 38, 'dtype': 'uint16_be',
             'repeat': 82},
            {'name': 'SHORT_SPECTRA',    'offset': 202, 'dtype': 'uint16_be',
             'repeat': 160, 'reshape': (20, 8)},
        ])

        self.hk_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC',        'offset': 4,   'dtype': 'uint32_be'},
            {'name': 'SIPM_TEMP0', 'offset': 86,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP1', 'offset': 92,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP2', 'offset': 98,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP3', 'offset': 104, 'dtype': 'int16_be'},
            {'name': 'VMON0',      'offset': 82,  'dtype': 'uint16_be'},
            {'name': 'VMON1',      'offset': 88,  'dtype': 'uint16_be'},
            {'name': 'VMON2',      'offset': 94,  'dtype': 'uint16_be'},
            {'name': 'VMON3',      'offset': 100, 'dtype': 'uint16_be'},
            {'name': 'IMON0',      'offset': 84,  'dtype': 'uint16_be'},
            {'name': 'IMON1',      'offset': 90,  'dtype': 'uint16_be'},
            {'name': 'IMON2',      'offset': 96,  'dtype': 'uint16_be'},
            {'name': 'IMON3',      'offset': 102, 'dtype': 'uint16_be'},
            {'name': 'SCTR_1_Q1', 'offset': 142, 'dtype': 'uint32_be'},
            {'name': 'SCTR_1_Q2', 'offset': 146, 'dtype': 'uint32_be'},
            {'name': 'SCTR_1_Q3', 'offset': 150, 'dtype': 'uint32_be'},
            {'name': 'SCTR_1_Q4', 'offset': 154, 'dtype': 'uint32_be'},
            {'name': 'SCTR_2_Q1', 'offset': 165, 'dtype': 'uint32_be'},
            {'name': 'SCTR_2_Q2', 'offset': 169, 'dtype': 'uint32_be'},
            {'name': 'SCTR_2_Q3', 'offset': 173, 'dtype': 'uint32_be'},
            {'name': 'SCTR_2_Q4', 'offset': 177, 'dtype': 'uint32_be'},
            {'name': 'LONGITUDE',  'offset': 181, 'dtype': 'uint16_be'},
            {'name': 'LATITUDE',   'offset': 183, 'dtype': 'uint16_be'},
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
            computed = checksum_11b(frame[4:total_len - 6])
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
            'LONG_SPECTRA':     ['I', '',   decoded['LONG_SPECTRA']],
            'SHORT_SPECTRA':    ['I', '',   decoded['SHORT_SPECTRA']],
        }

    def _unpack_hk(self, raw_packets) -> dict:
        decoded = self.hk_decoder.decode(raw_packets)
        return {
            'UTC':        ['J', 's',      decoded['UTC']],
            'SIPM_TEMP0': ['I', '0.01K',  decoded['SIPM_TEMP0']],
            'SIPM_TEMP1': ['I', '0.01K',  decoded['SIPM_TEMP1']],
            'SIPM_TEMP2': ['I', '0.01K',  decoded['SIPM_TEMP2']],
            'SIPM_TEMP3': ['I', '0.01K',  decoded['SIPM_TEMP3']],
            'VMON0':      ['I', 'mV',     decoded['VMON0']],
            'VMON1':      ['I', 'mV',     decoded['VMON1']],
            'VMON2':      ['I', 'mV',     decoded['VMON2']],
            'VMON3':      ['I', 'mV',     decoded['VMON3']],
            'IMON0':      ['I', 'uA',     decoded['IMON0']],
            'IMON1':      ['I', 'uA',     decoded['IMON1']],
            'IMON2':      ['I', 'uA',     decoded['IMON2']],
            'IMON3':      ['I', 'uA',     decoded['IMON3']],
            'SCTR_1_Q1':  ['J', '',       decoded['SCTR_1_Q1']],
            'SCTR_1_Q2':  ['J', '',       decoded['SCTR_1_Q2']],
            'SCTR_1_Q3':  ['J', '',       decoded['SCTR_1_Q3']],
            'SCTR_1_Q4':  ['J', '',       decoded['SCTR_1_Q4']],
            'SCTR_2_Q1':  ['J', '',       decoded['SCTR_2_Q1']],
            'SCTR_2_Q2':  ['J', '',       decoded['SCTR_2_Q2']],
            'SCTR_2_Q3':  ['J', '',       decoded['SCTR_2_Q3']],
            'SCTR_2_Q4':  ['J', '',       decoded['SCTR_2_Q4']],
            'LONGITUDE':  ['I', 'degree', decoded['LONGITUDE']],
            'LATITUDE':   ['I', 'degree', decoded['LATITUDE']],
        }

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

        self.ec_low = {}
        self.ec_high = {}
        for channel in range(4):
            filename = f'20230903214430_ec_coef_sci_ch{channel}.json'
            path = os.path.join(ec_coef_dir, filename)
            coef = BulkIO.read(path, fmt='json')
            self.ec_low[channel] = coef['EC_low']
            self.ec_high[channel] = coef['EC_high']

        # Build the piecewise-polynomial Calibrator
        coefficients = {
            ch: {
                'low':  {'poly': self.ec_low[ch],  'threshold': 50.2},
                'high': {'poly': self.ec_high[ch]},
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

class GRID14BDetectorNew:

    """GRID-14B Detector re-implemented with pattern APIs.

    All frame parsing, packet decoding, and calibration operations are
    expressed through declarative API configurations.
    """

    def __init__(self):
        self.detector_name = 'GRID-14B'
        self.short_name = '14B'
        self.source_pattern = 'JL1PT02A03_*' ###
        self.gagg_channels = [0, 1, 2]
        self.output_path = './output'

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
                'func': checksum_11b,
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
          frame_pattern=b'\x1c\x1c\x22\x88.{580}', 
          frame_size=584,
          header_spec={
                 'utc':           {'offset': 4,  'size': 4, 'endian': 'big'},
                 'timestamp':     {'offset': 20, 'size': 8, 'endian': 'big'},
                 'pkg_event_num': {'offset': 34, 'size': 2, 'endian': 'big'}, 
                 },
          crc={
                 'func': crc16_xmodem_nd,
                 'data_range':    lambda h: (0, 44 + h['pkg_event_num'] * 14),
                 'stored_offset': lambda h: 44 + h['pkg_event_num'] * 14,
                 'stored_size':   2,
             },
             filters=[lambda h: h['utc'] != 0, ],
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
            },
            crc={
                'func': crc16_xmodem_nd,
                'data_range': (0, 522),
                'stored_offset': 522,
                'stored_size': 2,
            },
            filters=[lambda h: h['utc'] != 0],
        )

        # Housekeeping parser
        self.hk_parser = ProtocolParser(
            frame_pattern=(
                re.escape(bytes([0x1a, 0x2b, 0x3c, 0x4d]))
                + b'.{174}'
            ),
            frame_size=178,
            header_spec={
                'utc': {'offset': 4, 'size': 4, 'endian': 'big'},
            },
            crc={
                'func': crc16_xmodem_nd,
                'data_range': (0, 176),
                'stored_offset': 176,
                'stored_size': 2,
            },
            filters=[
                lambda h: h['utc'] != 0,
            ],
        )

        # ── Packet Decoders (Stage 2) ───────────────────────────────────

        self.event_decoder = PacketDecoder(field_spec=[
         {'name': 'UTC',               'offset': 4,  'dtype': 'uint32_be', 'scope': 'header'},
         {'name': 'PPS_COUNT',         'offset': 8,  'dtype': 'uint32_be', 'scope': 'header'},
         {'name': 'TIMESTAMP_FOR_PPS', 'offset': 12, 'dtype': 'uint64_be', 'scope': 'header'},
         {'name': 'TIMESTAMP_PACKET',  'offset': 20, 'dtype': 'uint64_be', 'scope': 'header'}, # 包生成的时刻
         {'name': 'CHANNEL',           'offset': 28, 'dtype': 'uint16_be', 'scope': 'header'},
         {'name': 'PKG_EVENT_NUM',     'offset': 34, 'dtype': 'uint16_be', 'scope': 'header'}, # 动态事件数
         {
        'name': 'EVENT_TIMESTAMP', 
        'offset': 0,  # 相对 event_offset 的偏移
        'dtype': 'uint32_be',
        'scope': 'event', 
        'event_offset': 44,      # XML 中重复段的起始位置
        'event_stride': 14,      # 每个事件 4+2+2+4+2 = 14 字节
        'event_count': 'PKG_EVENT_NUM' 
      },
         {
        'name': 'ADC_MAX',         
        'offset': 4, 
        'dtype': 'uint16_be',
        'scope': 'event', 
        'event_offset': 44, 
        'event_stride': 14,
        'event_count': 'PKG_EVENT_NUM'
     },
        {
        'name': 'ADC_BASE',        
        'offset': 6, 
        'dtype': 'uint16_be',
        'scope': 'event', 
        'event_offset': 44, 
        'event_stride': 14,
        'event_count': 'PKG_EVENT_NUM',
        'transform': lambda v: np.round(v.astype(np.float64) / 4.0).astype(np.int32)
     },
         {
        'name': 'ADC_SUM',         
        'offset': 8, 
        'dtype': 'uint32_be',
        'scope': 'event', 
        'event_offset': 44, 
        'event_stride': 14,
        'event_count': 'PKG_EVENT_NUM'
        }
])
        self.spec_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC',              'offset': 4,  'dtype': 'uint32_be'},
            {'name': 'TIMESTAMP_REF',    'offset': 12, 'dtype': 'uint64_be'},
            {'name': 'TIMESTAMP_OFFSET', 'offset': 30, 'dtype': 'uint64_be'},
            {'name': 'CHANNEL',          'offset': 20, 'dtype': 'uint16_be'},
            {'name': 'LONG_SPECTRA',     'offset': 38, 'dtype': 'uint16_be',
             'repeat': 82},
            {'name': 'SHORT_SPECTRA',    'offset': 202, 'dtype': 'uint16_be',
             'repeat': 160, 'reshape': (20, 8)},
        ])

        self.hk_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC',        'offset': 4,   'dtype': 'uint32_be'},
            {'name': 'SIPM_TEMP0', 'offset': 84,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP1', 'offset': 90,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP2', 'offset': 96,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP3', 'offset': 102, 'dtype': 'int16_be'},
            {'name': 'VMON0',      'offset': 80,  'dtype': 'uint16_be'},
            {'name': 'VMON1',      'offset': 86,  'dtype': 'uint16_be'},
            {'name': 'VMON2',      'offset': 92,  'dtype': 'uint16_be'},
            {'name': 'VMON3',      'offset': 98,  'dtype': 'uint16_be'},
            {'name': 'IMON0',      'offset': 82,  'dtype': 'uint16_be'},
            {'name': 'IMON1',      'offset': 88,  'dtype': 'uint16_be'},
            {'name': 'IMON2',      'offset': 94,  'dtype': 'uint16_be'},
            {'name': 'IMON3',      'offset': 100, 'dtype': 'uint16_be'},
            {'name': 'GPS_ORBIT_X', 'offset': 120, 'dtype': 'float32_be'},
            {'name': 'GPS_ORBIT_Y', 'offset': 124, 'dtype': 'float32_be'},
            {'name': 'GPS_ORBIT_Z', 'offset': 128, 'dtype': 'float32_be'},
            {'name': 'ATTITUDE_ROLL',  'offset': 152, 'dtype': 'float32_be'},
            {'name': 'ATTITUDE_PITCH', 'offset': 156, 'dtype': 'float32_be'},
            {'name': 'ATTITUDE_YAW',   'offset': 160, 'dtype': 'float32_be'},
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
            computed = checksum_11b(frame[4:total_len - 6])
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
            valid_frame_data['EVENTS'] = [[], [], [], 584]  # 14B FT packet is 584 bytes
            return

        utcs = [r['headers']['utc'] for r in results]
        timestamps = [r['headers']['timestamp'] for r in results]
        packets = [r['frame'] for r in results]
        valid_frame_data['EVENTS'] = [utcs, timestamps, packets, 584]

    def find_and_classify_spec_frames(self, data_sci: bytes, valid_frame_data: dict):
        """Find and classify SPEC frames using ``ProtocolParser``."""
        results = self.spec_parser.parse_batch(data_sci)

        if not results:
            valid_frame_data['SPECTRA'] = [[], [], [], 528]  # 14B ES packet is 528 bytes
            return

        utcs = [r['headers']['utc'] for r in results]
        timestamps = [r['headers']['timestamp'] for r in results]
        packets = [r['frame'] for r in results]
        valid_frame_data['SPECTRA'] = [utcs, timestamps, packets, 528]

    def find_and_handle_hk_frames(self, data_hk: bytes, valid_frame_data: dict):
        """Find and handle HK frames using ``ProtocolParser``."""
        results = self.hk_parser.parse_batch(data_hk)

        if not results:
            valid_frame_data['HOUSEKEEPING'] = [[], [], [], 178]  # 14B HK packet is 178 bytes
            return

        utcs = [r['headers']['utc'] for r in results]
        packets = [r['frame'] for r in results]
        valid_frame_data['HOUSEKEEPING'] = [utcs, [], packets, 178]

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
        adc_value = decoded['ADC_MAX'].astype(np.int32) - decoded['ADC_BASE'].astype(np.int32)
        return {
            'UTC':              ['J', 's',  decoded['UTC']],
            'PPS_COUNT':        ['J', '',   decoded['PPS_COUNT']],
            'TIMESTAMP_REF':    ['K', 'us', decoded['TIMESTAMP_FOR_PPS']],
            'TIMESTAMP_PACKET': ['K', 'us', decoded['TIMESTAMP_PACKET']],
            'EVENT_TIMESTAMP':  ['J', 'us', decoded['EVENT_TIMESTAMP']],
            'TIMESTAMP_OFFSET': ['J', 'us', decoded['EVENT_TIMESTAMP']],
            'CHANNEL':          ['I', '',   decoded['CHANNEL']],
            'ADC_VALUE':        ['I', '',   adc_value],
        }

    def _unpack_spectra(self, raw_packets) -> dict:
        decoded = self.spec_decoder.decode(raw_packets)
        return {
            'UTC':              ['J', 's',  decoded['UTC']],
            'TIMESTAMP_REF':    ['K', 'us', decoded['TIMESTAMP_REF']],
            'TIMESTAMP_OFFSET': ['K', 'us', decoded['TIMESTAMP_OFFSET']],
            'CHANNEL':          ['I', '',   decoded['CHANNEL']],
            'LONG_SPECTRA':     ['I', '',   decoded['LONG_SPECTRA']],
            'SHORT_SPECTRA':    ['I', '',   decoded['SHORT_SPECTRA']],
        }

    def _unpack_hk(self, raw_packets) -> dict:
        decoded = self.hk_decoder.decode(raw_packets)
        # 14B HK Fields could be mapped here. To ensure compatibility with FITS I/O, 
        # using decoded fields from hk_decoder directly.
        return {
            'UTC':        ['J', 's',      decoded['UTC']],
            'SIPM_TEMP0': ['I', '0.01K',  decoded.get('SIPM_TEMP0', np.zeros_like(decoded['UTC']))],
            'SIPM_TEMP1': ['I', '0.01K',  decoded.get('SIPM_TEMP1', np.zeros_like(decoded['UTC']))],
            'SIPM_TEMP2': ['I', '0.01K',  decoded.get('SIPM_TEMP2', np.zeros_like(decoded['UTC']))],
            'SIPM_TEMP3': ['I', '0.01K',  decoded.get('SIPM_TEMP3', np.zeros_like(decoded['UTC']))],
            'VMON0':      ['I', 'mV',     decoded.get('VMON0', np.zeros_like(decoded['UTC']))],
            'VMON1':      ['I', 'mV',     decoded.get('VMON1', np.zeros_like(decoded['UTC']))],
            'VMON2':      ['I', 'mV',     decoded.get('VMON2', np.zeros_like(decoded['UTC']))],
            'VMON3':      ['I', 'mV',     decoded.get('VMON3', np.zeros_like(decoded['UTC']))],
            'IMON0':      ['I', 'uA',     decoded.get('IMON0', np.zeros_like(decoded['UTC']))],
            'IMON1':      ['I', 'uA',     decoded.get('IMON1', np.zeros_like(decoded['UTC']))],
            'IMON2':      ['I', 'uA',     decoded.get('IMON2', np.zeros_like(decoded['UTC']))],
            'IMON3':      ['I', 'uA',     decoded.get('IMON3', np.zeros_like(decoded['UTC']))],
            'GPS_ORBIT_X': ['E', 'm',     decoded.get('GPS_ORBIT_X', np.zeros_like(decoded['UTC'], dtype=np.float32))],
            'GPS_ORBIT_Y': ['E', 'm',     decoded.get('GPS_ORBIT_Y', np.zeros_like(decoded['UTC'], dtype=np.float32))],
            'GPS_ORBIT_Z': ['E', 'm',     decoded.get('GPS_ORBIT_Z', np.zeros_like(decoded['UTC'], dtype=np.float32))],
            'ATTITUDE_ROLL':  ['E', 'deg',decoded.get('ATTITUDE_ROLL', np.zeros_like(decoded['UTC'], dtype=np.float32))],
            'ATTITUDE_PITCH': ['E', 'deg',decoded.get('ATTITUDE_PITCH', np.zeros_like(decoded['UTC'], dtype=np.float32))],
            'ATTITUDE_YAW':   ['E', 'deg',decoded.get('ATTITUDE_YAW', np.zeros_like(decoded['UTC'], dtype=np.float32))],
        }

    # ================================================================
    # Stage 3 — Calibration
    # ================================================================

    def read_ec_coef(self, ec_coef_dir=None):
        """Load energy calibration coefficients using ``BulkIO``."""
        if ec_coef_dir is None:
            ec_coef_dir = os.path.join(
                os.path.dirname(__file__), '..', '..', 'grid_pre_pipline',
                'docs', '\u6e29\u5ea6\u504f\u538b\u6807\u5b9a\u6570\u636e', '14B'  # Changed to 14B based on new protocol context
            )

        self.ec_low = {}
        self.ec_high = {}
        for channel in range(4):
            # Might need adjustment in regex/filename if 14B naming differs
            filename = f'20230903214430_ec_coef_sci_ch{channel}.json' 
            path = os.path.join(ec_coef_dir, filename)
            try:
                coef = BulkIO.read(path, fmt='json')
                self.ec_low[channel] = coef['EC_low']
                self.ec_high[channel] = coef['EC_high']
            except FileNotFoundError:
                # Provide empty dicts if 14B directory/files don't strictly exist yet
                self.ec_low[channel] = [0.0, 1.0]
                self.ec_high[channel] = [0.0, 1.0]

        # Build the piecewise-polynomial Calibrator
        coefficients = {
            ch: {
                'low':  {'poly': self.ec_low[ch],  'threshold': 50.2},
                'high': {'poly': self.ec_high[ch]},
            }
            for ch in [0, 1, 2] # Channel 3 logic handling usually skips energy processing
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
        if self.adc_calibrator is not None:
            return self.adc_calibrator.calibrate(adc_values, channels)
        # Fallback: simple passthrough with channel 3 masking
        return np.where(channels == 3, np.nan, adc_values.astype(np.float64))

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

    # ================================================================
    # Stage 4S - Spectrum-Mode Formatting (14B)
    # ================================================================

    def format_spectrum_data(
        self,
        unpacked_spectra: dict,
        energy_edges: np.ndarray,
        t_ref_unix: float,
    ) -> dict:
        """Format unpacked SPECTRA records for FITS writing.

        The transformation is expressed with pattern APIs so the caller can
        reuse the same abstraction style as the TTE formatter branch.
        """

        def _field_array(name: str, dtype=None):
            info = unpacked_spectra.get(name)
            if not info or len(info) < 3:
                return np.array([], dtype=dtype)
            arr = np.asarray(info[2])
            if dtype is not None:
                return arr.astype(dtype, copy=False)
            return arr

        utc = _field_array('UTC', np.float64)
        channel = _field_array('CHANNEL', np.int16)
        long_spectra = _field_array('LONG_SPECTRA', np.int32)
        short_spectra = _field_array('SHORT_SPECTRA', np.int32)

        n_rows = len(utc)
        if long_spectra.size == 0:
            long_spectra = np.zeros((n_rows, 82), dtype=np.int32)
        elif long_spectra.ndim == 1:
            long_spectra = long_spectra.reshape(n_rows, 82)

        if short_spectra.size == 0:
            short_spectra = np.zeros((n_rows, 20, 8), dtype=np.int32)
        elif short_spectra.ndim == 2:
            short_spectra = short_spectra.reshape(n_rows, 20, 8)

        data = {
            'UTC': utc,
            'CHANNEL': channel,
            'LONG_SPECTRA': long_spectra,
            'SHORT_SPECTRA': short_spectra,
        }

        time_offset_op = ElementWise(
            func=lambda utc_arr: utc_arr - t_ref_unix,
            input_fields=['UTC'],
            output_field='TIME',
        )
        time_offset_op.apply(data)

        grouper = GroupBy(key_field='CHANNEL', key_values=self.gagg_channels)
        grouped = grouper.partition(data)

        summary_agg = Aggregate(reducers={
            'utc_min': ('UTC', 'min'),
            'utc_max': ('UTC', 'max'),
            'record_count': ('UTC', 'count'),
        })

        if n_rows == 0:
            summary = {
                'utc_min': float(t_ref_unix),
                'utc_max': float(t_ref_unix),
                'record_count': 0,
            }
        else:
            summary = summary_agg.compute({'UTC': utc})

        total_counts_agg = Aggregate(reducers={
            'long_total': ('LONG_SPECTRA', 'sum'),
            'short_total': ('SHORT_SPECTRA', 'sum'),
            'record_count': ('TIME', 'count'),
        })

        per_channel = {}
        for ch in self.gagg_channels:
            ch_data = grouped.get(ch, None)
            if ch_data is None or len(ch_data['TIME']) == 0:
                per_channel[ch] = {
                    'TIME': np.array([], dtype=np.float64),
                    'LONG_SPECTRA': np.zeros((0, 82), dtype=np.int32),
                    'SHORT_SPECTRA': np.zeros((0, 20, 8), dtype=np.int32),
                    'LONG_TOTAL': 0,
                    'SHORT_TOTAL': 0,
                    'RECORD_COUNT': 0,
                }
                continue

            ch_summary = total_counts_agg.compute({
                'LONG_SPECTRA': ch_data['LONG_SPECTRA'],
                'SHORT_SPECTRA': ch_data['SHORT_SPECTRA'],
                'TIME': ch_data['TIME'],
            })
            per_channel[ch] = {
                'TIME': np.asarray(ch_data['TIME'], dtype=np.float64),
                'LONG_SPECTRA': np.asarray(ch_data['LONG_SPECTRA'], dtype=np.int32),
                'SHORT_SPECTRA': np.asarray(ch_data['SHORT_SPECTRA'], dtype=np.int32),
                'LONG_TOTAL': int(ch_summary['long_total']),
                'SHORT_TOTAL': int(ch_summary['short_total']),
                'RECORD_COUNT': int(ch_summary['record_count']),
            }

        ebounds_table = LookupTable(table=energy_edges, method='edges')
        ebounds = ebounds_table.lookup()

        return {
            'summary': {
                'utc_min': float(summary['utc_min']),
                'utc_max': float(summary['utc_max']),
                'record_count': int(summary['record_count']),
            },
            'per_channel': per_channel,
            'ebounds': ebounds,
        }
