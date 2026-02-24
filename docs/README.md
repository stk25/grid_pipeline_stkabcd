# GRID Pre-Pipeline Comprehensive Documentation

This directory contains comprehensive documentation for the GRID Pre-Pipeline subproject, including architecture analysis, detailed flowcharts, and performance optimization recommendations.

## Document Overview

### 1. [UML Diagrams and Architecture Documentation](01_UML_and_Architecture.md)

**Purpose**: Provides a complete architectural understanding of the GRID pre-pipeline codebase.

**Contents**:
- System overview and design philosophy
- High-level pipeline architecture (4-stage linear processing)
- Detailed class diagrams (UML) showing inheritance and relationships
- Module structure and file organization
- Component responsibilities and interfaces
- Data flow architecture from raw telemetry to FITS files
- Key algorithms (multi-level packet parsing, energy calibration)
- Concurrency model and error handling strategy
- Extensibility points for adding new detectors
- External dependencies and testing recommendations

**Target Audience**: Software engineers, system architects, new developers

**Key Takeaways**:
- The pipeline follows a strict 4-stage architecture: Extract → Unpack → Reconstruct → Format
- Strategy pattern enables easy addition of new satellite payloads
- Template method pattern ensures consistent processing across stages
- Error handling uses graceful degradation (skip bad packets, continue processing)

---

### 2. [Detailed Flowchart and Data Processing](02_Flowchart_and_Data_Processing.md)

**Purpose**: Explains the complete data processing pipeline with mathematical and physical interpretations.

**Contents**:
- **Stage-by-stage flowcharts** with detailed inputs/outputs
- **Packet structure documentation**:
  - LVDS packets (physical layer)
  - Application layer packets
  - Event frames (TTE - Time-Tagged Events)
  - Spectrum frames (SPEC - High-Throughput Mode)
  - Housekeeping frames
- **Mathematical formulations**:
  - Energy calibration: E(ADC) = a·ADC² + b·ADC + c (piecewise)
  - Time precision: t = t₀ + ΔT / f_clock
  - Checksum algorithms (CRC16-XMODEM, checksum_11b)
- **Physical interpretations**:
  - What each data field represents physically
  - Why certain processing steps are necessary
  - Detector response characteristics
- **Error propagation analysis**:
  - Energy resolution: σ_E ≈ 5% @ 662 keV
  - Time precision: σ_t ≈ 12 ns
- **Data quality flags and filtering criteria**
- **Performance characteristics**: throughput, event rates, file sizes

**Target Audience**: Scientists, data analysts, algorithm developers

**Key Takeaways**:
- Each photon event has microsecond-precision timestamp (critical for timing analysis)
- Energy calibration uses piecewise polynomial to handle detector nonlinearity
- Multi-level validation (LVDS → App → Frame) ensures data integrity
- Pipeline processes ~2-20 million events per 10-minute satellite pass

---

### 3. [Performance Optimization Recommendations](03_Performance_Optimization.md)

**Purpose**: Provides actionable recommendations to achieve 8-10x speedup without changing algorithms.

**Contents**:
- **Data Access Optimization**:
  - Memory-mapped file I/O (40-60% memory reduction)
  - Streaming FITS processing (50-70% memory reduction)
  - Optimized regex pattern matching (30-50% speedup in Stage 1)
  - Efficient binary unpacking with NumPy (5-10x speedup)
- **Parallel and Concurrent Processing**:
  - File-level parallelism with multiprocessing (4-8x speedup)
  - Pipeline-level parallelism with producer-consumer queues (1.5-2x speedup)
  - Vectorized energy calibration (10-20x speedup in Stage 3)
  - Asynchronous I/O for FITS writing (15-25% reduction in total time)
- **Algorithmic Efficiency**:
  - Vectorized checksum/CRC16 (3-20x speedup)
  - Efficient time conversion (50-100x faster)
- **Resource Management**:
  - Pre-allocation of output arrays (10-20% speedup)
  - Caching of calibration coefficients
  - Connection pooling for FITS I/O
- **Implementation Roadmap**: Phased approach (4 phases, 9-16 weeks)
- **Performance monitoring and profiling tools**
- **Hardware recommendations** (CPU, RAM, storage)
- **Validation strategy** (correctness and performance benchmarking)

**Target Audience**: Performance engineers, DevOps, system administrators

