# Dataflow Pre-Pipeline Example

This example demonstrates how to use the GRID Pipeline **dataflow Python frontend API** to implement the pre-pipeline processing. The example includes packet extraction (Part 1), data unpacking (Part 2), event reconstruction (Part 3), and file formatting (Part 4).

## Overview

The pipeline processes raw GRID detector data files through multiple stages. This replicates the functionality of:
- Part 1: `grid_pre_pipline/src/packet_extractor.py`
- Part 2: `grid_pre_pipline/src/data_unpacker.py`
- Part 3: `grid_pre_pipline/src/event_reconstructor.py`
- Part 4: `grid_pre_pipline/src/file_formatter.py`
- Detector logic: `grid_pre_pipline/src/detectors/detector_grid_11b.py`

### Pipeline Architecture

#### Part 1: Packet Extraction

```
Raw .dat files
      │
      ▼
┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
│   ProcessNode    │     │   ProcessNode    │     │   ProcessNode    │
│ (lvds_unpacker)  │ ──► │  (app_unpacker)  │ ──► │ (tte_classifier) │
└──────────────────┘     └──────────────────┘     └──────────────────┘
                                                            │
          ┌─────────────────────────────────────────────────┘
          ▼
┌──────────────────┐     ┌──────────────────┐
│   ProcessNode    │     │   ProcessNode    │
│(spec_classifier) │ ──► │   (hk_handler)   │
└──────────────────┘     └──────────────────┘
                                 │
                                 ▼
                         Packet FITS files
```

#### Part 2: Data Unpacker

```
Packet FITS files
      │
      ▼
┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
│   ProcessNode    │     │   ProcessNode    │     │   ProcessNode    │
│ (packet_reader)  │ ──► │(event_unpacker)  │ ──► │ (spec_unpacker)  │
└──────────────────┘     └──────────────────┘     └──────────────────┘
                                                            │
          ┌─────────────────────────────────────────────────┘
          ▼
┌──────────────────┐
│   ProcessNode    │
│  (hk_unpacker)   │
└──────────────────┘
          │
          ▼
Unpacked data FITS files
```

#### Part 3: Event Reconstructor

```
Unpacked data FITS files
      │
      ▼
┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
│   ProcessNode    │     │   ProcessNode    │     │   ProcessNode    │
│ (ec_coef_loader) │ ──► │  (utc_refiner)   │ ──► │(adc_calibrator)  │
└──────────────────┘     └──────────────────┘     └──────────────────┘
                                                            │
          ┌─────────────────────────────────────────────────┘
          ▼
┌──────────────────┐     ┌──────────────────┐
│   ProcessNode    │     │   ProcessNode    │
│(energy_converter)│ ──► │ (event_writer)   │
└──────────────────┘     └──────────────────┘
                                │
                                ▼
                    Reconstructed event FITS files
```

#### Part 4: File Formatter

```
Reconstructed event FITS files
      │
      ▼
┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
│   ProcessNode    │     │   ProcessNode    │     │   ProcessNode    │
│   (evt_reader)   │ ──► │(metadata_builder)│ ──► │(ebounds_builder) │
└──────────────────┘     └──────────────────┘     └──────────────────┘
                                                            │
          ┌─────────────────────────────────────────────────┘
          ▼
┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
│   ProcessNode    │     │   ProcessNode    │     │   ProcessNode    │
│  (gti_builder)   │ ──► │(events_formatter)│ ──► │   (evt_writer)   │
└──────────────────┘     └──────────────────┘     └──────────────────┘
                                                          │
                                                          ▼
                                                    EVT FITS files
```

#### Merged Workflow

The `merged` mode combines all four stages into a single dataflow workflow.
Bridge nodes connect the stages by passing file paths from each stage's
saver node to the next stage's reader node. This is a preparatory step for
future I/O optimizations that will pass data directly in memory.

```
Raw .dat files
      │
      ▼
 [Stage 1: Packet Extraction nodes]
      │
      ▼
 packet_saver ──► bridge_extract_to_unpack
      │
      ▼
 [Stage 2: Data Unpacker nodes]
      │
      ▼
 unpacked_data_saver ──► bridge_unpack_to_reconstruct
      │
      ▼
 [Stage 3: Event Reconstructor nodes]
      │
      ▼
 event_saver ──► bridge_reconstruct_to_format
      │
      ▼
 [Stage 4: File Formatter nodes]
      │
      ▼
 EVT FITS files
```

### Processing Nodes

