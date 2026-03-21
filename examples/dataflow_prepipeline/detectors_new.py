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


# ============================================================================
# GRID-09 Detector — Pattern-API Implementation
# ============================================================================

class GRID09DetectorNew:
    """GRID-09 detector implementation for the pattern-API pre-pipeline.

    Differences vs GRID-11B:
    - No LVDS/application-layer unpacking stage is required.
    - Scientific and housekeeping packets are interleaved directly in raw data.
    - Event packet layout differs (event-1 has extra UTC/PPS fields).
    """

    def __init__(self):
        self.detector_name = 'GRID-09'
        self.short_name = '09'
        self.source_pattern = 'onorbit_*'
        self.gagg_channels = [0, 1, 2, 3]
        self.output_path = './output'

        # 20 MHz is used by GRID-09 for us-count based time reconstruction.
        self.crystal_freq = 2.0e7

        # ── Protocol Parsers (Stage 1) ──────────────────────────────────

        # Science packet: 510 bytes total (header+payload+tail)
        self.tte_parser = ProtocolParser(
            frame_pattern=b'\xAA\xBB\xCC.{504}\xDD\xEE\xFF',
            frame_size=510,
            header_spec={
                'utc': {'offset': 14, 'size': 4, 'endian': 'big'},
                'us_count0': {'offset': 4, 'size': 8, 'endian': 'big'},
            },
            filters=[lambda h: h['utc'] != 0],
        )

        # Housekeeping packet: 498 bytes (header+payload+tail+crc16)
        self.hk_parser = ProtocolParser(
            frame_pattern=b'\x12\x34\x56.{490}\x78\x9A\xBC.{2}',
            frame_size=498,
            header_spec={
                'utc': {'offset': 3, 'size': 4, 'endian': 'big'},
            },
            crc={
                'func': crc16_xmodem_nd,
                'data_range': (0, 496),
                'stored_offset': 496,
                'stored_size': 2,
            },
            filters=[lambda h: h['utc'] != 0],
        )

        # High Flux 50ms packet: 510 bytes (8 energy bins, 60 time bins)
        self.highflux_50ms_parser = ProtocolParser(
            frame_pattern=b'\x1A\x2B\x3C.{502}\x4D\x5E\x6F',
            frame_size=510,
            header_spec={
                'utc': {'offset': 12, 'size': 4, 'endian': 'big'},
                'pps': {'offset': 16, 'size': 8, 'endian': 'big'},
                'usc': {'offset': 4, 'size': 8, 'endian': 'big'},
                'channel': {'offset': 3, 'size': 1, 'endian': 'big'},
                'validbin': {'offset': 504, 'size': 1, 'endian': 'big'},
            },
            crc={
                'func': crc16_xmodem_nd,
                'data_range': (0, 508),
                'stored_offset': 508,
                'stored_size': 2,
            },
            filters=[lambda h: h['utc'] != 0],
        )

        # High Flux 1s packet: 510 bytes (80 energy bins, 5 time bins)
        self.highflux_1s_parser = ProtocolParser(
            frame_pattern=b'\xA1\xB2\xC3.{502}\xD4\xE5\xF6',
            frame_size=510,
            header_spec={
                'utc': {'offset': 12, 'size': 4, 'endian': 'big'},
                'pps': {'offset': 16, 'size': 8, 'endian': 'big'},
                'usc': {'offset': 4, 'size': 8, 'endian': 'big'},
                'channel': {'offset': 3, 'size': 1, 'endian': 'big'},
                'validbin': {'offset': 504, 'size': 1, 'endian': 'big'},
            },
            crc={
                'func': crc16_xmodem_nd,
                'data_range': (0, 508),
                'stored_offset': 508,
                'stored_size': 2,
            },
            filters=[lambda h: h['utc'] != 0],
        )

        # High Flux 50ms decoder for spectrum data
        self.highflux_50ms_decoder = PacketDecoder(field_spec=[
            {'name': 'CHANNEL', 'offset': 3, 'dtype': 'uint8'},
            {'name': 'USC', 'offset': 4, 'dtype': 'uint64_be'},
            {'name': 'UTC', 'offset': 12, 'dtype': 'uint32_be'},
            {'name': 'PPS', 'offset': 16, 'dtype': 'uint64_be'},
            {'name': 'VALIDBIN', 'offset': 504, 'dtype': 'uint8'},
            {'name': 'SPEC', 'offset': 24, 'dtype': 'uint8', 'repeat': 480, 'reshape': (60, 8)},
        ])

        # High Flux 1s decoder for spectrum data
        self.highflux_1s_decoder = PacketDecoder(field_spec=[
            {'name': 'CHANNEL', 'offset': 3, 'dtype': 'uint8'},
            {'name': 'VALIDBIN', 'offset': 504, 'dtype': 'uint8'},
            {'name': 'TIME_BINS', 'offset': 24, 'dtype': 'uint8', 'repeat': 500, 'reshape': (5, 100)},
        ])

        # ── Packet Decoders (Stage 2) ───────────────────────────────────

        # Event #1 has a dedicated layout in each packet.
        self.event_first_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC_PKT',   'offset': 14, 'dtype': 'uint32_be'},
            {'name': 'PPS_REF',   'offset': 18, 'dtype': 'uint64_be'},
            {'name': 'USC0',      'offset': 4,  'dtype': 'uint64_be'},
            {'name': 'CHANNEL0',  'offset': 3,  'dtype': 'uint8'},
            {'name': 'ADC0',      'offset': 12, 'dtype': 'uint16_be'},
        ])

        # Events #2-#44 share a repeated 11-byte structure.
        self.event_tail_decoder = PacketDecoder(field_spec=[
            {'name': 'CHANNEL_TAIL', 'offset': 0, 'dtype': 'uint8',
             'scope': 'event', 'event_offset': 26, 'event_stride': 11,
             'event_count': 43},
            {'name': 'USC_TAIL',     'offset': 1, 'dtype': 'uint64_be',
             'scope': 'event', 'event_offset': 26, 'event_stride': 11,
             'event_count': 43},
            {'name': 'ADC_TAIL',     'offset': 9, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 26, 'event_stride': 11,
             'event_count': 43},
        ])

        # Housekeeping packet has 7 repeated sub-packets, each 70 bytes.
        self.hk_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC', 'offset': 0, 'dtype': 'uint32_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'PPS', 'offset': 4, 'dtype': 'uint64_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'USC', 'offset': 12, 'dtype': 'uint64_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},

            {'name': 'SIPM_TEMP0_RAW', 'offset': 20, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'SIPM_TEMP1_RAW', 'offset': 22, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'SIPM_TEMP2_RAW', 'offset': 24, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'SIPM_TEMP3_RAW', 'offset': 26, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},

            {'name': 'ADC_TEMP0_RAW', 'offset': 28, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'ADC_TEMP1_RAW', 'offset': 30, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'ADC_TEMP2_RAW', 'offset': 32, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'ADC_TEMP3_RAW', 'offset': 34, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},

            {'name': 'VMON0', 'offset': 36, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'VMON1', 'offset': 38, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'VMON2', 'offset': 40, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'VMON3', 'offset': 42, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},

            {'name': 'IMON0', 'offset': 44, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'IMON1', 'offset': 46, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'IMON2', 'offset': 48, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'IMON3', 'offset': 50, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},

            {'name': 'MCU_TEMP', 'offset': 52, 'dtype': 'uint16_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'UTC_PPS', 'offset': 54, 'dtype': 'uint64_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
            {'name': 'PPS_USC', 'offset': 62, 'dtype': 'uint64_be',
             'scope': 'event', 'event_offset': 3, 'event_stride': 70,
             'event_count': 7},
        ])

        # ── Calibrators (Stage 3) ──────────────────────────────────────

        self.adc_calibrator = Calibrator(
            func='identity_with_mask',
            coefficients={0: 'passthrough', 1: 'passthrough',
                          2: 'passthrough', 3: 'passthrough'},
            channel_field='CHANNEL',
        )
        self.energy_calibrator = None

    # ================================================================
    # Stage 1 — Packet Extraction
    # ================================================================

    def find_and_unpack_lvds_packets(self, data_lvds: bytes) -> bytes:
        """GRID-09 has no LVDS envelope in this pipeline input."""
        return data_lvds

    def find_and_unpack_app_packets(self, data_app: bytes) -> dict:
        """GRID-09 has no app-layer envelope; SCI/HK are interleaved in raw data."""
        return {'hk': data_app, 'sci': data_app}

    def find_and_classify_tte_frames(self, data_sci: bytes, valid_frame_data: dict):
        """Find GRID-09 science packets (mapped to EVENTS)."""
        results = self.tte_parser.parse_batch(data_sci)
        if not results:
            valid_frame_data['EVENTS'] = [[], [], [], 510]
            return

        utcs = [r['headers']['utc'] for r in results]
        timestamps = [r['headers']['us_count0'] for r in results]
        packets = [r['frame'] for r in results]
        valid_frame_data['EVENTS'] = [utcs, timestamps, packets, 510]

    def find_and_classify_spec_frames(self, data_sci: bytes, valid_frame_data: dict):
        """Find GRID-09 high-flux packets (both 50ms and 1s modes)."""
        # Initialize empty arrays for high-flux packets
        valid_frame_data['HIGHFLUX50MS'] = [[], [], [], [], [], [], 510]
        valid_frame_data['HIGHFLUX1S'] = [[], [], [], [], [], [], 510]
        
        # Try to parse 50ms high-flux packets (may fail if no such packets)
        try:
            results_50ms = self.highflux_50ms_parser.parse_batch(data_sci)
            if results_50ms:
                utcs = [r['headers']['utc'] for r in results_50ms]
                pps = [r['headers']['pps'] for r in results_50ms]
                usc = [r['headers']['usc'] for r in results_50ms]
                channel = [r['headers']['channel'] for r in results_50ms]
                validbin = [r['headers']['validbin'] for r in results_50ms]
                packets = [r['frame'] for r in results_50ms]
                valid_frame_data['HIGHFLUX50MS'] = [utcs, pps, usc, channel, validbin, packets, 510]
        except Exception:
            pass
        
        # Try to parse 1s high-flux packets (may fail if no such packets)
        try:
            results_1s = self.highflux_1s_parser.parse_batch(data_sci)
            if results_1s:
                utcs = [r['headers']['utc'] for r in results_1s]
                pps = [r['headers']['pps'] for r in results_1s]
                usc = [r['headers']['usc'] for r in results_1s]
                channel = [r['headers']['channel'] for r in results_1s]
                validbin = [r['headers']['validbin'] for r in results_1s]
                packets = [r['frame'] for r in results_1s]
                valid_frame_data['HIGHFLUX1S'] = [utcs, pps, usc, channel, validbin, packets, 510]
        except Exception:
            pass

    def find_and_handle_hk_frames(self, data_hk: bytes, valid_frame_data: dict):
        """Find GRID-09 housekeeping packets."""
        results = self.hk_parser.parse_batch(data_hk)
        if not results:
            valid_frame_data['HOUSEKEEPING'] = [[], [], [], 498]
            return

        utcs = [r['headers']['utc'] for r in results]
        packets = [r['frame'] for r in results]
        valid_frame_data['HOUSEKEEPING'] = [utcs, [], packets, 498]

    def extract_packets(self, filename: str) -> dict:
        """Full GRID-09 extraction pipeline (SCI/HK only)."""
        raw_data = BulkIO.read(filename, fmt='binary')
        valid_frame_data = {}
        self.find_and_classify_tte_frames(raw_data, valid_frame_data)
        self.find_and_classify_spec_frames(raw_data, valid_frame_data)
        self.find_and_handle_hk_frames(raw_data, valid_frame_data)
        return valid_frame_data

    # ================================================================
    # Stage 2 — Packet Decoding
    # ================================================================

    @staticmethod
    def _decode_signed12(raw_values: np.ndarray) -> np.ndarray:
        """Decode 12-bit two's-complement values stored in uint16 containers."""
        v = np.asarray(raw_values, dtype=np.uint16) & 0x0FFF
        signed = v.astype(np.int32)
        neg = signed >= 0x800
        signed[neg] -= 0x1000
        return signed.astype(np.int16)

    @staticmethod
    def _convert_vmon_raw_to_volt_vectorized(vmon_raw: np.ndarray) -> np.ndarray:
        """Convert VMON raw ADC values to monitor voltage (V)."""
        vmon_raw = np.asarray(vmon_raw, dtype=np.float64)
        return vmon_raw / 4096.0 * 3.3 * 11.0

    @staticmethod
    def _convert_imon_raw_to_microamp_vectorized(imon_raw: np.ndarray) -> np.ndarray:
        """Convert IMON raw ADC values to leakage current (uA)."""
        imon_raw = np.asarray(imon_raw, dtype=np.float64)
        # ADC model gives mA-scale value; convert to uA for 11B-compatible unit.
        return imon_raw / 4096.0 * 3.3 * 1000.0

    @staticmethod
    def _compute_sipm_bias_vectorized(vmon_v: np.ndarray, imon_uA: np.ndarray) -> np.ndarray:
        """Compute SiPM working bias (V) from monitor voltage and leakage current."""
        vmon_v = np.asarray(vmon_v, dtype=np.float64)
        imon_uA = np.asarray(imon_uA, dtype=np.float64)
        # Vdrop = I * R, with I converted from uA to A and R_series ~= 1.1 kOhm.
        return vmon_v - (imon_uA * 1.0e-6) * 1.1e3

    def unpack_packets(self, packet_type: str, raw_packets) -> dict:
        if packet_type == 'EVENTS':
            return self._unpack_events(raw_packets)
        if packet_type == 'HOUSEKEEPING':
            return self._unpack_hk(raw_packets)
        if packet_type == 'HIGHFLUX50MS':
            return self._unpack_highflux_50ms(raw_packets)
        if packet_type == 'HIGHFLUX1S':
            return self._unpack_highflux_1s(raw_packets)
        if packet_type == 'SPECTRA':
            return {}
        raise ValueError(f"Unknown packet type: {packet_type}")

    def _unpack_events(self, raw_packets) -> dict:
        first = self.event_first_decoder.decode(raw_packets)
        tail = self.event_tail_decoder.decode(raw_packets)

        n_pkts = len(first['UTC_PKT'])
        if n_pkts == 0:
            return {
                'UTC': ['J', 's', np.array([], dtype=np.uint32)],
                'TIMESTAMP_REF': ['K', '', np.array([], dtype=np.uint64)],
                'TIMESTAMP_OFFSET': ['J', '', np.array([], dtype=np.uint32)],
                'CHANNEL': ['I', '', np.array([], dtype=np.uint16)],
                'ADC_VALUE': ['I', '', np.array([], dtype=np.uint16)],
            }

        ch = np.empty((n_pkts, 44), dtype=np.uint16)
        usc = np.empty((n_pkts, 44), dtype=np.uint64)
        adc = np.empty((n_pkts, 44), dtype=np.uint16)

        ch[:, 0] = first['CHANNEL0'].astype(np.uint16)
        usc[:, 0] = first['USC0'].astype(np.uint64)
        adc[:, 0] = first['ADC0'].astype(np.uint16)

        ch[:, 1:] = tail['CHANNEL_TAIL'].reshape(n_pkts, 43).astype(np.uint16)
        usc[:, 1:] = tail['USC_TAIL'].reshape(n_pkts, 43).astype(np.uint64)
        adc[:, 1:] = tail['ADC_TAIL'].reshape(n_pkts, 43).astype(np.uint16)

        utc = np.repeat(first['UTC_PKT'][:, None], 44, axis=1).astype(np.uint32)
        pps_ref = np.repeat(first['PPS_REF'][:, None], 44, axis=1).astype(np.uint64)

        # Reconstruct sub-second offset from per-packet us-count baseline.
        ts_offset = usc - usc[:, [0]]
        ts_offset = np.clip(ts_offset, 0, np.iinfo(np.uint32).max).astype(np.uint32)

        return {
            'UTC': ['J', 's', utc.ravel()],
            'TIMESTAMP_REF': ['K', '', pps_ref.ravel()],
            'TIMESTAMP_OFFSET': ['J', '', ts_offset.ravel()],
            'CHANNEL': ['I', '', ch.ravel()],
            'ADC_VALUE': ['I', '', adc.ravel()],
        }

    def _unpack_hk(self, raw_packets) -> dict:
        decoded = self.hk_decoder.decode(raw_packets)

        sipm_temp0 = self._decode_signed12(decoded['SIPM_TEMP0_RAW'])
        sipm_temp1 = self._decode_signed12(decoded['SIPM_TEMP1_RAW'])
        sipm_temp2 = self._decode_signed12(decoded['SIPM_TEMP2_RAW'])
        sipm_temp3 = self._decode_signed12(decoded['SIPM_TEMP3_RAW'])

        adc_temp0 = self._decode_signed12(decoded['ADC_TEMP0_RAW'])
        adc_temp1 = self._decode_signed12(decoded['ADC_TEMP1_RAW'])
        adc_temp2 = self._decode_signed12(decoded['ADC_TEMP2_RAW'])
        adc_temp3 = self._decode_signed12(decoded['ADC_TEMP3_RAW'])

        vmon0_raw = decoded['VMON0'].astype(np.uint16)
        vmon1_raw = decoded['VMON1'].astype(np.uint16)
        vmon2_raw = decoded['VMON2'].astype(np.uint16)
        vmon3_raw = decoded['VMON3'].astype(np.uint16)

        imon0_raw = decoded['IMON0'].astype(np.uint16)
        imon1_raw = decoded['IMON1'].astype(np.uint16)
        imon2_raw = decoded['IMON2'].astype(np.uint16)
        imon3_raw = decoded['IMON3'].astype(np.uint16)

        vbias_mon0_v = self._convert_vmon_raw_to_volt_vectorized(vmon0_raw)
        vbias_mon1_v = self._convert_vmon_raw_to_volt_vectorized(vmon1_raw)
        vbias_mon2_v = self._convert_vmon_raw_to_volt_vectorized(vmon2_raw)
        vbias_mon3_v = self._convert_vmon_raw_to_volt_vectorized(vmon3_raw)

        imon0_uA = self._convert_imon_raw_to_microamp_vectorized(imon0_raw)
        imon1_uA = self._convert_imon_raw_to_microamp_vectorized(imon1_raw)
        imon2_uA = self._convert_imon_raw_to_microamp_vectorized(imon2_raw)
        imon3_uA = self._convert_imon_raw_to_microamp_vectorized(imon3_raw)

        vmon0_v = self._compute_sipm_bias_vectorized(vbias_mon0_v, imon0_uA)
        vmon1_v = self._compute_sipm_bias_vectorized(vbias_mon1_v, imon1_uA)
        vmon2_v = self._compute_sipm_bias_vectorized(vbias_mon2_v, imon2_uA)
        vmon3_v = self._compute_sipm_bias_vectorized(vbias_mon3_v, imon3_uA)

        return {
            'UTC': ['J', 's', decoded['UTC'].astype(np.uint32)],
            'PPS': ['K', '', decoded['PPS'].astype(np.uint64)],
            'USC': ['K', '', decoded['USC'].astype(np.uint64)],
            'SIPM_TEMP0': ['I', '0.0625C', sipm_temp0],
            'SIPM_TEMP1': ['I', '0.0625C', sipm_temp1],
            'SIPM_TEMP2': ['I', '0.0625C', sipm_temp2],
            'SIPM_TEMP3': ['I', '0.0625C', sipm_temp3],
            'ADC_TEMP0': ['I', '0.0625C', adc_temp0],
            'ADC_TEMP1': ['I', '0.0625C', adc_temp1],
            'ADC_TEMP2': ['I', '0.0625C', adc_temp2],
            'ADC_TEMP3': ['I', '0.0625C', adc_temp3],
            'VMON0_RAW': ['I', 'raw', vmon0_raw],
            'VMON1_RAW': ['I', 'raw', vmon1_raw],
            'VMON2_RAW': ['I', 'raw', vmon2_raw],
            'VMON3_RAW': ['I', 'raw', vmon3_raw],
            'IMON0_RAW': ['I', 'raw', imon0_raw],
            'IMON1_RAW': ['I', 'raw', imon1_raw],
            'IMON2_RAW': ['I', 'raw', imon2_raw],
            'IMON3_RAW': ['I', 'raw', imon3_raw],
            # VMON is the SiPM working bias (after leak-current drop correction).
            'VMON0': ['D', 'V', vmon0_v],
            'VMON1': ['D', 'V', vmon1_v],
            'VMON2': ['D', 'V', vmon2_v],
            'VMON3': ['D', 'V', vmon3_v],
            'IMON0': ['D', 'uA', imon0_uA],
            'IMON1': ['D', 'uA', imon1_uA],
            'IMON2': ['D', 'uA', imon2_uA],
            'IMON3': ['D', 'uA', imon3_uA],
            'VBIAS_MON0': ['D', 'V', vbias_mon0_v],
            'VBIAS_MON1': ['D', 'V', vbias_mon1_v],
            'VBIAS_MON2': ['D', 'V', vbias_mon2_v],
            'VBIAS_MON3': ['D', 'V', vbias_mon3_v],
            'MCU_TEMP': ['I', 'raw', decoded['MCU_TEMP'].astype(np.uint16)],
            'UTC_PPS': ['K', '', decoded['UTC_PPS'].astype(np.uint64)],
            'PPS_USC': ['K', '', decoded['PPS_USC'].astype(np.uint64)],
        }

    def _unpack_highflux_50ms(self, raw_packets) -> dict:
        """Unpack GRID-09 50ms high-flux packets.
        
        Each packet contains:
        - Header: channel (1B), usc (8B), utc (4B), pps (8B)
        - Data: 60 time bins, each with 8 energy bins (1B each)
        - Footer: validbin (1B), CRC16 (2B)
        """
        if not raw_packets:
            return {
                'UTC': ['J', 's', np.array([], dtype=np.uint32)],
                'USC': ['K', '', np.array([], dtype=np.uint64)],
                'PPS': ['K', '', np.array([], dtype=np.uint64)],
                'CHANNEL': ['I', '', np.array([], dtype=np.uint16)],
                'VALIDBIN': ['I', '', np.array([], dtype=np.uint16)],
                'SPEC': ['I', '', np.array([], dtype=np.uint16)],
                'COUNT': ['D', '', np.array([], dtype=np.float64)],
            }

        # Use decoder to extract all fields
        decoded = self.highflux_50ms_decoder.decode(raw_packets)

        n_pkts = len(raw_packets)
        max_time_bins = 60
        max_energy_bins = 8
        spec_data = decoded['SPEC']  # shape: (n_pkts, 60, 8)

        # Build output arrays
        utc_list = []
        usc_list = []
        pps_list = []
        channel_list = []
        validbin_list = []
        spec_list = []
        count_list = []

        for i in range(n_pkts):
            channel = headers['CHANNEL'][i]
            usc_base = headers['USC'][i]
            utc = headers['UTC'][i]
            pps = headers['PPS'][i]
            validbin = headers['VALIDBIN'][i]

            # Process each valid time bin
            for j in range(validbin):
                # Calculate USC for this time bin
                usc = usc_base + int(j * 0.05 * self.crystal_freq)

                # Extract spectrum for this time bin
                spec = spec_data[i, j, :]
                count = int(spec.sum())

                utc_list.append(utc)
                usc_list.append(usc)
                pps_list.append(pps)
                channel_list.append(channel)
                validbin_list.append(validbin)
                spec_list.append(spec)
                count_list.append(count)

            # Fill remaining time bins with zeros
            for j in range(validbin, max_time_bins):
                utc_list.append(0)
                usc_list.append(0)
                pps_list.append(0)
                channel_list.append(100)  # Invalid channel marker
                validbin_list.append(validbin)
                spec_list.append(np.zeros(max_energy_bins, dtype=np.uint16))
                count_list.append(0.0)

        return {
            'UTC': ['J', 's', np.array(utc_list, dtype=np.uint32)],
            'USC': ['K', '', np.array(usc_list, dtype=np.uint64)],
            'PPS': ['K', '', np.array(pps_list, dtype=np.uint64)],
            'CHANNEL': ['I', '', np.array(channel_list, dtype=np.uint16)],
            'VALIDBIN': ['I', '', np.array(validbin_list, dtype=np.uint16)],
            'SPEC': ['I', '', np.array(spec_list, dtype=np.uint16)],
            'COUNT': ['D', '', np.array(count_list, dtype=np.float64)],
        }

    def _unpack_highflux_1s(self, raw_packets) -> dict:
        """Unpack GRID-09 1s high-flux packets.
        
        Each packet contains:
        - 5 time bins, each with:
          - Header: usc (8B), utc (4B), pps (8B)
          - Data: 80 energy bins (1B each)
        - Footer: validbin (1B), CRC16 (2B)
        """
        if not raw_packets:
            return {
                'UTC': ['J', 's', np.array([], dtype=np.uint32)],
                'USC': ['K', '', np.array([], dtype=np.uint64)],
                'PPS': ['K', '', np.array([], dtype=np.uint64)],
                'CHANNEL': ['I', '', np.array([], dtype=np.uint16)],
                'VALIDBIN': ['I', '', np.array([], dtype=np.uint16)],
                'SPEC': ['I', '', np.array([], dtype=np.uint16)],
                'COUNT': ['D', '', np.array([], dtype=np.float64)],
            }

        # Decode headers
        headers = PacketDecoder(field_spec=[
            {'name': 'CHANNEL', 'offset': 3, 'dtype': 'uint8'},
            {'name': 'VALIDBIN', 'offset': 504, 'dtype': 'uint8'},
        ]).decode(raw_packets)

        # Stack packets into 2D array for vectorized access
        n_pkts = len(raw_packets)
        all_data = np.array([np.frombuffer(pkt, dtype=np.uint8) for pkt in raw_packets])

        # Extract spectrum data (5 time bins x 80 energy bins per packet)
        # Each time bin is 100 bytes: usc(8) + utc(4) + pps(8) + spec(80)
        max_time_bins = 5
        max_energy_bins = 80
        bin_size = 100
        spec_shape = (n_pkts, max_time_bins, max_energy_bins)
        
        # Extract all time bin data
        bin_data = all_data[:, 24:24 + max_time_bins * bin_size].reshape(n_pkts, max_time_bins, bin_size)
        spec_data = bin_data[:, :, 20:20 + max_energy_bins]

        # Extract time info for each bin
        usc_data = (bin_data[:, :, 0:8].view(dtype=np.uint64).reshape(n_pkts, max_time_bins))
        utc_data = (bin_data[:, :, 8:12].view(dtype=np.uint32).reshape(n_pkts, max_time_bins))
        pps_data = (bin_data[:, :, 12:20].view(dtype=np.uint64).reshape(n_pkts, max_time_bins))

        # Build output arrays
        utc_list = []
        usc_list = []
        pps_list = []
        channel_list = []
        validbin_list = []
        spec_list = []
        count_list = []

        for i in range(n_pkts):
            channel = headers['CHANNEL'][i]
            validbin = headers['VALIDBIN'][i]

            # Process each valid time bin
            for j in range(validbin):
                usc = usc_data[i, j]
                utc = utc_data[i, j]
                pps = pps_data[i, j]
                spec = spec_data[i, j, :]
                count = int(spec.sum())

                utc_list.append(utc)
                usc_list.append(usc)
                pps_list.append(pps)
                channel_list.append(channel)
                validbin_list.append(validbin)
                spec_list.append(spec)
                count_list.append(count)

            # Fill remaining time bins with zeros
            for j in range(validbin, max_time_bins):
                utc_list.append(0)
                usc_list.append(0)
                pps_list.append(0)
                channel_list.append(100)  # Invalid channel marker
                validbin_list.append(validbin)
                spec_list.append(np.zeros(max_energy_bins, dtype=np.uint16))
                count_list.append(0.0)

        return {
            'UTC': ['J', 's', np.array(utc_list, dtype=np.uint32)],
            'USC': ['K', '', np.array(usc_list, dtype=np.uint64)],
            'PPS': ['K', '', np.array(pps_list, dtype=np.uint64)],
            'CHANNEL': ['I', '', np.array(channel_list, dtype=np.uint16)],
            'VALIDBIN': ['I', '', np.array(validbin_list, dtype=np.uint16)],
            'SPEC': ['I', '', np.array(spec_list, dtype=np.uint16)],
            'COUNT': ['D', '', np.array(count_list, dtype=np.float64)],
        }

    # ================================================================
    # Stage 3 — Calibration
    # ================================================================

    def read_ec_coef(self, ec_coef_dir=None):
        """Load GRID-09 energy coefficients if available; else fallback to identity."""
        self.energy_calibrator = None

    def calibrate_adc(self, adc_value, channel):
        return float(adc_value)

    def calibrate_adc_vectorized(self, adc_values, channels):
        return self.adc_calibrator.calibrate(adc_values, channels)

    def adc_to_energy(self, adc_calibrated, channel):
        if self.energy_calibrator is None:
            return float(adc_calibrated)
        result = self.energy_calibrator.calibrate(
            np.array([adc_calibrated]), np.array([channel])
        )
        return float(result[0])

    def adc_to_energy_vectorized(self, adc_calibrated, channels):
        if self.energy_calibrator is None:
            return np.asarray(adc_calibrated, dtype=np.float64)
        return self.energy_calibrator.calibrate(adc_calibrated, channels)
