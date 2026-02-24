# Computation Patterns in the Dataflow Pre-Pipeline

This document summarizes the computation patterns found in the `dataflow_prepipeline` example project. It describes each processing node's role, visualizes the data flow, and abstracts the patterns into reusable categories.

---

## 1. Pipeline Overview

The pipeline processes raw GRID detector binary data (`.dat` files) through four sequential stages, ultimately producing standardized FITS event files. Each stage is composed of processing nodes connected in a linear dataflow graph.

| Stage | Purpose | Input | Output |
|-------|---------|-------|--------|
| 1. Packet Extraction | Parse raw binary data into validated packets | Raw `.dat` files | Packet FITS files |
| 2. Data Unpacker | Decode packets into structured scientific fields | Packet FITS files | Unpacked data FITS files |
| 3. Event Reconstructor | Calibrate and convert raw values to physical units | Unpacked data FITS files | Reconstructed event FITS files |
| 4. File Formatter | Format events into standard observatory output | Reconstructed event FITS files | EVT FITS files |

---

## 2. Pipeline Visualization

```mermaid
flowchart TD
    subgraph stage1["Stage 1: Packet Extraction"]
        direction TB
        FR["file_reader<br/><i>I/O · Read</i>"]
        LU["lvds_unpacker<br/><i>Filtering · Validation</i>"]
        AU["app_unpacker<br/><i>Filtering · Validation</i>"]
        TC["tte_classifier<br/><i>Classification</i>"]
        SC["spec_classifier<br/><i>Classification</i>"]
        HH["hk_handler<br/><i>Classification</i>"]
        PS["packet_saver<br/><i>I/O · Write</i>"]
        FR --> LU --> AU --> TC --> SC --> HH --> PS
    end

    subgraph bridge1[" "]
        B1["bridge_extract_to_unpack<br/><i>Path Routing</i>"]
    end

    subgraph stage2["Stage 2: Data Unpacker"]
        direction TB
        PR["packet_reader<br/><i>I/O · Read</i>"]
        EU["event_unpacker<br/><i>Stateless Transformation</i>"]
        SU["spec_unpacker<br/><i>Stateless Transformation</i>"]
        HU["hk_unpacker<br/><i>Stateless Transformation</i>"]
        UDS["unpacked_data_saver<br/><i>I/O · Write</i>"]
        PR --> EU --> SU --> HU --> UDS
    end

    subgraph bridge2[" "]
        B2["bridge_unpack_to_reconstruct<br/><i>Path Routing</i>"]
    end

    subgraph stage3["Stage 3: Event Reconstructor"]
        direction TB
        ECL["ec_coef_loader<br/><i>Configuration Loading</i>"]
        EDR["event_data_reader<br/><i>I/O · Read</i>"]
        UR["utc_refiner<br/><i>Element-wise Calibration</i>"]
        AC["adc_calibrator<br/><i>Element-wise Calibration</i>"]
        EC["energy_converter<br/><i>Element-wise Calibration</i>"]
        EW["event_writer<br/><i>Grouping · Partitioning</i>"]
        ES["event_saver<br/><i>I/O · Write</i>"]
        ECL --> EDR --> UR --> AC --> EC --> EW --> ES
    end

    subgraph bridge3[" "]
        B3["bridge_reconstruct_to_format<br/><i>Path Routing</i>"]
    end

    subgraph stage4["Stage 4: File Formatter"]
        direction TB
        EvR["evt_reader<br/><i>I/O · Read</i>"]
        MB["metadata_builder<br/><i>Aggregation</i>"]
        EB["ebounds_builder<br/><i>Lookup Table Construction</i>"]
        GB["gti_builder<br/><i>Aggregation</i>"]
        EF["events_formatter<br/><i>Element-wise Transformation</i>"]
        EvW["evt_writer<br/><i>I/O · Write</i>"]
        EvR --> MB --> EB --> GB --> EF --> EvW
    end

    RAW["Raw .dat files"] --> FR
    PS --> B1 --> PR
    UDS --> B2 --> ECL
    ES --> B3 --> EvR
    EvW --> EVT["EVT FITS files"]

    style stage1 fill:#e8f4fd,stroke:#4a90d9
    style stage2 fill:#fdf2e8,stroke:#d9944a
    style stage3 fill:#e8fde8,stroke:#4ad94a
    style stage4 fill:#fde8fd,stroke:#d94ad9
```

---

## 3. Node Descriptions

### Stage 1: Packet Extraction