**Part 1 - Packet Extraction:**
1. **lvds_unpacker**: Unpacks and validates LVDS layer packets
2. **app_unpacker**: Unpacks and validates application layer packets
3. **tte_classifier**: Classifies TTE (time-tagged event) frames
4. **spec_classifier**: Classifies SPEC (spectrum mode) frames
5. **hk_handler**: Processes HK (housekeeping) frames and saves to FITS

**Part 2 - Data Unpacker:**
1. **packet_reader**: Reads packet data from FITS files
2. **event_unpacker**: Unpacks EVENTS packets into structured data (UTC, timestamps, channel, ADC values)
3. **spec_unpacker**: Unpacks SPECTRA packets into structured data (UTC, timestamps, channel, long/short spectra)
4. **hk_unpacker**: Unpacks HOUSEKEEPING packets (temperatures, voltages, currents, star tracker, location) and saves to FITS

**Part 3 - Event Reconstructor:**
1. **ec_coef_loader**: Loads energy calibration coefficients from JSON files and reads unpacked event data from FITS
2. **utc_refiner**: Refines UTC timestamps by adding `TIMESTAMP_OFFSET / crystal_frequency` for sub-second accuracy
3. **adc_calibrator**: Calibrates raw ADC values per detector channel
4. **energy_converter**: Converts calibrated ADC values to energy (keV) using two-segment quadratic polynomials
5. **event_writer**: Groups events by channel (0-3) and saves per-channel reconstructed data to FITS

**Part 4 - File Formatter:**
1. **evt_reader**: Reads per-channel UTC and ENERGY from reconstructed event FITS files
2. **metadata_builder**: Builds standard FITS header with mission metadata and computes overall time range
3. **ebounds_builder**: Creates EBOUNDS extension with energy bin edges from calibration data
4. **gti_builder**: Creates GTI (Good Time Interval) extension with start/stop times relative to mission epoch
5. **events_formatter**: Formats per-channel events with PI (pulse invariant) binning, dead time, and event type classification
6. **evt_writer**: Assembles all HDU extensions and writes the final EVT FITS file

## Files

| File | Description |
|------|-------------|
| `pipeline.py` | Main pipeline script with extraction, unpacking, and reconstruction |
| `detectors.py` | Detector classes, packet unpacking, and energy calibration functions |
| `__init__.py` | Package initialization |
| `README.md` | This documentation |
| `test_example.py` | Unit tests |

## Dependencies

- Python 3.8+
- NumPy
- Astropy (for FITS file handling)
- Numba (for JIT-compiled CRC functions)
- grid_pipeline (C++ extension with Python bindings)

Install dependencies:
```bash
pip install numpy astropy numba
```

Install grid_pipeline:
```bash
# From repository root
pip install .
```

## Usage

Run the merged pipeline to process raw `.dat` files through all four stages
(packet extraction, data unpacking, event reconstruction, file formatting)
in a single unified dataflow workflow:

```bash
cd examples/dataflow_prepipeline

# Process all .dat files in current directory
python pipeline.py --input "*.dat" --output "./output"

# Process files from a specific directory
python pipeline.py \
    --input "/data/GRID/11B/*.dat" \
    --output "./output" \
    --detector "11B"
```

The merged workflow chains all nodes from all stages into one graph,
connected by bridge nodes that pass file paths between stages. This serves
as a foundation for future I/O optimizations that will pass data directly
in memory between stages.

### 14B Quicklook Visualization

Use the quicklook helper to perform visual QA for 14B outputs. It scans
`unpacked_data/*.fits` and generates:

- Housekeeping trends: temperature, bias voltage, leakage current.
- Timing diagnostics: hough-like fit, inlier/outlier scatter, residual plots.
- Spectrum checks: long-spectrum shape, time trend, long-vs-short totals.

Run:

```bash
python quicklook_14b.py --output-root "./output" --save-dir "./output/quicklook_14b"
```

Output files include `report.html`, `summary.txt`, and PNG figures.

**Output files:**
- `{short_name}_pac_*.fits` — Extracted packets (output directory)
- `unpacked_data/{short_name}_unp_*.fits` — Unpacked structured data
- `events/{short_name}_tte_*_preliminary.fits` — Reconstructed events
- `evt_files/ground_test_evt_*.fits` — Final EVT FITS files

### Command Line Options

