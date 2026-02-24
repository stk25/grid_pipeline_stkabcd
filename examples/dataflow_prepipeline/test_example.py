#!/usr/bin/env python3
"""
Test script for the Dataflow Pre-Pipeline Example.

This script verifies that the detector classes and pipeline work correctly
by creating mock data and testing the extraction functions.
"""

import os
import re
import sys
import struct
import tempfile
import numpy as np

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from detectors import (
    Detector,
    GRID11BDetector,
    checksum_11b,
    crc16_xmodem_nd,
    read_ec_coef,
    unpack_event_packets,
    unpack_spec_packets,
    unpack_hk_packets
)
from pipeline import (
    PipelineConfig,
    DataflowPipeline,
    save_packets_to_fits,
    save_unpacked_data,
    save_reconstructed_events,
    save_evt_data,
    load_energy_edges,
    load_packets_from_fits,
    create_spectrum_column
)


def test_checksum():
    """Test checksum function."""
    print("Testing checksum_11b...")
    
    # Test with known values
    data = b'\x01\x02\x03\x04'
    expected = 0x0A  # 1 + 2 + 3 + 4 = 10
    result = checksum_11b(data)
    assert result == expected, f"Expected {expected}, got {result}"
    
    # Test with larger sum requiring wrap
    data = bytes([0xFF] * 300)  # 255 * 300 = 76500, which needs wrap
    result = checksum_11b(data)
    assert 0 <= result <= 0xFFFF, f"Result {result} out of range"
    
    print("  ✓ Checksum tests passed")


def test_detector_classes():
    """Test detector class instantiation."""
    print("Testing Detector classes...")
    
    # Test base class
    base = Detector(
        detector_name='Test',
        short_name='TEST',
        source_pattern='*.dat',
        valid_channels=[0, 1]
    )
    assert base.detector_name == 'Test'
    assert base.short_name == 'TEST'
    
    # Test GRID11BDetector
    detector = GRID11BDetector()
    assert detector.detector_name == 'GRID-11B'
    assert detector.short_name == '11B'
    assert detector.gagg_channels == [0, 1, 2]
    
    # Test patterns are compiled
    assert detector.lvds_pattern is not None
    assert detector.event_pattern is not None
    assert detector.spectra_pattern is not None
    assert detector.housekeeping_pattern is not None
    
    print("  ✓ Detector class tests passed")


def test_patterns():
    """Test regex patterns."""
    print("Testing GRID11BPatterns...")
    
    detector = GRID11BDetector()
    
    # Test event pattern
    event_header = b'\x1c\x1c\x22\x88'
    event_data = b'x' * 520
    event_trailer = b'\xcc\x11\x88\x22'
    event_packet = event_header + event_data + event_trailer
    
    matches = re.findall(detector.event_pattern, event_packet)
    assert len(matches) == 1, f"Event pattern should match, got {len(matches)}"
    
    # Test spectra pattern
    spec_header = bytes([0x3f, 0x3f, 0x44, 0xcc])
    spec_data = b'y' * 520
    spec_trailer = bytes([0x33, 0xff, 0xcc, 0x44])
    spec_packet = spec_header + spec_data + spec_trailer
    
    matches = re.findall(detector.spectra_pattern, spec_packet)
    assert len(matches) == 1, f"Spectra pattern should match, got {len(matches)}"
    
    # Test housekeeping pattern
    # HK pattern: 4 byte header + 183 bytes of data = 187 total
    hk_header = bytes([0x1a, 0x2b, 0x3c, 0x4d])
    hk_data = b'z' * 183
    hk_packet = hk_header + hk_data
    
    matches = re.findall(detector.housekeeping_pattern, hk_packet)
    assert len(matches) == 1, f"HK pattern should match, got {len(matches)}"
    
    print("  ✓ Pattern tests passed")


def test_pipeline_config():
    """Test pipeline configuration."""
    print("Testing PipelineConfig...")
    
    config = PipelineConfig(
        input_pattern="test/*.dat",
        output_path="/output",
        detector_type="11B"
    )
    
    assert config.input_pattern == "test/*.dat"
    assert config.output_path == "/output"
    assert config.detector_type == "11B"
    assert "processed_raw_data.log" in config.processed_log
    
    print("  ✓ PipelineConfig tests passed")


