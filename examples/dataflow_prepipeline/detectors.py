"""
Detector Classes for Dataflow Pipeline
=======================================

This module contains the Detector base class and GRID11BDetector implementation
for use with the dataflow pipeline. These classes are adapted from the original
implementation in grid_pre_pipline/src/detectors/ to work with the dataflow API.

The classes maintain the same interface and extraction logic as the original,
but are structured to work with ProcessNode functions in the pipeline.
"""

import os
import re
import struct
import json
import numpy as np
from numba import jit

# ============================================================================
# CRC Tables and Functions (from detector_utils.py)
# ============================================================================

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
            crc_result[i] = (crc_result[i] << 8) ^ crc16_ccitt_table[(crc_result[i] >> 8) ^ data[i, j]]
    return crc_result


def checksum_11b(data: bytes) -> int:
    """
    Calculate GRID-11B checksum (simple byte sum with 16-bit truncation).
    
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
# Detector Base Class
# ============================================================================

class Detector:
    """
    Base class for GRID detector implementations.
    
    This class defines the interface that all detector implementations must follow.
    Each detector type (GRID-11B, GRID-Ground, etc.) should subclass this and
    implement the required methods.
    """
    
    def __init__(self, detector_name: str, short_name: str, source_pattern: str, valid_channels: list):
        self.detector_name = detector_name
        self.short_name = short_name
        self.source_pattern = source_pattern
        self.gagg_channels = valid_channels
        self.output_path = "./output"

    def extract_packets(self, filename: str) -> dict:
        """Extract packets from raw file (to be implemented by subclass)."""
        raise NotImplementedError("Subclasses must implement extract_packets method")

    def unpack_packets(self, packet_type, raw_packets):
        """Unpack raw packets (to be implemented by subclass)."""
        raise NotImplementedError("Subclasses must implement unpack_packets method")

    def read_ec_coef(self):
        """Load energy calibration coefficients (to be implemented by subclass)."""
        raise NotImplementedError("Subclasses must implement read_ec_coef method")

    def calibrate_adc(self, adc_value, channel):
        """Calibrate ADC value (to be implemented by subclass)."""
        raise NotImplementedError("Subclasses must implement calibrate_adc method")

    def adc_to_energy(self, adc_calibrated, channel):
        """Convert ADC to energy (to be implemented by subclass)."""
        raise NotImplementedError("Subclasses must implement adc_to_energy method")


# ============================================================================
# GRID-11B Detector Implementation
# ============================================================================

class GRID11BDetector(Detector):
    """
    GRID-11B Detector implementation.
    
    This class implements packet extraction and processing for the GRID-11B
    detector. It maintains the same logic as the original implementation
    but is structured to work with the dataflow pipeline.
    """
    
    def __init__(self):
        super().__init__(
            detector_name='GRID-11B',
            short_name='11B',
            source_pattern='JL1PT02A03_*',
            valid_channels=[0, 1, 2]
        )
        
        # Pre-compile regex patterns
        self.lvds_pattern = re.compile(b'\xeb\x90\x57\x16.{2040}\x10\xbd\x59\xbf', re.S)
        self.app_header_pattern = re.compile(b'\x47\x52\x49\x44.{14}', re.S)
        self.app_tail_pattern = b'\x37\x37\x33\x77'
        
        # Note: 0x2b is '+', 0x3f is '?' - both are regex metacharacters
        self.housekeeping_pattern = re.compile(
            re.escape(bytes([0x1a, 0x2b, 0x3c, 0x4d])) + b'.{183}', re.S
        )
        self.event_pattern = re.compile(
            b'\x1c\x1c\x22\x88.{520}\xcc\x11\x88\x22', re.S
        )
        self.spectra_pattern = re.compile(
            re.escape(bytes([0x3f, 0x3f, 0x44, 0xcc])) + b'.{520}' + 
            re.escape(bytes([0x33, 0xff, 0xcc, 0x44])), re.S
        )

    def find_and_unpack_lvds_packets(self, data_lvds: bytes) -> bytes:
        """
        Parse and validate LVDS data packets.
        
        Args:
            data_lvds: Raw bytes from LVDS layer
            
        Returns:
            Concatenated valid data extracted from LVDS packets
        """
        lvds_packets = re.findall(self.lvds_pattern, data_lvds)
        
        datas = []
        for packet in lvds_packets:
            # Length validation
            data_len = struct.unpack('>H', packet[4:6])[0] + 1
            if data_len > 2036 or data_len <= 4:
                continue
            
            # Checksum validation
            check_sum = struct.unpack('>H', packet[2042:2044])[0]
            if check_sum != checksum_11b(packet[4:2042]):
                continue
            
            datas.append(packet[10:6 + data_len])
        
        return b''.join(datas)

    def find_and_unpack_app_packets(self, data_app: bytes) -> dict:
        """
        Parse and validate application layer packets.
        
        Args:
            data_app: Bytes from application layer
            
        Returns:
            dict with 'hk' and 'sci' bytes data
        """
        hk_data = []
        sci_data = []
        
        for match in self.app_header_pattern.finditer(data_app):
            start_pos = match.start()
            
            # Packet length validation
            data_len = struct.unpack('>I', data_app[start_pos + 14:start_pos + 18])[0]
            total_len = 24 + data_len
            if data_len > 8192 or (start_pos + total_len) > len(data_app):
                continue
            
            packet = data_app[start_pos:start_pos + total_len]
            
            # Tail validation
            if packet[total_len - 4:total_len] != self.app_tail_pattern:
                continue
            
            # Checksum validation
            check_sum = struct.unpack('>H', packet[total_len - 6:total_len - 4])[0]
            if check_sum != checksum_11b(packet[4:total_len - 6]):
                continue
            
            # Classify by frame type
            frame_type = packet[12]
            packet_data = packet[18:18 + data_len]
            
            if frame_type == 0x03:  # HK file data
                hk_data.append(packet_data)
            elif frame_type == 0x04:  # Science file data
                sci_data.append(packet_data)
        
        return {
            'hk': b''.join(hk_data),
            'sci': b''.join(sci_data)
        }

    def find_and_classify_tte_frames(self, data_sci: bytes, valid_frame_data: dict):
        """
        Find and classify TTE (Time-Tagged Event) science data frames.
        Uses batched CRC-16 validation for improved performance.
        
        Args:
            data_sci: Science data bytes
            valid_frame_data: dict to store results (modified in-place)
        """
        event_frames = re.findall(self.event_pattern, data_sci)
        
        if not event_frames:
            valid_frame_data['EVENTS'] = [[], [], [], 528]
            return
        
        # Batch CRC-16 validation: stack all frame data and checksums
        n = len(event_frames)
        frame_data = np.array(
            [np.frombuffer(f[0:522], dtype=np.uint8) for f in event_frames]
        )  # (n, 522)
        stored_crc = np.array(
            [struct.unpack('>H', f[522:524])[0] for f in event_frames],
            dtype=np.uint16
        )
        computed_crc = crc16_xmodem_nd(frame_data)  # (n,)
        crc_valid = stored_crc == computed_crc
        
        # Extract UTC and timestamp for all frames, then filter
        utcs = np.array(
            [struct.unpack('>I', f[4:8])[0] for f in event_frames],
            dtype=np.uint32
        )
        valid_mask = crc_valid & (utcs != 0)
        
        valid_indices = np.where(valid_mask)[0]
        event_utcs = utcs[valid_indices].tolist()
        event_timestamps = [
            struct.unpack('>I', event_frames[i][28:32])[0] for i in valid_indices
        ]
        valid_events = [event_frames[i] for i in valid_indices]
        
        valid_frame_data['EVENTS'] = [event_utcs, event_timestamps, valid_events, 528]

    def find_and_classify_spec_frames(self, data_sci: bytes, valid_frame_data: dict):
        """
        Find and classify SPEC (Spectrum Mode) science data frames.
        Uses batched CRC-16 validation for improved performance.
        
        Args:
            data_sci: Science data bytes
            valid_frame_data: dict to store results (modified in-place)
        """
        spectra_frames = re.findall(self.spectra_pattern, data_sci)
        
        if not spectra_frames:
            valid_frame_data['SPECTRA'] = [[], [], [], 528]
            return
        
        # Batch CRC-16 validation
        n = len(spectra_frames)
        frame_data = np.array(
            [np.frombuffer(f[0:522], dtype=np.uint8) for f in spectra_frames]
        )
        stored_crc = np.array(
            [struct.unpack('>H', f[522:524])[0] for f in spectra_frames],
            dtype=np.uint16
        )
        computed_crc = crc16_xmodem_nd(frame_data)
        crc_valid = stored_crc == computed_crc
        
        utcs = np.array(
            [struct.unpack('>I', f[4:8])[0] for f in spectra_frames],
            dtype=np.uint32
        )
        valid_mask = crc_valid & (utcs != 0)
        
        valid_indices = np.where(valid_mask)[0]
        spec_utcs = utcs[valid_indices].tolist()
        spec_timestamps = [
            struct.unpack('>I', spectra_frames[i][28:32])[0] for i in valid_indices
        ]
        valid_specs = [spectra_frames[i] for i in valid_indices]
        
        valid_frame_data['SPECTRA'] = [spec_utcs, spec_timestamps, valid_specs, 528]

    def find_and_handle_hk_frames(self, data_hk: bytes, valid_frame_data: dict):
        """
        Find and process housekeeping data frames.
        Uses batched CRC-16 validation for improved performance.
        
        Args:
            data_hk: Housekeeping data bytes
            valid_frame_data: dict to store results (modified in-place)
        """
        hk_frames = re.findall(self.housekeeping_pattern, data_hk)
        
        if not hk_frames:
            valid_frame_data['HOUSEKEEPING'] = [[], [], [], 187]
            return
        
        # Filter by length first
        hk_frames = [f for f in hk_frames if len(f) == 187]
        
        if not hk_frames:
            valid_frame_data['HOUSEKEEPING'] = [[], [], [], 187]
            return
        
        # Batch CRC-16 validation
        n = len(hk_frames)
        frame_data = np.array(
            [np.frombuffer(f[0:185], dtype=np.uint8) for f in hk_frames]
        )
        stored_crc = np.array(
            [struct.unpack('>H', f[185:187])[0] for f in hk_frames],
            dtype=np.uint16
        )
        computed_crc = crc16_xmodem_nd(frame_data)
        crc_valid = stored_crc == computed_crc
        
        utcs = np.array(
            [struct.unpack('>I', f[4:8])[0] for f in hk_frames],
            dtype=np.uint32
        )
        valid_mask = crc_valid & (utcs != 0)
        
        valid_indices = np.where(valid_mask)[0]
        hk_utcs = utcs[valid_indices].tolist()
        valid_hks = [hk_frames[i] for i in valid_indices]
        
        valid_frame_data['HOUSEKEEPING'] = [hk_utcs, [], valid_hks, 187]

    def extract_packets(self, filename: str) -> dict:
        """
        Extract all packets from a GRID-11B raw data file.
        
        This orchestrates the full extraction pipeline:
        1. Read raw data
        2. Parse LVDS packets
        3. Parse application layer packets
        4. Classify TTE frames
        5. Classify SPEC frames
        6. Handle HK frames
        
        Args:
            filename: Path to raw data file (.dat)
            
        Returns:
            dict with keys 'EVENTS', 'SPECTRA', 'HOUSEKEEPING'
            Each value is [utcs, timestamps, packets, packet_length]
        """
        with open(filename, 'rb') as f:
            data_lvds = f.read()
        
        # LVDS packet parsing
        data_app = self.find_and_unpack_lvds_packets(data_lvds)
        
        # Application layer packet parsing
        data_frame = self.find_and_unpack_app_packets(data_app)
        
        # Frame classification and validation
        valid_frame_data = {}
        self.find_and_classify_tte_frames(data_frame['sci'], valid_frame_data)
        self.find_and_classify_spec_frames(data_frame['sci'], valid_frame_data)
        self.find_and_handle_hk_frames(data_frame['hk'], valid_frame_data)
        
        return valid_frame_data

    def calibrate_adc(self, adc_value, channel):
        """GRID-11B ADC calibration."""
        return np.nan if channel == 3 else float(adc_value)

    def calibrate_adc_vectorized(self, adc_values, channels):
        """
        Vectorized GRID-11B ADC calibration.
        
        For channel 3, returns NaN; otherwise returns the ADC value as float.
        
        Args:
            adc_values: numpy array of ADC values
            channels: numpy array of channel numbers
            
        Returns:
            numpy array of calibrated ADC values
        """
        result = np.asarray(adc_values, dtype=np.float64).copy()
        result[np.asarray(channels) == 3] = np.nan
        return result

    def read_ec_coef(self, ec_coef_dir=None):
        """
        Load energy calibration coefficients from JSON files.
        
        The coefficients define quadratic polynomials for ADC-to-energy
        conversion, with separate low-energy and high-energy ranges.
        
        Args:
            ec_coef_dir: Directory containing ec_coef JSON files.
                         If None, uses default path from grid_pre_pipline docs.
        """
        if ec_coef_dir is None:
            ec_coef_dir = os.path.join(
                os.path.dirname(__file__), '..', '..', 'grid_pre_pipline',
                'docs', '温度偏压标定数据', '03B'
            )
        
        self.ec_low = {}
        self.ec_high = {}
        for channel in range(4):
            filename_channel = '20230903214430_ec_coef_sci_ch' + str(channel) + '.json'
            ec_coef_data_path = os.path.join(ec_coef_dir, filename_channel)
            self.ec_low[channel], self.ec_high[channel] = read_ec_coef(ec_coef_data_path)

    def adc_to_energy(self, adc_calibrated, channel):
        """
        GRID-11B ADC to energy conversion using quadratic calibration.
        
        Uses two-segment quadratic polynomial: low-energy segment up to
        50.2 keV, and high-energy segment above that threshold.
        
        Args:
            adc_calibrated: Calibrated ADC value
            channel: Detector channel number (0-3)
            
        Returns:
            Energy value in keV, or np.nan for invalid channels
        """
        if channel == 3:
            return np.nan
        
        if not hasattr(self, 'ec_low') or not hasattr(self, 'ec_high'):
            # Fallback: identity conversion if coefficients not loaded
            return float(adc_calibrated)
        
        ec_low = self.ec_low[channel]
        a, b, c = ec_low[0], ec_low[1], ec_low[2]
        energy = a * adc_calibrated**2 + b * adc_calibrated + c
        if energy <= 50.2:
            return energy
        
        ec_high = self.ec_high[channel]
        a, b, c = ec_high[0], ec_high[1], ec_high[2]
        energy = a * adc_calibrated**2 + b * adc_calibrated + c
        return energy

    def adc_to_energy_vectorized(self, adc_calibrated, channels):
        """
        Vectorized GRID-11B ADC to energy conversion using quadratic calibration.
        
        Processes all events at once using numpy vectorized operations instead
        of element-by-element Python loops. Uses two-segment quadratic polynomial:
        low-energy segment up to 50.2 keV, and high-energy segment above.
        
        Args:
            adc_calibrated: numpy array of calibrated ADC values
            channels: numpy array of channel numbers (0-3)
            
        Returns:
            numpy array of energy values in keV (NaN for channel 3)
        """
        adc_calibrated = np.asarray(adc_calibrated, dtype=np.float64)
        channels = np.asarray(channels)
        energies = np.full(len(adc_calibrated), np.nan)
        
        if not hasattr(self, 'ec_low') or not hasattr(self, 'ec_high'):
            # Fallback: identity conversion if coefficients not loaded
            valid = channels != 3
            energies[valid] = adc_calibrated[valid].astype(np.float64)
            return energies
        
        # Process each valid channel (0, 1, 2) with vectorized operations
        for ch in range(3):
            mask = channels == ch
            if not np.any(mask):
                continue
            
            adc_ch = adc_calibrated[mask]
            adc_sq = adc_ch ** 2
            
            # Compute low-energy polynomial for all events in this channel
            a_l, b_l, c_l = self.ec_low[ch]
            energy_low = a_l * adc_sq + b_l * adc_ch + c_l
            
            # Compute high-energy polynomial for all events in this channel
            a_h, b_h, c_h = self.ec_high[ch]
            energy_high = a_h * adc_sq + b_h * adc_ch + c_h
            
            # Select: use low-energy result where it's <= 50.2, else high-energy
            energies[mask] = np.where(energy_low <= 50.2, energy_low, energy_high)
        
        return energies

    def unpack_packets(self, packet_type: str, raw_packets) -> dict:
        """
        Unpack raw packets into structured data.
        
        Args:
            packet_type: Type of packet ('EVENTS', 'SPECTRA', 'HOUSEKEEPING')
            raw_packets: List of raw packet bytes
            
        Returns:
            dict with field names as keys and [format, unit, data] as values
        """
        if packet_type == 'EVENTS':
            return unpack_event_packets(raw_packets)
        elif packet_type == 'SPECTRA':
            return unpack_spec_packets(raw_packets)
        elif packet_type == 'HOUSEKEEPING':
            return unpack_hk_packets(raw_packets)
        else:
            raise ValueError(f"Unknown packet type: {packet_type}")


# ============================================================================
# Energy Calibration Coefficient Reader
# ============================================================================

def read_ec_coef(path):
    """
    Read energy calibration coefficients from a JSON file.
    
    Each file contains quadratic polynomial coefficients for a single channel,
    with separate low-energy and high-energy ranges.
    
    Args:
        path: Path to the ec_coef JSON file
        
    Returns:
        tuple: (ec_low, ec_high) - lists of [a, b, c] polynomial coefficients
    """
    with open(path, 'r') as f:
        json_data = f.read()

    data = json.loads(json_data)

    ec_low = data['EC_low']
    ec_high = data['EC_high']

    return ec_low, ec_high


# ============================================================================
# Packet Unpacking Functions
# ============================================================================

def unpack_event_packets(raw_packets) -> dict:
    """
    Unpack EVENT (Time-Tagged Event) packets.
    
    Each packet contains 41 events with UTC time, timestamp, channel, and ADC value.
    Uses vectorized numpy operations for efficient batch unpacking.
    
    Args:
        raw_packets: List of raw EVENT packet bytes (each 528 bytes)
        
    Returns:
        dict with field names as keys and [format, unit, data_list] as values
    """
    n_pkts = len(raw_packets)
    if n_pkts == 0:
        return {
            'UTC': ['J', 's', []],
            'TIMESTAMP_REF': ['K', '', []],
            'TIMESTAMP_OFFSET': ['J', '', []],
            'CHANNEL': ['I', '', []],
            'ADC_VALUE': ['I', '', []]
        }

    # Stack all packets into a single 2-D uint8 array for vectorized access
    all_data = np.array(
        [np.frombuffer(pkt, dtype=np.uint8) for pkt in raw_packets]
    )  # shape (n_pkts, 528)

    # Parse per-packet header fields using big-endian views
    # UTC: bytes 4-7 (uint32 big-endian)
    utc_per_pkt = (all_data[:, 4].astype(np.uint32) << 24 |
                   all_data[:, 5].astype(np.uint32) << 16 |
                   all_data[:, 6].astype(np.uint32) << 8 |
                   all_data[:, 7].astype(np.uint32))
    # TIMESTAMP_REF: bytes 12-19 (uint64 big-endian)
    ts_ref_per_pkt = np.zeros(n_pkts, dtype=np.uint64)
    for b in range(8):
        ts_ref_per_pkt |= all_data[:, 12 + b].astype(np.uint64) << (56 - 8 * b)
    # CHANNEL: bytes 20-21 (uint16 big-endian)
    ch_per_pkt = (all_data[:, 20].astype(np.uint16) << 8 |
                  all_data[:, 21].astype(np.uint16))

    # Broadcast header fields to all 41 events per packet
    n_events = 41
    utc_all = np.repeat(utc_per_pkt, n_events)
    ts_ref_all = np.repeat(ts_ref_per_pkt, n_events)
    ch_all = np.repeat(ch_per_pkt, n_events)

    # Parse event body fields (41 events × 12 bytes each, starting at byte 28)
    # Build column indices for each field across all 41 event slots
    event_offsets = 28 + 12 * np.arange(n_events)  # (41,)

    # TIMESTAMP_OFFSET: 4 bytes big-endian uint32 at event_offset+0
    ts_off = np.zeros((n_pkts, n_events), dtype=np.uint32)
    for b in range(4):
        ts_off |= all_data[:, event_offsets + b].astype(np.uint32) << (24 - 8 * b)

    # ADC_MAX: 2 bytes big-endian uint16 at event_offset+4
    adc_max = (all_data[:, event_offsets + 4].astype(np.uint16) << 8 |
               all_data[:, event_offsets + 5].astype(np.uint16))

    # ADC_BASE: 2 bytes big-endian uint16 at event_offset+6, then round(val/4)
    adc_base_raw = (all_data[:, event_offsets + 6].astype(np.uint16) << 8 |
                    all_data[:, event_offsets + 7].astype(np.uint16))
    adc_base = np.round(adc_base_raw / 4.0).astype(np.int32)

    adc_value = (adc_max.astype(np.int32) - adc_base).ravel()
    ts_off_all = ts_off.ravel()

    # Build return data structure: unpacked[key] = [format, unit, data_array]
    # Keep numpy arrays to avoid expensive .tolist() round-trip conversions.
    # Downstream consumers (save_unpacked_data, fits.Column) accept numpy arrays.
    unpacked = {
        'UTC': ['J', 's', utc_all],
        'TIMESTAMP_REF': ['K', '', ts_ref_all],
        'TIMESTAMP_OFFSET': ['J', '', ts_off_all],
        'CHANNEL': ['I', '', ch_all],
        'ADC_VALUE': ['I', '', adc_value]
    }
    
    return unpacked


def unpack_spec_packets(raw_packets) -> dict:
    """
    Unpack SPECTRA (Spectrum Mode) packets.
    
    Each packet contains long and short spectrum arrays along with metadata.
    Uses vectorized numpy operations for efficient batch unpacking.
    
    Args:
        raw_packets: List of raw SPECTRA packet bytes (each 528 bytes)
        
    Returns:
        dict with field names as keys and [format, unit, data_list] as values
    """
    n_pkts = len(raw_packets)
    if n_pkts == 0:
        return {
            'UTC': ['J', 's', []],
            'TIMESTAMP_REF': ['K', '', []],
            'TIMESTAMP_OFFSET': ['J', '', []],
            'CHANNEL': ['I', '', []],
            'LONG_SPECTRA': ['I', '', []],
            'SHORT_SPECTRA': ['I', '', []]
        }

    # Stack all packets into a single 2-D uint8 array
    all_data = np.array(
        [np.frombuffer(pkt, dtype=np.uint8) for pkt in raw_packets]
    )  # shape (n_pkts, 528)

    # UTC: bytes 4-7 (uint32 big-endian)
    utc = (all_data[:, 4].astype(np.uint32) << 24 |
           all_data[:, 5].astype(np.uint32) << 16 |
           all_data[:, 6].astype(np.uint32) << 8 |
           all_data[:, 7].astype(np.uint32))

    # TIMESTAMP_REF: bytes 12-19 (uint64 big-endian)
    ts_ref = np.zeros(n_pkts, dtype=np.uint64)
    for b in range(8):
        ts_ref |= all_data[:, 12 + b].astype(np.uint64) << (56 - 8 * b)

    # TIMESTAMP_OFFSET: bytes 30-37 (uint64 big-endian)
    ts_off = np.zeros(n_pkts, dtype=np.uint64)
    for b in range(8):
        ts_off |= all_data[:, 30 + b].astype(np.uint64) << (56 - 8 * b)

    # CHANNEL: bytes 20-21 (uint16 big-endian)
    channel = (all_data[:, 20].astype(np.uint16) << 8 |
               all_data[:, 21].astype(np.uint16))

    # Long spectrum: 82 channels, 2 bytes each, starting at byte 38
    long_offsets = 38 + 2 * np.arange(82)
    long_spectra = (all_data[:, long_offsets].astype(np.uint16) << 8 |
                    all_data[:, long_offsets + 1].astype(np.uint16))  # (n_pkts, 82)

    # Short spectra: 20×8 array, 2 bytes each, starting at byte 202
    short_offsets = 202 + 2 * np.arange(160)
    short_raw = (all_data[:, short_offsets].astype(np.uint16) << 8 |
                 all_data[:, short_offsets + 1].astype(np.uint16))  # (n_pkts, 160)
    short_spectra = short_raw.reshape(n_pkts, 20, 8)  # (n_pkts, 20, 8)

    # Build return data structure: keep numpy arrays to avoid expensive
    # .tolist() round-trip. Downstream consumers accept numpy arrays.
    unpacked = {
        'UTC': ['J', 's', utc],
        'TIMESTAMP_REF': ['K', '', ts_ref],
        'TIMESTAMP_OFFSET': ['J', '', ts_off],
        'CHANNEL': ['I', '', channel],
        'LONG_SPECTRA': ['I', '', long_spectra],
        'SHORT_SPECTRA': ['I', '', short_spectra]
    }
    
    return unpacked


def unpack_hk_packets(raw_packets) -> dict:
    """
    Unpack HOUSEKEEPING packets.
    
    Each packet contains temperature, voltage, current, star tracker, and location data.
    Uses vectorized numpy operations for efficient batch unpacking.
    
    Args:
        raw_packets: List of raw HOUSEKEEPING packet bytes (each 187 bytes)
        
    Returns:
        dict with field names as keys and [format, unit, data_list] as values
    """
    n_pkts = len(raw_packets)
    if n_pkts == 0:
        empty = []
        return {
            'UTC': ['J', 's', empty],
            'SIPM_TEMP0': ['I', '0.01K', empty], 'SIPM_TEMP1': ['I', '0.01K', empty],
            'SIPM_TEMP2': ['I', '0.01K', empty], 'SIPM_TEMP3': ['I', '0.01K', empty],
            'VMON0': ['I', 'mV', empty], 'VMON1': ['I', 'mV', empty],
            'VMON2': ['I', 'mV', empty], 'VMON3': ['I', 'mV', empty],
            'IMON0': ['I', 'uA', empty], 'IMON1': ['I', 'uA', empty],
            'IMON2': ['I', 'uA', empty], 'IMON3': ['I', 'uA', empty],
            'SCTR_1_Q1': ['J', '', empty], 'SCTR_1_Q2': ['J', '', empty],
            'SCTR_1_Q3': ['J', '', empty], 'SCTR_1_Q4': ['J', '', empty],
            'SCTR_2_Q1': ['J', '', empty], 'SCTR_2_Q2': ['J', '', empty],
            'SCTR_2_Q3': ['J', '', empty], 'SCTR_2_Q4': ['J', '', empty],
            'LONGITUDE': ['I', 'degree', empty], 'LATITUDE': ['I', 'degree', empty],
        }

    # Stack all packets into a single 2-D uint8 array
    all_data = np.array(
        [np.frombuffer(pkt, dtype=np.uint8) for pkt in raw_packets]
    )  # shape (n_pkts, 187)

    def read_u16(offset):
        """Read big-endian uint16 from all packets at given byte offset."""
        return (all_data[:, offset].astype(np.uint16) << 8 |
                all_data[:, offset + 1].astype(np.uint16))

    def read_u32(offset):
        """Read big-endian uint32 from all packets at given byte offset."""
        return (all_data[:, offset].astype(np.uint32) << 24 |
                all_data[:, offset + 1].astype(np.uint32) << 16 |
                all_data[:, offset + 2].astype(np.uint32) << 8 |
                all_data[:, offset + 3].astype(np.uint32))

    def convert_signed_16bit_vec(values):
        """Vectorized unsigned 16-bit to signed using two's complement."""
        result = values.astype(np.int32)
        mask = result >= (1 << 15)
        result[mask] -= (1 << 16)
        return result

    # UTC: bytes 4-7
    utc = read_u32(4)

    # SiPM temperatures (signed 16-bit, two's complement)
    sipm_temp0 = convert_signed_16bit_vec(read_u16(86))
    sipm_temp1 = convert_signed_16bit_vec(read_u16(92))
    sipm_temp2 = convert_signed_16bit_vec(read_u16(98))
    sipm_temp3 = convert_signed_16bit_vec(read_u16(104))

    # Voltage monitors
    vmon0 = read_u16(82)
    vmon1 = read_u16(88)
    vmon2 = read_u16(94)
    vmon3 = read_u16(100)

    # Current monitors
    imon0 = read_u16(84)
    imon1 = read_u16(90)
    imon2 = read_u16(96)
    imon3 = read_u16(102)

    # Star tracker 1 quaternion
    sctr1_q1 = read_u32(142)
    sctr1_q2 = read_u32(146)
    sctr1_q3 = read_u32(150)
    sctr1_q4 = read_u32(154)

    # Star tracker 2 quaternion
    sctr2_q1 = read_u32(165)
    sctr2_q2 = read_u32(169)
    sctr2_q3 = read_u32(173)
    sctr2_q4 = read_u32(177)

    # Longitude and latitude
    longitude = read_u16(181)
    latitude = read_u16(183)

    # Build return data structure: keep numpy arrays to avoid expensive
    # .tolist() round-trip. Downstream consumers accept numpy arrays.
    unpacked = {
        'UTC': ['J', 's', utc],

        # SiPM temperatures: value / 100 = Kelvin, - 273.15 = Celsius
        'SIPM_TEMP0': ['I', '0.01K', sipm_temp0],
        'SIPM_TEMP1': ['I', '0.01K', sipm_temp1],
        'SIPM_TEMP2': ['I', '0.01K', sipm_temp2],
        'SIPM_TEMP3': ['I', '0.01K', sipm_temp3],

        # Voltage monitors (mV)
        'VMON0': ['I', 'mV', vmon0],
        'VMON1': ['I', 'mV', vmon1],
        'VMON2': ['I', 'mV', vmon2],
        'VMON3': ['I', 'mV', vmon3],

        # Current monitors (μA)
        'IMON0': ['I', 'uA', imon0],
        'IMON1': ['I', 'uA', imon1],
        'IMON2': ['I', 'uA', imon2],
        'IMON3': ['I', 'uA', imon3],

        # Star tracker 1 & 2: [q1, q2, q3] vector, q4 scalar, scale = 1/2147483647
        'SCTR_1_Q1': ['J', '', sctr1_q1],
        'SCTR_1_Q2': ['J', '', sctr1_q2],
        'SCTR_1_Q3': ['J', '', sctr1_q3],
        'SCTR_1_Q4': ['J', '', sctr1_q4],
        'SCTR_2_Q1': ['J', '', sctr2_q1],
        'SCTR_2_Q2': ['J', '', sctr2_q2],
        'SCTR_2_Q3': ['J', '', sctr2_q3],
        'SCTR_2_Q4': ['J', '', sctr2_q4],

        # Sub-satellite point: degrees, scale = 0.01/bit
        'LONGITUDE': ['I', 'degree', longitude],
        'LATITUDE': ['I', 'degree', latitude]
    }
    
    return unpacked