| Option | Short | Description | Default |
|--------|-------|-------------|---------|
| `--input` | `-i` | Input file pattern (glob) | `*.dat` |
| `--output` | `-o` | Output directory | `./output` |
| `--detector` | `-d` | Detector type | `11B` |
| `--log` | | Path to processed files log | `<output>/log/processed_*.log` |

### Programmatic Usage

```python
from pipeline import DataflowPipeline, PipelineConfig

config = PipelineConfig(
    input_pattern="/data/GRID/11B/*.dat",
    output_path="./output",
    detector_type="11B"
)

# Run all stages in a single merged workflow
pipeline = DataflowPipeline(config)
pipeline.run()
```

### Using detector classes directly

```python
from detectors import GRID11BDetector
from pipeline import load_packets_from_fits

# Create detector instance
detector = GRID11BDetector()

# Load packet data from FITS
packets_info = load_packets_from_fits("./output/11B_pac_data.fits")

# Unpack EVENTS packets
if 'EVENTS' in packets_info:
    raw_packets = packets_info['EVENTS'][2]
    unpacked_events = detector.unpack_packets('EVENTS', raw_packets)
    print(unpacked_events.keys())  # UTC, TIMESTAMP_REF, TIMESTAMP_OFFSET, CHANNEL, ADC_VALUE

# Unpack SPECTRA packets
if 'SPECTRA' in packets_info:
    raw_packets = packets_info['SPECTRA'][2]
    unpacked_spectra = detector.unpack_packets('SPECTRA', raw_packets)
    print(unpacked_spectra.keys())  # UTC, TIMESTAMP_REF, TIMESTAMP_OFFSET, CHANNEL, LONG_SPECTRA, SHORT_SPECTRA

# Unpack HOUSEKEEPING packets
if 'HOUSEKEEPING' in packets_info:
    raw_packets = packets_info['HOUSEKEEPING'][2]
    unpacked_hk = detector.unpack_packets('HOUSEKEEPING', raw_packets)
    print(unpacked_hk.keys())  # UTC, SIPM_TEMP*, VMON*, IMON*, SCTR_*, LONGITUDE, LATITUDE
```

## Output Format

### Part 1: Packet Extraction Output

Each input `.dat` file produces a packet FITS file:
```
{short_name}_pac_{original_filename}.fits
```

For example: `11B_pac_JL1PT02A03_20240101.fits`

**FITS Structure (Packets):**

| HDU | Name | Columns |
|-----|------|---------|
| 0 | PRIMARY | Empty (no data) |
| 1 | EVENTS | UTC (J), TIMESTAMP (K), PACKET (528B) |
| 2 | SPECTRA | UTC (J), TIMESTAMP (K), PACKET (528B) |
| 3 | HOUSEKEEPING | UTC (J), TIMESTAMP (K), PACKET (187B) |

### Part 2: Data Unpacker Output

Each packet FITS file produces an unpacked data FITS file:
```
unpacked_data/{short_name}_unp_{original_filename}.fits
```

For example: `unpacked_data/11B_unp_JL1PT02A03_20240101.fits`

**FITS Structure (Unpacked Data):**

**EVENTS Extension:**

| Column | Format | Unit | Description |
|--------|--------|------|-------------|
| UTC | J (int32) | s | Unix timestamp |
| TIMESTAMP_REF | K (int64) | | Reference timestamp |
| TIMESTAMP_OFFSET | J (int32) | | Timestamp offset |
| CHANNEL | I (int32) | | Detector channel (0-3) |
| ADC_VALUE | I (int32) | | ADC value (adc_max - adc_base) |

**SPECTRA Extension:**

| Column | Format | Unit | Description |
|--------|--------|------|-------------|
| UTC | J (int32) | s | Unix timestamp |
| TIMESTAMP_REF | K (int64) | | Reference timestamp |
| TIMESTAMP_OFFSET | J (int32) | | Timestamp offset |
| CHANNEL | I (int32) | | Detector channel (0-3) |
| LONG_SPECTRA | 82I (int32 array) | | Long spectrum (82 channels) |
| SHORT_SPECTRA | 160I (int32 array) | | Short spectra (20×8 reshaped to 160) |

**HOUSEKEEPING Extension:**

| Column | Format | Unit | Description |
|--------|--------|------|-------------|
| UTC | J (int32) | s | Unix timestamp |
| SIPM_TEMP0-3 | I (int32) | 0.01K | SiPM temperatures (value/100 = Kelvin) |
| VMON0-3 | I (int32) | mV | Voltage monitors |
| IMON0-3 | I (int32) | μA | Current monitors |
| SCTR_1_Q1-Q4 | J (int32) | | Star tracker 1 quaternion |
| SCTR_2_Q1-Q4 | J (int32) | | Star tracker 2 quaternion |
| LONGITUDE | I (int32) | degree | Sub-satellite longitude (×0.01) |
| LATITUDE | I (int32) | degree | Sub-satellite latitude (×0.01) |