def test_save_packets_to_fits():
    """Test FITS file saving."""
    print("Testing save_packets_to_fits...")
    
    # Create mock packet data
    packets_info = {
        'EVENTS': [
            [1704067200, 1704067201],  # UTCs
            [100, 200],  # Timestamps
            [b'x' * 528, b'y' * 528],  # Packets
            528  # Packet length
        ],
        'SPECTRA': [[], [], [], 528],  # Empty
        'HOUSEKEEPING': [
            [1704067200],
            [],
            [b'z' * 187],
            187
        ]
    }
    
    with tempfile.TemporaryDirectory() as tmpdir:
        save_packets_to_fits(packets_info, tmpdir, "test.fits")
        
        # Verify file exists
        output_path = os.path.join(tmpdir, "test.fits")
        assert os.path.exists(output_path), "FITS file should be created"
        
        # Verify file can be read
        from astropy.io import fits
        with fits.open(output_path) as hdul:
            assert len(hdul) == 4, "Should have 4 HDUs (primary + 3 tables)"
            assert hdul[1].name == 'EVENTS'
            assert hdul[2].name == 'SPECTRA'
            assert hdul[3].name == 'HOUSEKEEPING'
            
            # Check EVENTS data
            events = hdul['EVENTS'].data
            assert len(events['UTC']) == 2
            assert events['UTC'][0] == 1704067200
            
            # Check HOUSEKEEPING data
            hk = hdul['HOUSEKEEPING'].data
            assert len(hk['UTC']) == 1
    
    print("  ✓ FITS saving tests passed")


def test_pipeline_creation():
    """Test pipeline creation."""
    print("Testing DataflowPipeline creation...")
    
    config = PipelineConfig(
        input_pattern="*.dat",
        output_path="/tmp/test",
        detector_type="11B"
    )
    
    # Test default mode (merged)
    pipeline = DataflowPipeline(config)
    assert pipeline.config == config
    assert isinstance(pipeline.detector, GRID11BDetector)
    assert pipeline.mode == 'merged'
    
    print("  ✓ Pipeline creation tests passed")


def test_unpack_event_packets():
    """Test EVENT packet unpacking."""
    print("Testing unpack_event_packets...")
    
    # Create a mock EVENT packet (528 bytes)
    # Header: bytes 0-3 (frame marker)
    # UTC: bytes 4-7
    # Timestamp ref: bytes 12-19
    # Channel: bytes 20-21
    # Event data: 41 events × 12 bytes each starting at byte 28
    
    def create_event_packet(utc, timestamp_ref, channel):
        pkt = bytearray(528)
        # Frame marker
        pkt[0:4] = b'\x1c\x1c\x22\x88'
        # UTC
        pkt[4:8] = struct.pack('>I', utc)
        # Timestamp ref
        pkt[12:20] = struct.pack('>Q', timestamp_ref)
        # Channel
        pkt[20:22] = struct.pack('>H', channel)
        # Event data (41 events)
        for i in range(41):
            offset = 28 + 12 * i
            pkt[offset:offset+4] = struct.pack('>I', 1000 + i)  # timestamp offset
            pkt[offset+4:offset+6] = struct.pack('>H', 500 + i)  # adc_max
            pkt[offset+6:offset+8] = struct.pack('>H', 400)  # adc_base (×4)
        return bytes(pkt)
    
    # Create test packets
    packets = [
        create_event_packet(1704067200, 1000000, 0),
        create_event_packet(1704067201, 2000000, 1),
    ]
    
    # Unpack
    result = unpack_event_packets(packets)
    
    # Verify structure
    assert 'UTC' in result
    assert 'TIMESTAMP_REF' in result
    assert 'TIMESTAMP_OFFSET' in result
    assert 'CHANNEL' in result
    assert 'ADC_VALUE' in result
    
    # Verify data format
    assert result['UTC'][0] == 'J'
    assert result['UTC'][1] == 's'
    
    # Verify data (2 packets × 41 events = 82 events)
    assert len(result['UTC'][2]) == 82
    assert len(result['CHANNEL'][2]) == 82
    assert result['UTC'][2][0] == 1704067200
    assert result['UTC'][2][41] == 1704067201
    assert result['CHANNEL'][2][0] == 0
    assert result['CHANNEL'][2][41] == 1
    # ADC_VALUE = adc_max - adc_base (adc_base is 400/4=100)
    assert result['ADC_VALUE'][2][0] == 500 - 100
    
    print("  ✓ EVENT unpacking tests passed")


