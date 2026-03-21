#!/usr/bin/env python3
"""
Test script for GRID-09 feature mode data processing.
"""

import os
import sys

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from detectors_new import GRID09DetectorNew
from pipeline_new import PipelineConfig, DataflowPipelineNew

def test_feature_mode():
    """Test feature mode data processing."""
    print("=" * 60)
    print("GRID-09 Feature Mode Data Processing Test")
    print("=" * 60)

    # Create detector instance
    detector = GRID09DetectorNew()
    print(f"Detector: {detector.detector_name}")
    print(f"Short name: {detector.short_name}")

    # Test data file path
    data_file = "/home/stk25/GridPipeline/grid-pipeline/examples/dataflow_prepipeline/__pycache__/onorbit_test2.dat"
    print(f"
Input file: {data_file}")

    # Check if file exists
    if not os.path.exists(data_file):
        print(f"ERROR: File not found: {data_file}")
        return False

    # Extract packets
    print("
Step 1: Extracting packets...")
    packets = detector.extract_packets(data_file)

    print(f"  Found packet types: {list(packets.keys())}")

    # Check EVENTS data
    if 'EVENTS' in packets:
        events = packets['EVENTS']
        print(f"  EVENTS: {len(events[2])} packets")
        if len(events[2]) > 0:
            print(f"    First packet UTC: {events[0][0]}")
            print(f"    First packet timestamp: {events[1][0]}")

    # Check HOUSEKEEPING data
    if 'HOUSEKEEPING' in packets:
        hk = packets['HOUSEKEEPING']
        print(f"  HOUSEKEEPING: {len(hk[2])} packets")
        if len(hk[2]) > 0:
            print(f"    First packet UTC: {hk[0][0]}")

    # Check HIGHFLUX data
    if 'HIGHFLUX50MS' in packets:
        hf50 = packets['HIGHFLUX50MS']
        print(f"  HIGHFLUX50MS: {len(hf50[5])} packets")

    if 'HIGHFLUX1S' in packets:
        hf1s = packets['HIGHFLUX1S']
        print(f"  HIGHFLUX1S: {len(hf1s[5])} packets")

    # Unpack EVENTS data
    print("
Step 2: Unpacking EVENTS data...")
    if 'EVENTS' in packets and len(packets['EVENTS'][2]) > 0:
        unpacked_events = detector.unpack_packets('EVENTS', packets['EVENTS'][2])
        print(f"  Unpacked {len(unpacked_events['UTC'][2])} events")
        print(f"  Fields: {list(unpacked_events.keys())}")

        # Print first few events
        n_events = min(5, len(unpacked_events['UTC'][2]))
        for i in range(n_events):
            print(f"    Event {i}: UTC={unpacked_events['UTC'][2][i]}, "
                  f"CHANNEL={unpacked_events['CHANNEL'][2][i]}, "
                  f"ADC={unpacked_events['ADC_VALUE'][2][i]}")

    # Unpack HOUSEKEEPING data
    print("
Step 3: Unpacking HOUSEKEEPING data...")
    if 'HOUSEKEEPING' in packets and len(packets['HOUSEKEEPING'][2]) > 0:
        unpacked_hk = detector.unpack_packets('HOUSEKEEPING', packets['HOUSEKEEPING'][2])
        print(f"  Unpacked {len(unpacked_hk['UTC'][2])} HK records")
        print(f"  Fields: {list(unpacked_hk.keys())}")

        # Print first HK record
        if len(unpacked_hk['UTC'][2]) > 0:
            print(f"    First HK record:")
            print(f"      UTC: {unpacked_hk['UTC'][2][0]}")
            print(f"      SIPM_TEMP0: {unpacked_hk['SIPM_TEMP0'][2][0]}")
            print(f"      VMON0: {unpacked_hk['VMON0'][2][0]}")
            print(f"      IMON0: {unpacked_hk['IMON0'][2][0]}")

    # Unpack HIGHFLUX data
    print("
Step 4: Unpacking HIGHFLUX data...")
    if 'HIGHFLUX50MS' in packets and len(packets['HIGHFLUX50MS'][5]) > 0:
        unpacked_hf50 = detector.unpack_packets('HIGHFLUX50MS', packets['HIGHFLUX50MS'][5])
        print(f"  Unpacked {len(unpacked_hf50['UTC'][2])} 50ms high-flux records")

        # Print first few records
        n_records = min(3, len(unpacked_hf50['UTC'][2]))
        for i in range(n_records):
            print(f"    Record {i}: UTC={unpacked_hf50['UTC'][2][i]}, "
                  f"CHANNEL={unpacked_hf50['CHANNEL'][2][i]}, "
                  f"COUNT={unpacked_hf50['COUNT'][2][i]}")

    if 'HIGHFLUX1S' in packets and len(packets['HIGHFLUX1S'][5]) > 0:
        unpacked_hf1s = detector.unpack_packets('HIGHFLUX1S', packets['HIGHFLUX1S'][5])
        print(f"  Unpacked {len(unpacked_hf1s['UTC'][2])} 1s high-flux records")

        # Print first few records
        n_records = min(3, len(unpacked_hf1s['UTC'][2]))
        for i in range(n_records):
            print(f"    Record {i}: UTC={unpacked_hf1s['UTC'][2][i]}, "
                  f"CHANNEL={unpacked_hf1s['CHANNEL'][2][i]}, "
                  f"COUNT={unpacked_hf1s['COUNT'][2][i]}")

    print("
" + "=" * 60)
    print("Test completed successfully!")
    print("=" * 60)
    return True

if __name__ == "__main__":
    success = test_feature_mode()
    sys.exit(0 if success else 1)