### Part 3: Event Reconstructor Output

Each unpacked data FITS file produces a reconstructed events FITS file:
```
events/{short_name}_tte_{time_range}_preliminary.fits
```

For example: `events/11B_tte_2401011200_2401011300_preliminary.fits`

**FITS Structure (Reconstructed Events):**

| HDU | Name | Columns |
|-----|------|---------|
| 0 | PRIMARY | Empty (no data) |
| 1 | EVENTS0 | UTC (D), ENERGY (D), ADC_VALUE (I), ADC_CALIBRATED (D) |
| 2 | EVENTS1 | UTC (D), ENERGY (D), ADC_VALUE (I), ADC_CALIBRATED (D) |
| 3 | EVENTS2 | UTC (D), ENERGY (D), ADC_VALUE (I), ADC_CALIBRATED (D) |
| 4 | EVENTS3 | UTC (D), ENERGY (D), ADC_VALUE (I), ADC_CALIBRATED (D) |

**Per-Channel Event Extensions (EVENTS0-3):**

| Column | Format | Unit | Description |
|--------|--------|------|-------------|
| UTC | D (float64) | s | Refined Unix timestamp (UTC + offset / crystal_freq) |
| ENERGY | D (float64) | keV | Calibrated energy from quadratic polynomial fit |
| ADC_VALUE | I (int16) | | Raw ADC value (adc_max - adc_base) |
| ADC_CALIBRATED | D (float64) | | Calibrated ADC value |

### Part 4: File Formatter Output

Each reconstructed events FITS file produces an EVT FITS file:
```
evt_files/ground_test_evt_{time_range}_preliminary.fits
```

For example: `evt_files/ground_test_evt_tte_2401011200_2401011300_preliminary.fits`

**FITS Structure (EVT):**

| HDU | Name | Columns |
|-----|------|---------|
| 0 | PRIMARY | Empty (no data) |
| 1 | EBOUNDS | Channel (I), E_MIN (D), E_MAX (D) |
| 2 | GTI | START (D), STOP (D) |
| 3 | EVENTS0 | TIME (D), PI (I), DEAD_TIME (B), EVT_TYPE (B) |
| 4 | EVENTS1 | TIME (D), PI (I), DEAD_TIME (B), EVT_TYPE (B) |
| 5 | EVENTS2 | TIME (D), PI (I), DEAD_TIME (B), EVT_TYPE (B) |

**EBOUNDS Extension:**

| Column | Format | Unit | Description |
|--------|--------|------|-------------|
| Channel | I (int16) | | Energy channel number (1-based) |
| E_MIN | D (float64) | keV | Lower energy edge of channel |
| E_MAX | D (float64) | keV | Upper energy edge of channel |

**GTI Extension:**

| Column | Format | Unit | Description |
|--------|--------|------|-------------|
| START | D (float64) | s | Start time relative to DATE_REF (2018-01-01) |
| STOP | D (float64) | s | Stop time relative to DATE_REF (2018-01-01) |

**Per-Channel EVT Extensions (EVENTS0-2):**

| Column | Format | Unit | Description |
|--------|--------|------|-------------|
| TIME | D (float64) | s | Event time relative to DATE_REF (2018-01-01) |
| PI | I (int16) | | Pulse Invariant channel (energy bin index from digitize) |
| DEAD_TIME | B (uint8) | μs | Dead time per event (4 μs) |
| EVT_TYPE | B (uint8) | | Event type: 0=below range, 1=normal, 2=above range |

**Standard FITS Header Keywords:**

| Keyword | Description |
|---------|-------------|
| DATE | File creation timestamp |
| FILE_VER | File version (`PRELIMINARY`) |
| MISSION | Mission name (`GRID`) |
| CUBESAT | Satellite name (`GRID-GROUND`) |
| DATE_OBS | Observation start time (ISO 8601) |
| DATE_END | Observation end time (ISO 8601) |
| DATE_REF | Reference epoch (`2018-01-01T00:00:00.000`) |

## Verification

To verify the unpacker output matches the original implementation:

1. Run both implementations on the same input files
2. Compare the output FITS files using `astropy.io.fits`:

