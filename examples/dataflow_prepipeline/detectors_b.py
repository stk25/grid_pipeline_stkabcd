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
# GRID-B Detector — Pattern-API Implementation
# ============================================================================

class GRIDBDetectorNew:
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
        self.source_pattern = source_pattern
        self.gagg_channels = gagg_channels
        self.output_path = output_path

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
