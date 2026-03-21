#!/usr/bin/env python3
"""
Test script for GRID-09 high-flux data processing.
"""

import os
import sys

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from detectors_new_highflux import GRID09HighFluxProcessor

def test_highflux():
    """Test high-flux data processing."""
    print("=" * 60)
    print("GRID-09 High-Flux Data Processing Test")
    print("=" * 60)

    # Create processor instance
    processor = GRID09HighFluxProcessor(output_path='./output')
    print(f"Output path: {processor.output_path}")
    print(f"Crystal frequency: {processor.crystal_freq} Hz")

    # Check energy bin files
    print("\nEnergy bin configuration:")
    print(f"  50ms mode bins: {len(processor.energy_bins_50ms['lower'])} bins")
    print(f"  1s mode bins: {len(processor.energy_bins_1s['lower'])} bins")

    # Note: This test script assumes you have high-flux data packets
    # The actual data would come from detector.extract_packets()
    print("\nNote: This test verifies the high-flux processor setup.")
    print("      Actual high-flux data processing would use:")
    print("      - detector.extract_packets() to get raw packets")
    print("      - processor.process_highflux_50ms() or process_highflux_1s()")
    print("      - processor.save_to_fits_ctime() or save_to_fits_cspec()")

    print("\n" + "=" * 60)
    print("Test completed successfully!")
    print("=" * 60)
    return True

if __name__ == "__main__":
    success = test_highflux()
    sys.exit(0 if success else 1)