```python
from astropy.io import fits
import numpy as np

# Load both outputs
original = fits.open('original_unpacked.fits')
dataflow = fits.open('dataflow_unpacked.fits')

# Compare each extension
for i in range(1, len(original)):
    orig_data = original[i].data
    new_data = dataflow[i].data
    
    for col_name in orig_data.columns.names:
        orig_col = orig_data[col_name]
        new_col = new_data[col_name]
        
        if np.array_equal(orig_col, new_col):
            print(f"{original[i].name}.{col_name}: ✓ Match")
        else:
            print(f"{original[i].name}.{col_name}: ✗ Mismatch")
            print(f"  Original shape: {orig_col.shape}, New shape: {new_col.shape}")
```

## Design Notes

### Modularity

The pipeline is split into separate ProcessNodes for each processing step:

**Data Unpacker** (Part 2):
- `event_unpacker`: Handles EVENTS packets independently
- `spec_unpacker`: Handles SPECTRA packets independently
- `hk_unpacker`: Handles HOUSEKEEPING packets independently

**Event Reconstructor** (Part 3):
- `ec_coef_loader`: Loads calibration coefficients and reads event data
- `utc_refiner`: Refines timestamps with sub-second accuracy
- `adc_calibrator`: Applies per-channel ADC calibration
- `energy_converter`: Converts ADC to energy using quadratic polynomials
- `event_writer`: Groups by channel and writes output

**File Formatter** (Part 4):
- `evt_reader`: Reads per-channel events from reconstructed FITS files
- `metadata_builder`: Builds standard FITS header and computes time range
- `ebounds_builder`: Creates energy bin boundary extension
- `gti_builder`: Creates good time interval extension
- `events_formatter`: Applies PI binning, dead time, and event type classification
- `evt_writer`: Assembles and writes final EVT FITS file

This design provides:
- **Reusability**: Each node can be used in different workflows
- **Testability**: Each node can be tested in isolation
- **Extensibility**: New processing steps can be added easily
- **Parallelization**: Independent steps could be executed in parallel (future enhancement)

### Data Flow

The pipeline uses a clean data flow pattern:
1. Each node receives a `DataBatch` containing file/data information
2. Each node adds its results to the batch and passes it forward
3. The final node saves the complete unpacked data

This allows intermediate results to be preserved and makes debugging easier.

### Error Handling

- Invalid packets (checksum errors, invalid UTC, etc.) are silently dropped during extraction
- Unpacking errors are caught and reported with file context
- The pipeline tracks processed files to avoid reprocessing on subsequent runs

## Related Documentation

- [Framework Overview](../../docs/02_Flowchart_and_Data_Processing.md)
- [Architecture Design](../../docs/04_New_Architecture_Design.md)
- [Original Implementation](../../grid_pre_pipline/readme/MD/框架说明.md)
- [Packet Extractor Reference](../../grid_pre_pipline/src/packet_extractor.py)
- [Data Unpacker Reference](../../grid_pre_pipline/src/data_unpacker.py)
- [Event Reconstructor Reference](../../grid_pre_pipline/src/event_reconstructor.py)
- [File Formatter Reference](../../grid_pre_pipline/src/file_formatter.py)

## Performance Optimizations

The following CPU-bound computational optimizations have been applied to reduce
per-node execution time. I/O operations (file reading/writing) are excluded.

### Measured Results

Performance measured on a representative run (same input file) across three rounds
of optimization plus I/O extraction refactoring:

| Stage | Node | Original (s) | Round 1 (s) | Round 2 (s) | Final (s) | Overall Speedup |
|-------|------|-------------|-------------|-------------|-----------|----------------|
| packet extract | tte_classifier | 10.1 | 8.0 | 7.6 | 7.7 | 1.3× |
| packet extract | hk_handler† | 21.3 | 17.2 | 20.2 | 2.2 | **9.7×** |
| data unpack | event_unpacker | 51.3 | 13.8 | 5.6 | 5.9 | **8.7×** |
| data unpack | spec_unpacker | 30.7 | 18.3 | 0.1 | 0.1 | **307×** |
| data unpack | hk_unpacker† | 112.0 | 43.6 | 20.8 | 1.3 | **86×** |
| event reconstruct | adc_calibrator | 23.0 | 0.2 | 0.2 | 0.2 | **115×** |
| event reconstruct | energy_converter | 63.5 | 1.2 | 1.3 | 1.2 | **53×** |
| event reconstruct | event_writer† | 137.9 | 47.4 | 33.4 | 1.4 | **98×** |
| file format | events_formatter | 17.5 | 2.7 | 2.8 | 2.9 | **6.0×** |
| **Total (CPU-bound)** | | **467.3** | **152.4** | **92.0** | **22.9** | **20.4×** |