**Key Takeaways**:
- **Phase 1 (quick wins)**: 2-3x speedup with vectorization and pre-allocation
- **Phase 2 (parallelization)**: 4-6x speedup with multiprocessing
- **Phase 3 (advanced)**: 8-10x speedup with pipeline parallelism and I/O optimization
- **With 8-core hardware**: 32-80x throughput increase possible
- No algorithm changes required—all optimizations preserve results exactly

---

### 4. [New Architecture Design](04_New_Architecture_Design.md)

**Purpose**: Proposes a new dataflow-based architecture for the GRID Pre-Pipeline framework.

**Contents**:
- **Architecture Goals and Design Principles**
- **Two-Layer Architecture**:
  - User-End Side: Dataflow programming model with Nodes and Edges
  - Backend Side: Parallel execution engine with CPU/GPU/Distributed workers
- **User API Design**:
  - Node types: SourceNode, ProcessNode, SinkNode, FilterNode
  - Edge modes: SYNC, ASYNC, BATCH, STREAM, BROADCAST
  - Pipeline definition and execution
- **Backend Components**:
  - Worker pools (CPU, GPU, Distributed)
  - Pipeline parallelism for chunk-by-chunk processing
  - Data storage layer (Time-Series DB, File Storage, In-Memory Store)
- **Middleware Layer**: Pipeline compiler, scheduler, checkpoint manager, monitor
- **User Guide**: Practical guide for achieving high-performance data processing
- **Migration Path**: Phased approach from current to new architecture
- **Performance Projections**: Expected speedup and scalability

**Target Audience**: System architects, pipeline developers, scientists designing workflows

**Key Takeaways**:
- Dataflow model aligns with scientific thinking patterns
- Supports parallel processing on CPU, GPU, and distributed clusters
- Pipeline parallelism enables efficient chunk-by-chunk processing of large datasets
- Time-series database enables real-time monitoring and queries
- User guide provides practical optimization tips
- Backward compatible with existing detector classes via adapter pattern

---

### 5. [UML Class Diagrams](05_UML_Class_Diagrams.md)

**Purpose**: Provides detailed UML class diagrams showing the new architecture's class relationships.

**Contents**:
- High-level component relationship diagrams
- Pipeline and Node class hierarchies
- Edge classes and edge modes
- Middleware layer classes (Compiler, Scheduler, Checkpoint, Monitor)
- Execution engine classes (Worker Pools, Data Stores)
- Detector integration and adapter patterns
- Class relationship summary (Composition, Inheritance, Association)
- Mermaid diagram code for GitHub rendering

**Target Audience**: Software engineers, developers implementing the new architecture

**Key Takeaways**:
- Clear inheritance hierarchies for extensibility
- Composition relationships for modular design
- Interface definitions enable pluggable components
- Adapter pattern preserves existing detector implementations

---

## Quick Start

### For New Developers
1. Start with [01_UML_and_Architecture.md](01_UML_and_Architecture.md) to understand the codebase structure
2. Read sections 1-4 to grasp the overall design
3. Refer to class diagrams when navigating the code
4. Use section 7 (Component Responsibilities) as a reference guide

### For Scientists and Data Analysts
1. Read [02_Flowchart_and_Data_Processing.md](02_Flowchart_and_Data_Processing.md)
2. Focus on section 2 (Key Processing Steps) for detailed packet structures
3. Review section 3 (Error Propagation) for uncertainty quantification
4. Use section 4 (Data Quality Flags) when filtering data

### For Performance Engineers
1. Go directly to [03_Performance_Optimization.md](03_Performance_Optimization.md)
2. Review section 1 (Data Access) and section 2 (Parallelization) first
3. Follow the implementation roadmap (section 6) for a structured approach
4. Use section 5 (Monitoring) to measure improvements

---

## Document Structure

```
NEW_DOCS/
├── README.md                              # This file
├── 01_UML_and_Architecture.md            # System architecture and design (existing)
├── 02_Flowchart_and_Data_Processing.md   # Detailed processing pipeline (existing)
├── 03_Performance_Optimization.md        # Performance improvement strategies (existing)
├── 04_New_Architecture_Design.md         # NEW: Dataflow-based architecture proposal
└── 05_UML_Class_Diagrams.md              # NEW: UML class diagrams for new architecture
```

---

## Key Terminology

### Pipeline Stages
- **Stage 1 (Packet Extraction)**: Raw `.dat` → Packets FITS (`_pac_*.fits`)
- **Stage 2 (Data Unpacking)**: Packets → Structured data (`_unp_*.fits`)
- **Stage 3 (Event Reconstruction)**: ADC → Energy calibration (`_tte_*.fits`)
- **Stage 4 (File Formatting)**: Standard FITS formatting (`_evt_*.fits`)