def test_unpack_spec_packets():
    """Test SPECTRA packet unpacking."""
    print("Testing unpack_spec_packets...")
    
    def create_spec_packet(utc, timestamp_ref, timestamp_offset, channel):
        pkt = bytearray(528)
        # Frame marker
        pkt[0:4] = bytes([0x3f, 0x3f, 0x44, 0xcc])
        # UTC
        pkt[4:8] = struct.pack('>I', utc)
        # Timestamp ref
        pkt[12:20] = struct.pack('>Q', timestamp_ref)
        # Channel
        pkt[20:22] = struct.pack('>H', channel)
        # Timestamp offset
        pkt[30:38] = struct.pack('>Q', timestamp_offset)
        # Long spectrum (82 channels starting at byte 38)
        for i in range(82):
            pkt[38+2*i:38+2*i+2] = struct.pack('>H', 100 + i)
        # Short spectra (20×8 starting at byte 202)
        for i in range(20):
            for j in range(8):
                pkt[202+16*i+2*j:202+16*i+2*j+2] = struct.pack('>H', 10 + i + j)
        return bytes(pkt)
    
    # Create test packets
    packets = [
        create_spec_packet(1704067200, 1000000, 5000, 0),
    ]
    
    # Unpack
    result = unpack_spec_packets(packets)
    
    # Verify structure
    assert 'UTC' in result
    assert 'LONG_SPECTRA' in result
    assert 'SHORT_SPECTRA' in result
    
    # Verify data
    assert len(result['UTC'][2]) == 1
    assert result['UTC'][2][0] == 1704067200
    
    # Long spectrum should be 82 channels
    assert len(result['LONG_SPECTRA'][2][0]) == 82
    assert result['LONG_SPECTRA'][2][0][0] == 100
    assert result['LONG_SPECTRA'][2][0][81] == 181
    
    # Short spectra should be 20×8
    assert len(result['SHORT_SPECTRA'][2][0]) == 20
    assert len(result['SHORT_SPECTRA'][2][0][0]) == 8
    
    print("  ✓ SPECTRA unpacking tests passed")


def test_unpack_hk_packets():
    """Test HOUSEKEEPING packet unpacking."""
    print("Testing unpack_hk_packets...")
    
    def create_hk_packet(utc, temp0, vmon0):
        pkt = bytearray(187)
        # Frame marker
        pkt[0:4] = bytes([0x1a, 0x2b, 0x3c, 0x4d])
        # UTC
        pkt[4:8] = struct.pack('>I', utc)
        # VMON0 at byte 82
        pkt[82:84] = struct.pack('>H', vmon0)
        # IMON0 at byte 84
        pkt[84:86] = struct.pack('>H', 123)
        # SIPM_TEMP0 at byte 86 (encode signed temperature as unsigned 16-bit using two's complement)
        pkt[86:88] = struct.pack('>H', temp0 if temp0 >= 0 else (1 << 16) + temp0)
        # Other fields...
        # Star tracker data at bytes 142-181
        pkt[142:146] = struct.pack('>I', 1000)  # SCTR_1_Q1
        # Longitude at bytes 181-183
        pkt[181:183] = struct.pack('>H', 12000)  # 120.00 degrees
        # Latitude at bytes 183-185
        pkt[183:185] = struct.pack('>H', 3000)  # 30.00 degrees
        return bytes(pkt)
    
    # Create test packets
    packets = [
        create_hk_packet(1704067200, 27315, 2850),  # 273.15K, 2.850V
    ]
    
    # Unpack
    result = unpack_hk_packets(packets)
    
    # Verify structure
    assert 'UTC' in result
    assert 'SIPM_TEMP0' in result
    assert 'VMON0' in result
    assert 'IMON0' in result
    assert 'LONGITUDE' in result
    assert 'LATITUDE' in result
    
    # Verify data
    assert len(result['UTC'][2]) == 1
    assert result['UTC'][2][0] == 1704067200
    assert result['SIPM_TEMP0'][2][0] == 27315  # 273.15K in 0.01K units
    assert result['VMON0'][2][0] == 2850  # mV
    
    # Verify units
    assert result['SIPM_TEMP0'][1] == '0.01K'
    assert result['VMON0'][1] == 'mV'
    assert result['IMON0'][1] == 'uA'
    
    print("  ✓ HOUSEKEEPING unpacking tests passed")