| Node | Input | Output | Operation |
|------|-------|--------|-----------|
| **file_reader** | File path string | Raw binary data (`bytes`) | Reads the entire `.dat` file into memory. |
| **lvds_unpacker** | Raw binary data | Concatenated valid LVDS payload bytes | Scans binary stream with regex pattern matching to find LVDS frames; validates each frame via length check and checksum; extracts payload from valid frames. |
| **app_unpacker** | LVDS payload bytes | Dict with `hk` and `sci` byte streams | Scans for application-layer headers/tails; validates length, tail marker, and checksum; classifies frames into housekeeping (`hk`) or science (`sci`) streams. |
| **tte_classifier** | Science byte stream | Validated TTE event packets with UTC and timestamps | Matches TTE event frame patterns in the science stream; performs batched CRC-16 validation; filters by non-zero UTC; stores valid frames. |
| **spec_classifier** | Science byte stream | Validated spectrum packets with UTC and timestamps | Matches spectrum frame patterns in the science stream; performs batched CRC-16 validation; filters by non-zero UTC; stores valid frames. |
| **hk_handler** | Housekeeping byte stream | Validated housekeeping packets with UTC | Matches HK frame patterns; validates length and batched CRC-16; filters by non-zero UTC; stores valid frames. |
| **packet_saver** | Validated packets (all types) | FITS file on disk | Serializes validated packets to a FITS binary table file with UTC, TIMESTAMP, and PACKET columns per packet type. |

### Stage 2: Data Unpacker

| Node | Input | Output | Operation |
|------|-------|--------|-----------|
| **packet_reader** | FITS file path | Dict of raw packet arrays per type | Reads FITS file and loads packet byte arrays, UTCs, and timestamps. |
| **event_unpacker** | Raw EVENT packet bytes | Structured arrays (UTC, TIMESTAMP_REF, TIMESTAMP_OFFSET, CHANNEL, ADC_VALUE) | Decodes 41 events per packet using vectorized big-endian byte parsing; computes ADC_VALUE as (ADC_MAX − round(ADC_BASE/4)). |
| **spec_unpacker** | Raw SPECTRA packet bytes | Structured arrays (UTC, timestamps, CHANNEL, LONG_SPECTRA, SHORT_SPECTRA) | Decodes spectrum arrays per packet using vectorized byte parsing; reshapes into per-channel long (82-bin) and short (20×8) spectra. |
| **hk_unpacker** | Raw HOUSEKEEPING packet bytes | Structured arrays (UTC, temperatures, voltages, currents, location) | Decodes housekeeping telemetry fields from fixed-offset binary structures; extracts SiPM temperatures, monitoring voltages/currents, star tracker data, and GPS coordinates. |
| **unpacked_data_saver** | Structured arrays (all types) | FITS file on disk | Serializes unpacked structured data to FITS binary table extensions. |

### Stage 3: Event Reconstructor

| Node | Input | Output | Operation |
|------|-------|--------|-----------|
| **ec_coef_loader** | File path (pass-through) | Same batch (side effect: loads coefficients into detector) | Reads energy calibration JSON files containing quadratic polynomial coefficients (low-energy and high-energy segments) for each channel. One-time initialization. |
| **event_data_reader** | FITS file path | Arrays of UTC, TIMESTAMP_REF, TIMESTAMP_OFFSET, CHANNEL, ADC_VALUE | Reads the EVENTS extension from the unpacked data FITS file. |
| **utc_refiner** | UTC (integer seconds) + TIMESTAMP_OFFSET | UTC_ACCURATE (float, sub-second precision) | Element-wise computation: `utc_accurate = utc + timestamp_offset / crystal_frequency`. Refines integer-second UTC to sub-second accuracy using the crystal oscillator count. |
| **adc_calibrator** | Raw ADC values + channels | Calibrated ADC values (float) | Element-wise calibration per channel. For GRID-11B: passes through as float for channels 0–2, returns NaN for channel 3. |
| **energy_converter** | Calibrated ADC values + channels | Energy in keV | Element-wise conversion using two-segment quadratic polynomials per channel. Selects low-energy or high-energy polynomial based on a 50.2 keV threshold. |
| **event_writer** | Arrays of UTC, energy, ADC, channels | Per-channel event dicts + output filename | Groups events by channel (0–3) using boolean masking; generates time-range-based filename from min/max UTC. |
| **event_saver** | Per-channel event dicts | FITS file on disk | Writes four FITS extensions (EVENTS0–EVENTS3) with UTC, ENERGY, ADC_VALUE, ADC_CALIBRATED columns. |

### Stage 4: File Formatter