> † These nodes were split into computation + I/O ProcessNodes. The "Final" timing
> reflects only the CPU-bound computation after I/O was extracted into separate nodes
> (`packet_saver`, `unpacked_data_saver`, `event_saver`).
>
> **Note**: I/O-dominated nodes (`file_reader` 9.5s, `packet_saver` 14.8s,
> `unpacked_data_saver` 39.7s, `event_data_reader` 0.7s, `event_saver` 43.0s,
> `evt_writer` 11.5s) are excluded from the CPU-bound totals. I/O optimizations
> are out of scope for this effort.

### Optimization Details

**Round 1: Vectorized computation**

1. **Vectorized packet unpacking** (`unpack_event_packets`, `unpack_spec_packets`, `unpack_hk_packets`):
   Replaced element-by-element `struct.unpack` loops with numpy array operations.
   All packets are stacked into a 2-D `uint8` array and fields are extracted using
   vectorized bit-shift and bitwise-OR operations, eliminating Python-level loops.

2. **Vectorized ADC calibration and energy conversion** (`calibrate_adc_vectorized`, `adc_to_energy_vectorized`):
   Added new vectorized methods to `GRID11BDetector` that process all events at once
   using numpy array operations. The scalar methods are preserved for backward compatibility.
   The energy conversion uses per-channel boolean masks and `np.where` for the two-segment
   quadratic polynomial selection.

3. **Vectorized event channel grouping** (`event_writer` node):
   Replaced the per-element channel-grouping loop with numpy boolean indexing
   (`channels == ch` mask), reducing O(N) Python iterations to O(K) numpy operations
   where K is the number of channels (4).

4. **Batched CRC-16 validation** (`find_and_classify_tte_frames`, `find_and_classify_spec_frames`, `find_and_handle_hk_frames`):
   The existing `crc16_xmodem_nd` function already supports 2-D array input.
   Frame data is now stacked into a single batch array and validated in one call,
   eliminating per-frame Python loop overhead and numba function call overhead.

**Round 2: Eliminate data conversion overhead**

5. **Eliminate `.tolist()` round-trip** (`unpack_event_packets`, `unpack_spec_packets`, `unpack_hk_packets`):
   Previously, vectorized numpy arrays were converted to Python lists via `.tolist()`,
   then immediately converted back to numpy arrays by `save_unpacked_data`. This O(N)
   round-trip with Python object creation was a major remaining bottleneck. Unpack
   functions now return numpy arrays directly, which downstream FITS writing accepts.

6. **Keep numpy arrays in channel grouping** (`event_writer` node):
   The per-channel event data (UTC, ENERGY, ADC_VALUE, ADC_CALIBRATED) is now kept as
   numpy array slices instead of converting to Python lists. This eliminates the
   `.tolist()` overhead on potentially millions of elements and makes `np.concatenate`
   for filename generation much faster.

7. **Vectorized packet array construction** (`save_packets_to_fits`):
   Replaced per-packet `np.frombuffer` + `np.array` stacking with a single
   `np.frombuffer(b''.join(packets)).reshape(-1, packet_length)` call, avoiding
   N temporary numpy array allocations.

**Round 3: Node refactoring and re-vectorized events_formatter**

8. **Vectorized PI binning and event-type classification** (`events_formatter` node):
   Replaced the per-element loop for PI clamping and event-type classification
   with boolean mask operations. Masks are computed from the original PI values
   before in-place modification, ensuring correctness.

9. **Separated I/O from computation** (pipeline node refactoring):
   Extracted file reading, packet saving, unpacked data saving, coefficient loading,
   event data reading, and event saving into dedicated ProcessNodes. This cleanly
   separates CPU-bound computation from disk I/O for better profiling and future
   parallelization.

## Testing

Run the unit tests:

```bash
cd examples/dataflow_prepipeline
python test_example.py
```

The test suite includes:
- Checksum function tests
- Detector class instantiation tests
- Regex pattern tests
- Pipeline configuration tests
- FITS file I/O tests
- Pipeline creation tests (merged workflow)
- Energy calibration coefficient reading tests
- ADC-to-energy conversion tests
- Reconstructed events FITS saving tests
- Energy bin edges loading tests
- EVT file saving tests
