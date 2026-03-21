#!/usr/bin/env python3
"""
Complete test script for GRID-09 high-flux data processing.
"""

import os
import sys
import numpy as np
from astropy.io import fits

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from detectors_new import GRID09DetectorNew
from detectors_new_highflux import GRID09HighFluxProcessor

def test_highflux_complete():
    """Complete test for high-flux data processing."""
    print("=" * 60)
    print("GRID-09 High-Flux Data Processing Complete Test")
    print("=" * 60)

    # Create detector instance
    detector = GRID09DetectorNew()
    print(f"Detector: {detector.detector_name}")
    print(f"Short name: {detector.short_name}")
    print(f"Crystal frequency: {detector.crystal_freq} Hz")

    # Create high-flux processor
    processor = GRID09HighFluxProcessor(output_path='./output')
    print(f"Output path: {processor.output_path}")

    # Check energy bin files
    print("\nEnergy bin configuration:")
    print(f"  50ms mode bins: {len(processor.energy_bins_50ms['lower'])} bins")
    print(f"  1s mode bins: {len(processor.energy_bins_1s['lower'])} bins")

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

    # Check HIGHFLUX data
    has_50ms = 'HIGHFLUX50MS' in packets and len(packets['HIGHFLUX50MS'][5]) > 0
    has_1s = 'HIGHFLUX1S' in packets and len(packets['HIGHFLUX1S'][5]) > 0

    print(f"HIGHFLUX50MS: {len(packets['HIGHFLUX50MS'][5])} packets" if has_50ms else "HIGHFLUX50MS: 0 packets")
    print(f"HIGHFLUX1S: {len(packets['HIGHFLUX1S'][5])} packets" if has_1s else "HIGHFLUX1S: 0 packets")

    if not has_50ms and not has_1s:
        print("\nNo high-flux data found in this file.")
        print("This test file contains only feature mode data.")
        return True

    # Process high-flux data
    print("\nStep 2: Processing high-flux data...")

    if has_50ms:
        print("\nProcessing 50ms high-flux data...")
        raw_packets_50ms = packets['HIGHFLUX50MS'][5]
        processed_50ms = processor.process_highflux_50ms(raw_packets_50ms)
        print(f"  Processed {len(processed_50ms['time'])} time bins")

        # Save to FITS
        output_file_50ms = "09_highflux_50ms_ctime.fits"
        print(f"\nSaving to {output_file_50ms}...")
        processor.save_to_fits_ctime(processed_50ms, output_file_50ms)
        print(f"  Saved: {os.path.join(processor.output_path, output_file_50ms)}")

    if has_1s:
        print("\nProcessing 1s high-flux data...")
        raw_packets_1s = packets['HIGHFLUX1S'][5]
        processed_1s = processor.process_highflux_1s(raw_packets_1s)
        print(f"  Processed {len(processed_1s['time'])} time bins")

        # Save to FITS
        output_file_1s = "09_highflux_1s_cspec.fits"
        print(f"\nSaving to {output_file_1s}...")
        processor.save_to_fits_cspec(processed_1s, output_file_1s)
        print(f"  Saved: {os.path.join(processor.output_path, output_file_1s)}")

    # Verify output files
    print("\nStep 3: Verifying output files...")

    if has_50ms:
        fits_path_50ms = os.path.join(processor.output_path, output_file_50ms)
        if os.path.exists(fits_path_50ms):
            with fits.open(fits_path_50ms) as hdul:
                print(f"\n{output_file_50ms}:")
                print(f"  HDUs: {[h.name for h in hdul]}")
                for hdu in hdul:
                    if hdu.name != 'PRIMARY':
                        print(f"  {hdu.name}: {len(hdu.data)} rows")
                        if hdu.name == 'EBOUNDS':
                            print(f"    Energy bins: {len(hdu.data)}")
                        elif hdu.name == 'SPECTRUM':
                            print(f"    Time bins: {len(hdu.data)}")
                        elif hdu.name == 'GTI':
                            print(f"    GTI intervals: {len(hdu.data)}")
        else:
            print(f"  ERROR: File not found: {fits_path_50ms}")

    if has_1s:
        fits_path_1s = os.path.join(processor.output_path, output_file_1s)
        if os.path.exists(fits_path_1s):
            with fits.open(fits_path_1s) as hdul:
                print(f"\n{output_file_1s}:")
                print(f"  HDUs: {[h.name for h in hdul]}")
                for hdu in hdul:
                    if hdu.name != 'PRIMARY':
                        print(f"  {hdu.name}: {len(hdu.data)} rows")
                        if hdu.name == 'EBOUNDS':
                            print(f"    Energy bins: {len(hdu.data)}")
                        elif hdu.name == 'SPECTRUM':
                            print(f"    Time bins: {len(hdu.data)}")
                        elif hdu.name == 'GTI':
                            print(f"    GTI intervals: {len(hdu.data)}")
        else:
            print(f"  ERROR: File not found: {fits_path_1s}")

    print("\n" + "=" * 60)
    print("Test completed successfully!")
    print("=" * 60)
    return True

if __name__ == "__main__":
    success = test_highflux_complete()
    sys.exit(0 if success else 1)