| Node | Input | Output | Operation |
|------|-------|--------|-----------|
| **evt_reader** | FITS file path | Per-channel UTC and ENERGY arrays | Reads per-channel EVENTS extensions from reconstructed event FITS files. |
| **metadata_builder** | Per-channel event data | FITS header + time range | Aggregates UTC across all channels to find min/max time; constructs standardized FITS header with mission metadata (MISSION, CUBESAT, DATE_OBS, DATE_END, DATE_REF). |
| **ebounds_builder** | Header + energy edges array | EBOUNDS FITS extension | Creates the EBOUNDS binary table from a pre-computed energy bin edge lookup table (Channel, E_MIN, E_MAX columns). |
| **gti_builder** | Header + time range | GTI FITS extension | Creates the Good Time Interval binary table with START and STOP times relative to the mission reference epoch (2018-01-01). |
| **events_formatter** | Per-channel event data + header | Per-channel EVENTS FITS extensions | Element-wise transformation: converts UTC to relative time, bins energy into PI channels via `np.digitize`, assigns dead time (constant 4 μs), classifies event type (below/within/above energy range). |
| **evt_writer** | EBOUNDS + GTI + EVENTS HDUs | EVT FITS file on disk | Assembles all HDU extensions into the final EVT FITS file and writes to disk. |

### Bridge Nodes

| Node | Purpose |
|------|---------|
| **bridge_extract_to_unpack** | Transforms packet_saver output dicts into file path strings for the unpacker stage. |
| **bridge_unpack_to_reconstruct** | Transforms unpacked_data_saver output dicts into file path strings for the reconstructor stage. |
| **bridge_reconstruct_to_format** | Transforms event_saver output dicts into file path strings for the formatter stage. |

---

## 4. Computation Pattern Abstractions

Each processing node in the pipeline follows one or more abstract computation patterns. These patterns can be characterized along two dimensions: **data access pattern** (how data is traversed) and **analysis pattern** (what kind of operation is performed).

### 4.1 Data Access Patterns

| Pattern | Definition | Example Nodes |
|---------|-----------|---------------|
| **Sequential Stream Scan** | Traverse the entire input byte stream or array from start to end, searching for patterns or processing each element in order. | `lvds_unpacker`, `app_unpacker`, `tte_classifier`, `spec_classifier`, `hk_handler` |
| **Element-wise** | Apply an independent computation to each element (or row) in an array. No dependencies between elements. | `utc_refiner`, `adc_calibrator`, `energy_converter`, `events_formatter` |
| **Full Scan with Aggregation** | Read all elements to compute a summary statistic (e.g., min, max, count). | `metadata_builder`, `gti_builder`, `event_writer` |
| **Lookup Table** | Use a pre-loaded table or set of coefficients to map input values to output values. | `ebounds_builder`, `energy_converter`, `adc_calibrator` |
| **Bulk Read / Bulk Write** | Read or write an entire dataset in one operation, without per-element processing. | `file_reader`, `packet_reader`, `event_data_reader`, `evt_reader`, `packet_saver`, `unpacked_data_saver`, `event_saver`, `evt_writer` |

### 4.2 Analysis Patterns

| Pattern | Definition | Stateful? | Example Nodes |
|---------|-----------|-----------|---------------|
| **Binary Protocol Parsing** | Scan a byte stream using pattern matching (regex) and structural validation (length, checksum, CRC) to extract valid frames from raw data. | No | `lvds_unpacker`, `app_unpacker`, `tte_classifier`, `spec_classifier`, `hk_handler` |
| **Stateless Transformation** | Decode or reshape data from one representation to another without maintaining state across items. Each input item is processed independently. | No | `event_unpacker`, `spec_unpacker`, `hk_unpacker` |
| **Element-wise Calibration** | Apply a mathematical function (e.g., linear, polynomial) independently to each data element to convert raw sensor values to physical units. | No* | `utc_refiner`, `adc_calibrator`, `energy_converter` |
| **Classification / Binning** | Assign each data element to a category or bin based on its value. | No | `events_formatter` (PI binning, event type), `tte_classifier`, `spec_classifier` |
| **Aggregation** | Reduce a collection of values to a summary (min, max, count, time range). | No | `metadata_builder`, `gti_builder` |
| **Grouping / Partitioning** | Split a dataset into subsets based on a key (e.g., channel number). | No | `event_writer` |
| **Configuration Loading** | Load external parameters (coefficients, tables) that configure subsequent processing. A one-time side effect. | Yes | `ec_coef_loader` |
| **Serialization / Deserialization** | Convert between in-memory data structures and on-disk file formats (FITS). | No | `file_reader`, `packet_reader`, `event_data_reader`, `evt_reader`, `packet_saver`, `unpacked_data_saver`, `event_saver`, `evt_writer` |
| **Lookup Table Construction** | Build a reference table from pre-computed data for inclusion in the output. | No | `ebounds_builder` |
| **Path Routing** | Transform metadata (file paths) to connect pipeline stages without modifying scientific data. | No | Bridge nodes |