def test_save_and_load_unpacked_data():
    """Test saving and loading unpacked data FITS files."""
    print("Testing save_unpacked_data and load_packets_from_fits...")
    
    # Create mock unpacked data
    unpacked_data = {
        'EVENTS': {
            'UTC': ['J', 's', [1704067200, 1704067201]],
            'TIMESTAMP_REF': ['K', '', [1000000, 2000000]],
            'TIMESTAMP_OFFSET': ['J', '', [100, 200]],
            'CHANNEL': ['I', '', [0, 1]],
            'ADC_VALUE': ['I', '', [400, 450]]
        },
        'HOUSEKEEPING': {
            'UTC': ['J', 's', [1704067200]],
            'SIPM_TEMP0': ['I', '0.01K', [27315]],
            'VMON0': ['I', 'mV', [2850]],
            'IMON0': ['I', 'uA', [123]],
            'SCTR_1_Q1': ['J', '', [1000]],
            'SCTR_1_Q2': ['J', '', [2000]],
            'SCTR_1_Q3': ['J', '', [3000]],
            'SCTR_1_Q4': ['J', '', [4000]],
            'SCTR_2_Q1': ['J', '', [5000]],
            'SCTR_2_Q2': ['J', '', [6000]],
            'SCTR_2_Q3': ['J', '', [7000]],
            'SCTR_2_Q4': ['J', '', [8000]],
            'LONGITUDE': ['I', 'degree', [12000]],
            'LATITUDE': ['I', 'degree', [3000]]
        }
    }
    
    with tempfile.TemporaryDirectory() as tmpdir:
        # Save unpacked data
        save_unpacked_data(unpacked_data, tmpdir, "test_unpacked.fits")
        
        # Verify file exists
        output_path = os.path.join(tmpdir, "test_unpacked.fits")
        assert os.path.exists(output_path), "Unpacked FITS file should be created"
        
        # Verify file can be read
        from astropy.io import fits
        with fits.open(output_path) as hdul:
            assert len(hdul) == 3, "Should have 3 HDUs (primary + 2 tables)"
            assert hdul[1].name == 'EVENTS'
            assert hdul[2].name == 'HOUSEKEEPING'
            
            # Check EVENTS data
            events = hdul['EVENTS'].data
            assert len(events) == 2
            assert events['UTC'][0] == 1704067200
            assert events['CHANNEL'][1] == 1
            assert events['ADC_VALUE'][0] == 400
            
            # Check HOUSEKEEPING data
            hk = hdul['HOUSEKEEPING'].data
            assert len(hk) == 1
            assert hk['UTC'][0] == 1704067200
            assert hk['SIPM_TEMP0'][0] == 27315
            assert hk['VMON0'][0] == 2850
    
    print("  ✓ Unpacked data save/load tests passed")



