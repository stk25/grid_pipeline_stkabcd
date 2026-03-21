#!/usr/bin/env python3
"""
Mock test script for GRID-09 high-flux data processing.
"""

import os
import sys
import numpy as np
from astropy.io import fits

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from detectors_new_highflux import GRID09HighFluxProcessor

def create_mock_50ms_packet(channel=0, usc=0, utc=0, pps=0, validbin=60):
    """Create a mock 50ms high-flux packet.

    Packet structure:
    - Header: channel (1B), usc (8B), utc (4B), pps (8B)
    - Data: 60 time bins, each with 8 energy bins (1B each)
    - Footer: validbin (1B), CRC16 (2B)
    """
    packet = bytearray(507)

    # Header
    packet[3] = channel
    packet[4:12] = usc.to_bytes(8, byteorder='big')
    packet[12:16] = utc.to_bytes(4, byteorder='big')
    packet[16:24] = pps.to_bytes(8, byteorder='big')

    # Data: 60 time bins x 8 energy bins = 480 bytes
    # Fill with random counts (0-255)
    np.random.seed(42)
    counts = np.random.randint(0, 256, size=(60, 8), dtype=np.uint8)
    packet[24:504] = counts.tobytes()

    # Footer
    packet[504] = validbin
    # CRC16 (mock value)
    packet[505:507] = b'\x00\x00'

    return bytes(packet)

def create_mock_1s_packet(channel=0, validbin=5):
    """Create a mock 1s high-flux packet.

    Packet structure:
    - Header: channel (1B)
    - 5 time bins, each with:
      - Header: usc (8B), utc (4B), pps (8B)
      - Data: 80 energy bins (1B each)
    - Footer: validbin (1B), CRC16 (2B)
    """
    packet = bytearray(507)

    # Header
    packet[3] = channel

    # 5 time bins
    np.random.seed(42)
    for i in range(5):
        offset = 24 + i * 100

        # Time bin header
        usc = i * 1000000
        utc = 1728519282 + i
        pps = i

        packet[offset:offset+8] = usc.to_bytes(8, byteorder='big')
        packet[offset+8:offset+12] = utc.to_bytes(4, byteorder='big')
        packet[offset+12:offset+20] = pps.to_bytes(8, byteorder='big')

        # Energy bins (80 bytes)
        counts = np.random.randint(0, 256, size=80, dtype=np.uint8)
        packet[offset+20:offset+100] = counts.tobytes()

    # Footer
    packet[504] = validbin
    # CRC16 (mock value)
    packet[505:507] = b'\x00\x00'

    return bytes(packet)