\* *Element-wise Calibration nodes are stateless per element but rely on calibration coefficients loaded by `ec_coef_loader`. The coefficients are constant once loaded and do not change across elements.*

---

## 5. Pattern Groupings

Nodes that share the same abstract pattern can be grouped together. This highlights reusable building blocks for designing future pipelines.

### Group 1: Binary Protocol Parsers
**Pattern:** Sequential Stream Scan + Binary Protocol Parsing

Nodes: `lvds_unpacker`, `app_unpacker`, `tte_classifier`, `spec_classifier`, `hk_handler`

These nodes scan a binary byte stream sequentially, match known frame patterns using regex, and validate each match with checksum or CRC verification. Valid frames are extracted and passed downstream. This pattern is common in any telemetry or instrument data ingestion pipeline.

*Example:* `lvds_unpacker` scans the raw file for LVDS frame markers (`0xEB905716...0x10BD59BF`), validates each frame's length and checksum, and extracts the payload bytes.

### Group 2: Packet Decoders
**Pattern:** Element-wise + Stateless Transformation

Nodes: `event_unpacker`, `spec_unpacker`, `hk_unpacker`

These nodes take a collection of raw binary packets and decode each one independently into structured fields (integers, floats, arrays). They use fixed byte offsets and big-endian unpacking. The operation is embarrassingly parallel—each packet is self-contained.

*Example:* `event_unpacker` decodes each 528-byte EVENT packet into 41 individual events, extracting UTC, timestamp, channel, and ADC values using vectorized NumPy byte operations.

### Group 3: Calibrators
**Pattern:** Element-wise + Element-wise Calibration (with Lookup Table)

Nodes: `utc_refiner`, `adc_calibrator`, `energy_converter`

These nodes apply a mathematical function independently to each data element to convert raw sensor readings to physical quantities. The functions use pre-loaded calibration coefficients but do not modify state.

*Example:* `energy_converter` applies a two-segment quadratic polynomial (`a·x² + b·x + c`) to each calibrated ADC value, selecting the low-energy or high-energy segment based on a 50.2 keV threshold.

### Group 4: Data I/O Nodes
**Pattern:** Bulk Read / Bulk Write + Serialization / Deserialization

Nodes: `file_reader`, `packet_reader`, `event_data_reader`, `evt_reader`, `packet_saver`, `unpacked_data_saver`, `event_saver`, `evt_writer`

These nodes handle reading from or writing to files (raw binary or FITS format). They do not perform scientific computation—they serve as boundaries between in-memory processing and persistent storage.

*Example:* `packet_saver` takes validated packet data in memory and writes it to a FITS file with binary table extensions for each packet type.

### Group 5: Aggregators and Formatters
**Pattern:** Full Scan with Aggregation or Classification / Binning

Nodes: `metadata_builder`, `gti_builder`, `event_writer`, `events_formatter`, `ebounds_builder`

These nodes either reduce data to summaries (min/max time), partition data by key (channel grouping), or transform values into standardized output formats (PI binning, event typing).

*Example:* `metadata_builder` scans all per-channel UTC arrays to find the global minimum and maximum times, then constructs a standardized FITS header with mission metadata.

---

## 6. Summary

The dataflow pre-pipeline implements a four-stage scientific data processing workflow. Despite having 24+ processing nodes, the entire pipeline is built from a small set of recurring computation patterns:

| # | Pattern | Occurrences | Key Characteristic |
|---|---------|------------|-------------------|
| 1 | Binary Protocol Parsing | 5 nodes | Regex scan + checksum validation on byte streams |
| 2 | Stateless Transformation (Decoding) | 3 nodes | Fixed-offset binary unpacking, embarrassingly parallel |
| 3 | Element-wise Calibration | 3 nodes | Independent math per element using loaded coefficients |
| 4 | Data I/O (Read/Write) | 8 nodes | File ↔ memory serialization boundaries |
| 5 | Aggregation / Formatting | 5 nodes | Reduce, partition, or bin data for output |
| 6 | Configuration Loading | 1 node | One-time coefficient/table initialization |
| 7 | Path Routing | 3 nodes | Inter-stage metadata connectors |

**Key observations:**
- All scientific processing nodes are **stateless** (aside from the one-time coefficient loader). This makes them independently testable and parallelizable.
- The pipeline follows a strict **linear dataflow** with no branching or feedback loops, enabling straightforward streaming execution.
- The dominant data access pattern is **element-wise** or **sequential scan**, reflecting the nature of event-by-event detector data processing.
- Vectorized NumPy operations are used throughout to achieve high throughput, replacing element-by-element Python loops with batch array operations.