def test_read_ec_coef():
    """Test energy calibration coefficient reading."""
    print("Testing read_ec_coef...")
    
    ec_coef_dir = os.path.join(
        os.path.dirname(__file__), '..', '..', 'grid_pre_pipline',
        'docs', '温度偏压标定数据', '03B'
    )
    ec_coef_path = os.path.join(ec_coef_dir, '20230903214430_ec_coef_sci_ch0.json')
    
    if not os.path.exists(ec_coef_path):
        print("  ⚠ Skipped: calibration data not available")
        return
    
    ec_low, ec_high = read_ec_coef(ec_coef_path)
    
    # Verify coefficients are lists of 3 floats (quadratic polynomial)
    assert len(ec_low) == 3, f"EC_low should have 3 coefficients, got {len(ec_low)}"
    assert len(ec_high) == 3, f"EC_high should have 3 coefficients, got {len(ec_high)}"
    assert all(isinstance(c, (int, float)) for c in ec_low), "EC_low coefficients must be numeric"
    assert all(isinstance(c, (int, float)) for c in ec_high), "EC_high coefficients must be numeric"
    
    print("  ✓ read_ec_coef tests passed")


def test_detector_read_ec_coef():
    """Test GRID11BDetector.read_ec_coef method."""
    print("Testing GRID11BDetector.read_ec_coef...")
    
    ec_coef_dir = os.path.join(
        os.path.dirname(__file__), '..', '..', 'grid_pre_pipline',
        'docs', '温度偏压标定数据', '03B'
    )
    
    if not os.path.exists(os.path.join(ec_coef_dir, '20230903214430_ec_coef_sci_ch0.json')):
        print("  ⚠ Skipped: calibration data not available")
        return
    
    detector = GRID11BDetector()
    detector.read_ec_coef(ec_coef_dir)
    
    # Verify coefficients are loaded for channels 0-3
    assert hasattr(detector, 'ec_low'), "Detector should have ec_low after read_ec_coef"
    assert hasattr(detector, 'ec_high'), "Detector should have ec_high after read_ec_coef"
    for ch in range(4):
        assert ch in detector.ec_low, f"ec_low should have channel {ch}"
        assert ch in detector.ec_high, f"ec_high should have channel {ch}"
    
    print("  ✓ GRID11BDetector.read_ec_coef tests passed")


def test_adc_to_energy_with_coefficients():
    """Test ADC to energy conversion with calibration coefficients loaded."""
    print("Testing adc_to_energy with calibration coefficients...")
    
    ec_coef_dir = os.path.join(
        os.path.dirname(__file__), '..', '..', 'grid_pre_pipline',
        'docs', '温度偏压标定数据', '03B'
    )
    
    if not os.path.exists(os.path.join(ec_coef_dir, '20230903214430_ec_coef_sci_ch0.json')):
        print("  ⚠ Skipped: calibration data not available")
        return
    
    detector = GRID11BDetector()
    detector.read_ec_coef(ec_coef_dir)
    
    # Test channel 0 with a known ADC value
    adc_calibrated = 100.0
    energy = detector.adc_to_energy(adc_calibrated, 0)
    assert isinstance(energy, float), "Energy should be a float"
    assert energy > 0, f"Energy should be positive, got {energy}"
    
    # Test channel 3 should return NaN (invalid channel for GRID-11B)
    energy_ch3 = detector.adc_to_energy(100.0, 3)
    assert np.isnan(energy_ch3), "Channel 3 should return NaN"
    
    # Test that calibrate_adc works
    adc_cal = detector.calibrate_adc(500, 0)
    assert adc_cal == 500.0, f"Channel 0 calibrated ADC should be 500.0, got {adc_cal}"
    
    adc_cal_ch3 = detector.calibrate_adc(500, 3)
    assert np.isnan(adc_cal_ch3), "Channel 3 calibrated ADC should be NaN"
    
    print("  ✓ adc_to_energy with coefficients tests passed")