### Data Types
- **LVDS**: Low-Voltage Differential Signaling (physical layer packets)
- **TTE**: Time-Tagged Events (individual photon events)
- **SPEC**: Spectra (binned energy histograms)
- **HK**: Housekeeping (telemetry: temperature, voltage, attitude)

### File Naming Convention
```
{detector}_{stage}_{timestamp}_{suffix}.fits

Examples:
- 11B_pac_JL1PT02A03_20230903214430.fits    (Stage 1 output)
- 11B_unp_JL1PT02A03_20230903214430.fits    (Stage 2 output)
- 11B_tte_230903_2144_230903_2154.fits      (Stage 3 output)
- ground_test_evt_230903_2144_230903_2154.fits (Stage 4 output, final)
```

### Detector Nomenclature
- **GRID-11B**: Primary satellite payload (JL1PT02A03)
- **GRID-02**: Secondary payload
- **GRID-Ground**: Ground-based calibration detector

---

## Data Flow Summary

```
┌───────────────────────────────────────────────────────────┐
│ Raw Telemetry (.dat)                                      │
│ • Binary data from satellite downlink                     │
│ • ~500 MB per 10-minute pass                              │
└───────────────┬───────────────────────────────────────────┘
                v
┌───────────────────────────────────────────────────────────┐
│ STAGE 1: Packet Extraction                                │
│ • Parse LVDS packets (header/footer/checksum validation)  │
│ • Extract application layer packets                       │
│ • Classify by frame type: EVENTS, SPECTRA, HOUSEKEEPING  │
│ • Output: _pac_*.fits (~450 MB)                           │
└───────────────┬───────────────────────────────────────────┘
                v
┌───────────────────────────────────────────────────────────┐
│ STAGE 2: Data Unpacking                                   │
│ • Unpack binary packets into structured fields            │
│ • EVENTS: UTC, CHANNEL, ADC_VALUE, TIMESTAMP              │
│ • SPECTRA: Long/short spectral arrays                     │
│ • HOUSEKEEPING: Temperature, voltage, attitude            │
│ • Output: _unp_*.fits (~400 MB)                           │
└───────────────┬───────────────────────────────────────────┘
                v
┌───────────────────────────────────────────────────────────┐
│ STAGE 3: Event Reconstruction                             │
│ • Calculate accurate timestamps (μs precision)            │
│ • ADC calibration (detector-specific)                     │
│ • Energy conversion: E = f(ADC, channel)                  │
│ • Separate by detector channel (0-3)                      │
│ • Output: _tte_*.fits (~350 MB)                           │
└───────────────┬───────────────────────────────────────────┘
                v
┌───────────────────────────────────────────────────────────┐
│ STAGE 4: File Formatting                                  │
│ • Add FITS metadata (mission, observation date, etc.)     │
│ • Create EBOUNDS extension (energy bin boundaries)        │
│ • Create GTI extension (good time intervals)              │
│ • Energy binning (PI = digitize(ENERGY))                  │
│ • Event type classification (valid/underflow/overflow)    │
│ • Output: _evt_*.fits (~320 MB, FINAL)                    │
└───────────────┬───────────────────────────────────────────┘
                v
┌───────────────────────────────────────────────────────────┐
│ Scientific Analysis                                       │
│ • Compatible with XSPEC, XRONOS, HEASOFT                  │
│ • Light curves, spectra, timing analysis                  │
│ • Source detection, variability studies                   │
└───────────────────────────────────────────────────────────┘
```

---

## Performance Baseline and Optimization Targets

### Current Performance (Single-threaded, reference hardware)
| Stage | Time per 500 MB file | Bottleneck | CPU/I/O |
|-------|---------------------|------------|---------|
| 1. Packet Extraction | 30s | Regex matching | I/O+CPU |
| 2. Data Unpacking | 45s | struct.unpack | CPU |
| 3. Event Reconstruction | 120s | Energy calibration | CPU |
| 4. File Formatting | 15s | FITS I/O | I/O |
| **Total** | **210s** | Stage 3 | Mixed |

### Optimization Targets
| Phase | Optimizations | Expected Time | Speedup |
|-------|--------------|---------------|---------|
| **Phase 1** | Vectorization, pre-allocation | 70-100s | 2-3x |
| **Phase 2** | File parallelism, async I/O | 35-50s | 4-6x |
| **Phase 3** | Pipeline parallelism, streaming | 20-30s | 8-10x |

**With 8-core parallelism**: Process 8 files simultaneously → **160-640x total throughput**

