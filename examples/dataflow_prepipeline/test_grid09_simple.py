#!/usr/bin/env python3
"""
Simple test script for GRID-09 feature mode data processing.
"""

import os
import sys
import numpy as np
from astropy.io import fits

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from detectors_new import GRID09DetectorNew

def test_feature_mode():
    """Test feature mode data processing."""
    print("=" * 60)
    print("GRID-09 Feature Mode Data Processing Test")
    print("=" * 60)

    # Create detector instance
    detector = GRID09DetectorNew()
    print(f"Detector: {detector.detector_name}")
    print(f"Short name: {detector.short_name}")
    print(f"Crystal frequency: {detector.crystal_freq} Hz")

    # Test data file path
    data_file = "/home/stk25/GridPipeline/grid-pipeline/examples/dataflow_prepipeline/__pycache__/onorbit_test2.dat"
    print(f"\nInput file: {data_file}")

    # Check if file exists
    if not os.path.exists(data_file):
        print(f"ERROR: File not found: {data_file}")
        return False

    # Extract packets
    print("\nStep 1: Extracting packets...")
    packets = detector.extract_packets(data_file)

    print(f"Found packet types: {list(packets.keys())}")

    # Check EVENTS data
    if 'EVENTS' in packets:
        events = packets['EVENTS']
        print(f"EVENTS: {len(events[2])} packets")
        if len(events[2]) > 0:
            print(f"  First packet UTC: {events[0][0]}")
            print(f"  First packet timestamp: {events[1][0]}")

    # Check HOUSEKEEPING data
    if 'HOUSEKEEPING' in packets:
        hk = packets['HOUSEKEEPING']
        print(f"HOUSEKEEPING: {len(hk[2])} packets")
        if len(hk[2]) > 0:
            print(f"  First packet UTC: {hk[0][0]}")

    # Check HIGHFLUX data
    if 'HIGHFLUX50MS' in packets:
        hf50 = packets['HIGHFLUX50MS']
        print(f"HIGHFLUX50MS: {len(hf50[5])} packets")

    if 'HIGHFLUX1S' in packets:
        hf1s = packets['HIGHFLUX1S']
        print(f"HIGHFLUX1S: {len(hf1s[5])} packets")

    # Unpack EVENTS data
    print("\nStep 2: Unpacking EVENTS data...")
    if 'EVENTS' in packets and len(packets['EVENTS'][2]) > 0:
        unpacked_events = detector.unpack_packets('EVENTS', packets['EVENTS'][2])
        print(f"Unpacked {len(unpacked_events['UTC'][2])} events")
        print(f"Fields: {list(unpacked_events.keys())}")

        # Print first few events
        n_events = min(5, len(unpacked_events['UTC'][2]))
        for i in range(n_events):
            print(f"  Event {i}: UTC={unpacked_events['UTC'][2][i]}, "
                  f"CHANNEL={unpacked_events['CHANNEL'][2][i]}, "
                  f"ADC={unpacked_events['ADC_VALUE'][2][i]}")

    # Unpack HOUSEKEEPING data
    print("\nStep 3: Unpacking HOUSEKEEPING data...")
    if 'HOUSEKEEPING' in packets and len(packets['HOUSEKEEPING'][2]) > 0:
        unpacked_hk = detector.unpack_packets('HOUSEKEEPING', packets['HOUSEKEEPING'][2])
        print(f"Unpacked {len(unpacked_hk['UTC'][2])} HK records")
        print(f"Fields: {list(unpacked_hk.keys())}")

        # Print first HK record
        if len(unpacked_hk['UTC'][2]) > 0:
            print(f"  First HK record:")
            print(f"    UTC: {unpacked_hk['UTC'][2][0]}")
            print(f"    SIPM_TEMP0: {unpacked_hk['SIPM_TEMP0'][2][0]}")
            print(f"    VMON0: {unpacked_hk['VMON0'][2][0]}")
            print(f"    IMON0: {unpacked_hk['IMON0'][2][0]}")

    # Save packets to FITS
    print("\nStep 4: Saving packets to FITS...")
    output_dir = "./output"
    os.makedirs(output_dir, exist_ok=True)

    from pipeline_new import save_packets_to_fits
    output_file = "09_pac_test.fits"
    save_packets_to_fits(packets, output_dir, output_file)
    print(f"Saved to: {os.path.join(output_dir, output_file)}")

    # Verify FITS file
    print("\nStep 5: Verifying FITS file...")
    fits_path = os.path.join(output_dir, output_file)
    with fits.open(fits_path) as hdul:
        print(f"FITS file has {len(hdul)} HDUs:")
        for hdu in hdul:
            print(f"  {hdu.name}: {len(hdu.data)} rows")
            if hdu.name == 'EVENTS' and len(hdu.data) > 0:
                print(f"    First UTC: {hdu.data['UTC'][0]}")
                print(f"    First TIMESTAMP: {hdu.data['TIMESTAMP'][0]}")

    print("\n" + "=" * 60)
    print("Test completed successfully!")
    print("=" * 60)
    return True

if __name__ == "__main__":
    success = test_feature_mode()
    sys.exit(0 if success else 1)