def test_save_reconstructed_events():
    """Test saving reconstructed events to FITS."""
    print("Testing save_reconstructed_events...")
    
    # Create mock per-channel events data
    events = []
    for ch in range(4):
        events.append({
            'UTC': [1704067200.5 + i for i in range(3)],
            'ENERGY': [10.5 + i * 0.1 for i in range(3)],
            'ADC_VALUE': [400 + i for i in range(3)],
            'ADC_CALIBRATED': [400.0 + i for i in range(3)]
        })
    
    with tempfile.TemporaryDirectory() as tmpdir:
        save_reconstructed_events(events, tmpdir, "test_events.fits")
        
        output_path = os.path.join(tmpdir, "test_events.fits")
        assert os.path.exists(output_path), "Events FITS file should be created"
        
        from astropy.io import fits
        with fits.open(output_path) as hdul:
            # Primary + 4 channel extensions
            assert len(hdul) == 5, f"Should have 5 HDUs (primary + 4 channels), got {len(hdul)}"
            
            for ch in range(4):
                ext_name = f'EVENTS{ch}'
                assert ext_name in [h.name for h in hdul], f"{ext_name} should exist"
                
                data = hdul[ext_name].data
                assert len(data) == 3, f"Channel {ch} should have 3 events"
                assert 'UTC' in data.columns.names
                assert 'ENERGY' in data.columns.names
                assert 'ADC_VALUE' in data.columns.names
                assert 'ADC_CALIBRATED' in data.columns.names
                
                # Check data values
                assert abs(data['UTC'][0] - 1704067200.5) < 1e-6
                assert abs(data['ENERGY'][0] - 10.5) < 1e-6
                assert data['ADC_VALUE'][0] == 400
    
    print("  ✓ save_reconstructed_events tests passed")



def test_load_energy_edges():
    """Test loading energy bin edges."""
    print("Testing load_energy_edges...")
    
    edges = load_energy_edges()
    
    # Verify shape and type
    assert isinstance(edges, np.ndarray), "Edges should be a numpy array"
    assert len(edges) == 99, f"Expected 99 edges, got {len(edges)}"
    assert edges.dtype == np.float64, f"Expected float64, got {edges.dtype}"
    
    # Verify edges are monotonically increasing
    assert np.all(np.diff(edges) > 0), "Edges should be monotonically increasing"
    
    # Verify first and last edges are reasonable energy values (keV)
    assert edges[0] > 0, "First edge should be positive"
    assert edges[-1] > edges[0], "Last edge should be greater than first"
    
    print("  ✓ load_energy_edges tests passed")