---

## Mathematical Notation Guide

| Symbol | Meaning |
|--------|---------|
| `t₀` | Integer UTC timestamp (seconds) |
| `ΔT` | Clock tick offset (sub-second) |
| `f_clock` | Crystal oscillator frequency (99,998,665 Hz) |
| `t_accurate` | Precise event timestamp: t₀ + ΔT/f_clock |
| `ADC` | Analog-to-Digital Converter reading (0-4095) |
| `E` | Photon energy (keV) |
| `a, b, c` | Calibration polynomial coefficients |
| `σ_E` | Energy resolution (1σ uncertainty) |
| `σ_t` | Time resolution (1σ uncertainty) |
| `N` | Photon counts |
| `PI` | Pulse Invariant (energy bin index) |

---

## Physical Constants

| Constant | Value | Unit | Description |
|----------|-------|------|-------------|
| Crystal frequency | 99,998,665 | Hz | Measured TCXO frequency |
| Energy threshold | 50.2 | keV | Piecewise calibration switch point |
| Dead time | 4 | μs | Detector recovery time per event |
| Time precision | ~12 | ns | 1σ timestamp uncertainty |
| Energy resolution | ~5% @ 662 keV | % | FWHM ≈ 12% |
| Temperature coeff. | -0.3% / °C | %/°C | SiPM gain temperature dependence |

---

## Contributing to Documentation

### Adding New Documents
1. Follow the naming convention: `##_Topic_Name.md`
2. Update this README with a new section
3. Cross-reference related documents
4. Include mathematical formulas, physical interpretations, and code examples

### Document Format
- Use Markdown with code blocks for algorithms
- Include ASCII art diagrams for visual clarity
- Provide mathematical notation with physical explanations
- Add practical examples and use cases

### Review Process
1. Technical accuracy review (algorithm correctness)
2. Clarity review (readability, target audience)
3. Completeness review (missing information, edge cases)

---

## References

### Original Documentation
- `../README.md`: Original project README
- `../docs/GIRD-11B/readme.md`: GRID-11B detector specifications
- `../readme/MD/框架说明.md`: Framework description (Chinese)
- `../readme/MD/补充说明.md`: Supplementary notes (Chinese)
- `../readme/MD/输出格式说明.md`: Output format specification (Chinese)

### External Standards
- **FITS Standard**: https://fits.gsfc.nasa.gov/
- **XSPEC**: https://heasarc.gsfc.nasa.gov/xanadu/xspec/
- **Astropy FITS**: https://docs.astropy.org/en/stable/io/fits/

### Scientific Background
- **SiPM Technology**: Silicon Photomultiplier characteristics
- **GAGG Scintillator**: Gd₃Al₂Ga₃O₁₂:Ce scintillation properties
- **Gamma-Ray Detection**: Photoelectric absorption, Compton scattering

---

## Glossary

- **ADC**: Analog-to-Digital Converter
- **CRC**: Cyclic Redundancy Check
- **FITS**: Flexible Image Transport System (astronomical data format)
- **GAGG**: Gadolinium Aluminum Gallium Garnet (scintillator material)
- **GRB**: Gamma-Ray Burst
- **GTI**: Good Time Interval
- **HK**: Housekeeping (telemetry data)
- **ISOT**: ISO 8601 timestamp format
- **LVDS**: Low-Voltage Differential Signaling
- **PI**: Pulse Invariant (energy channel index)
- **PPS**: Pulse Per Second (GPS synchronization)
- **SAA**: South Atlantic Anomaly (high radiation region)
- **SiPM**: Silicon Photomultiplier (photodetector)
- **SPEC**: Spectrum/spectra (energy histogram)
- **TCXO**: Temperature-Compensated Crystal Oscillator
- **TTE**: Time-Tagged Event
- **UTC**: Coordinated Universal Time

---

## Contact and Support

For questions about this documentation:
1. Review the relevant sections first
2. Check the original source code for implementation details
3. Refer to the original Chinese documentation in `../readme/MD/` for additional context

---

## Change Log

### 2024-01-30 - Initial Documentation Release
- Created comprehensive architecture documentation
- Added detailed flowcharts with mathematical/physical interpretations
- Provided performance optimization recommendations
- Established documentation structure and standards

---

## License

This documentation follows the same license as the GRID Pre-Pipeline project.
See `../LICENSE.txt` for details.

---

**Last Updated**: 2024-01-30  
**Documentation Version**: 1.0  
**Pipeline Version**: Preliminary (as specified in source code)