def test_highflux_mock():
    """Mock test for high-flux data processing."""
    print("=" * 60)
    print("GRID-09 High-Flux Data Processing Mock Test")
    print("=" * 60)

    # Create high-flux processor
    processor = GRID09HighFluxProcessor(output_path='./output')
    print(f"Output path: {processor.output_path}")
    print(f"Crystal frequency: {processor.crystal_freq} Hz")

    # Check energy bin files
    print("\nEnergy bin configuration:")
    print(f"  50ms mode bins: {len(processor.energy_bins_50ms['lower'])} bins")
    print(f"  1s mode bins: {len(processor.energy_bins_1s['lower'])} bins")

    # Print first few energy bins
    print("\n  50ms mode energy bins (keV):")
    for i in range(min(3, len(processor.energy_bins_50ms['lower']))):
        print(f"    Bin {i}: [{processor.energy_bins_50ms['lower'][i]:.2f}, "
              f"{processor.energy_bins_50ms['upper'][i]:.2f}]")

    print("\n  1s mode energy bins (keV):")
    for i in range(min(3, len(processor.energy_bins_1s['lower']))):
        print(f"    Bin {i}: [{processor.energy_bins_1s['lower'][i]:.2f}, "
              f"{processor.energy_bins_1s['upper'][i]:.2f}]")

    # Create mock packets
    print("\nStep 1: Creating mock high-flux packets...")

    # Create 5 mock 50ms packets
    mock_packets_50ms = []
    for i in range(5):
        packet = create_mock_50ms_packet(
            channel=i % 4,
            usc=i * 1000000,
            utc=1728519282 + i,
            pps=i,
            validbin=60
        )
        mock_packets_50ms.append(packet)
    print(f"  Created {len(mock_packets_50ms)} 50ms packets")

    # Create 3 mock 1s packets
    mock_packets_1s = []
    for i in range(3):
        packet = create_mock_1s_packet(
            channel=i % 4,
            validbin=5
        )
        mock_packets_1s.append(packet)
    print(f"  Created {len(mock_packets_1s)} 1s packets")

    # Process 50ms high-flux data
    print("\nStep 2: Processing 50ms high-flux data...")
    processed_50ms = processor.process_highflux_50ms(mock_packets_50ms)
    print(f"  Processed {len(processed_50ms['time'])} time bins")
    print(f"  Channels: {np.unique(processed_50ms['channel'])}")
    print(f"  Time range: [{processed_50ms['time'][0]:.2f}, "
          f"{processed_50ms['time'][-1]:.2f}] seconds")

    # Save to FITS
    output_file_50ms = "09_highflux_50ms_ctime.fits"
    print(f"\nSaving to {output_file_50ms}...")
    processor.save_to_fits_ctime(processed_50ms, output_file_50ms)
    print(f"  Saved: {os.path.join(processor.output_path, output_file_50ms)}")

    # Process 1s high-flux data
    print("\nStep 3: Processing 1s high-flux data...")
    processed_1s = processor.process_highflux_1s(mock_packets_1s)
    print(f"  Processed {len(processed_1s['time'])} time bins")
    print(f"  Channels: {np.unique(processed_1s['channel'])}")
    print(f"  Time range: [{processed_1s['time'][0]:.2f}, "
          f"{processed_1s['time'][-1]:.2f}] seconds")

    # Save to FITS
    output_file_1s = "09_highflux_1s_cspec.fits"
    print(f"\nSaving to {output_file_1s}...")
    processor.save_to_fits_cspec(processed_1s, output_file_1s)
    print(f"  Saved: {os.path.join(processor.output_path, output_file_1s)}")

    # Verify output files
    print("\nStep 4: Verifying output files...")

    # Verify 50ms file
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
                        print(f"    First bin: [{hdu.data['E_MIN'][0]:.2f}, "
                              f"{hdu.data['E_MAX'][0]:.2f}] keV")
                    elif hdu.name == 'SPECTRUM':
                        print(f"    Time bins: {len(hdu.data)}")
                        print(f"    First time: {hdu.data['TIME'][0]:.2f} s")
                        print(f"    First channel: {hdu.data['CHANNEL'][0]}")
                        # Print first few counts
                        print(f"    First spectrum counts: ", end="")
                        for i in range(8):
                            print(f"{hdu.data[f'COUNTS_{i}'][0]} ", end="")
                        print()
                    elif hdu.name == 'GTI':
                        print(f"    GTI intervals: {len(hdu.data)}")
                        print(f"    Start: {hdu.data['START'][0]:.2f} s")
                        print(f"    Stop: {hdu.data['STOP'][0]:.2f} s")
    else:
        print(f"  ERROR: File not found: {fits_path_50ms}")

    # Verify 1s file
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
                        print(f"    First bin: [{hdu.data['E_MIN'][0]:.2f}, "
                              f"{hdu.data['E_MAX'][0]:.2f}] keV")
                    elif hdu.name == 'SPECTRUM':
                        print(f"    Time bins: {len(hdu.data)}")
                        print(f"    First time: {hdu.data['TIME'][0]:.2f} s")
                        print(f"    First channel: {hdu.data['CHANNEL'][0]}")
                        # Print first few counts
                        print(f"    First spectrum counts (first 10): ", end="")
                        for i in range(10):
                            print(f"{hdu.data[f'COUNTS_{i}'][0]} ", end="")
                        print()
                    elif hdu.name == 'GTI':
                        print(f"    GTI intervals: {len(hdu.data)}")
                        print(f"    Start: {hdu.data['START'][0]:.2f} s")
                        print(f"    Stop: {hdu.data['STOP'][0]:.2f} s")
    else:
        print(f"  ERROR: File not found: {fits_path_1s}")

    print("\n" + "=" * 60)
    print("Mock test completed successfully!")
    print("=" * 60)
    return True

if __name__ == "__main__":
    success = test_highflux_mock()
    sys.exit(0 if success else 1)