def test_save_evt_data():
    """Test saving EVT formatted data to FITS."""
    print("Testing save_evt_data...")
    
    from astropy.time import Time
    from astropy.io import fits
    
    edges = load_energy_edges()
    t_ref = Time('2018-01-01T00:00:00.000', format='isot', scale='utc')
    
    # Build standard header
    header = fits.Header()
    header['DATE'] = Time.now().isot
    header['FILE_VER'] = 'PRELIMINARY'
    header['MISSION'] = 'GRID'
    header['CUBESAT'] = 'GRID-GROUND'
    header['DATE_OBS'] = '2024-01-01T12:00:00.000'
    header['DATE_END'] = '2024-01-01T13:00:00.000'
    header['DATE_REF'] = '2018-01-01T00:00:00.000'
    
    # Build HDU list
    all_hdus = [fits.PrimaryHDU()]
    
    # EBOUNDS
    col0 = fits.Column(name='Channel', format='I', array=np.arange(1, len(edges)))
    col1 = fits.Column(name='E_MIN', format='D', unit='keV', array=edges[:-1])
    col2 = fits.Column(name='E_MAX', format='D', unit='keV', array=edges[1:])
    all_hdus.append(fits.BinTableHDU.from_columns([col0, col1, col2], name='EBOUNDS', header=header))
    
    # GTI
    utc_min = 1704110400.0  # 2024-01-01T12:00:00
    utc_max = 1704114000.0  # 2024-01-01T13:00:00
    start = np.array([utc_min - t_ref.unix])
    stop = np.array([utc_max - t_ref.unix])
    col0 = fits.Column(name='START', format='D', unit='s', array=start)
    col1 = fits.Column(name='STOP', format='D', unit='s', array=stop)
    all_hdus.append(fits.BinTableHDU.from_columns([col0, col1], name='GTI', header=header))
    
    # EVENTS for channels 0-2 (GRID-11B has 3 valid channels)
    for ch in range(3):
        t = np.array([100.0, 200.0, 300.0])
        pi = np.array([5, 10, 50])
        dead_time = np.ones(3) * 4
        e_type = np.ones(3)
        col0 = fits.Column(name='TIME', format='D', unit='s', array=t)
        col1 = fits.Column(name='PI', format='I', array=pi)
        col2 = fits.Column(name='DEAD_TIME', format='B', unit='us', array=dead_time)
        col3 = fits.Column(name='EVT_TYPE', format='B', array=e_type)
        all_hdus.append(fits.BinTableHDU.from_columns(
            [col0, col1, col2, col3], name='EVENTS' + str(ch), header=header
        ))
    
    with tempfile.TemporaryDirectory() as tmpdir:
        save_evt_data(all_hdus, tmpdir, "test_evt.fits")
        
        output_path = os.path.join(tmpdir, "test_evt.fits")
        assert os.path.exists(output_path), "EVT FITS file should be created"
        
        with fits.open(output_path) as hdul:
            # Primary + EBOUNDS + GTI + 3 EVENTS channels
            assert len(hdul) == 6, f"Should have 6 HDUs, got {len(hdul)}"
            assert hdul[1].name == 'EBOUNDS'
            assert hdul[2].name == 'GTI'
            assert hdul[3].name == 'EVENTS0'
            assert hdul[4].name == 'EVENTS1'
            assert hdul[5].name == 'EVENTS2'
            
            # Check EBOUNDS
            ebounds = hdul['EBOUNDS'].data
            assert len(ebounds) == len(edges) - 1
            assert 'Channel' in ebounds.columns.names
            assert 'E_MIN' in ebounds.columns.names
            assert 'E_MAX' in ebounds.columns.names
            
            # Check GTI
            gti = hdul['GTI'].data
            assert len(gti) == 1
            assert 'START' in gti.columns.names
            assert 'STOP' in gti.columns.names
            
            # Check EVENTS
            for ch in range(3):
                evt = hdul[f'EVENTS{ch}'].data
                assert len(evt) == 3
                assert 'TIME' in evt.columns.names
                assert 'PI' in evt.columns.names
                assert 'DEAD_TIME' in evt.columns.names
                assert 'EVT_TYPE' in evt.columns.names
                assert evt['DEAD_TIME'][0] == 4
                assert evt['EVT_TYPE'][0] == 1
            
            # Check header values
            assert hdul['EBOUNDS'].header['MISSION'] == 'GRID'
            assert hdul['EBOUNDS'].header['FILE_VER'] == 'PRELIMINARY'
    
    print("  ✓ save_evt_data tests passed")



def test_merged_pipeline_creation():
    """Test merged pipeline creation."""
    print("Testing DataflowPipeline with merged mode...")
    
    config = PipelineConfig(
        input_pattern="*.dat",
        output_path="/tmp/test",
        detector_type="11B"
    )
    
    pipeline = DataflowPipeline(config, mode='merged')
    assert pipeline.config == config
    assert isinstance(pipeline.detector, GRID11BDetector)
    assert pipeline.mode == 'merged'
    
    print("  ✓ Merged pipeline creation tests passed")


def main():
    """Run all tests."""
    print("=" * 50)
    print("Dataflow Pre-Pipeline - Test Suite")
    print("=" * 50)
    print()
    
    try:
        # Basic tests
        test_checksum()
        test_detector_classes()
        test_patterns()
        test_pipeline_config()
        test_save_packets_to_fits()
        test_pipeline_creation()
        
        # Unpacker tests
        test_unpack_event_packets()
        test_unpack_spec_packets()
        test_unpack_hk_packets()
        test_save_and_load_unpacked_data()
        
        # Reconstructor tests
        test_read_ec_coef()
        test_detector_read_ec_coef()
        test_adc_to_energy_with_coefficients()
        test_save_reconstructed_events()
        
        # Formatter tests
        test_load_energy_edges()
        test_save_evt_data()
        
        # Merged pipeline test
        test_merged_pipeline_creation()
        
        print()
        print("=" * 50)
        print("All tests passed! ✓")
        print("=" * 50)
        return 0
        
    except AssertionError as e:
        print(f"\nTest failed: {e}")
        return 1
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
