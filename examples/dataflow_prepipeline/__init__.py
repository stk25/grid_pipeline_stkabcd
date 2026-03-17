"""
Dataflow Pre-Pipeline Example
=============================

This module demonstrates how to use the dataflow Python frontend API
to replicate the functionality of the existing `grid_pre_pipeline`.

The pipeline processes raw GRID detector data files through multiple
processing nodes, each handling a specific step in the extraction process:

1. LoadNode: Read raw data files
2. ProcessNode (lvds_unpacker): Unpack LVDS packets
3. ProcessNode (app_unpacker): Unpack application layer packets
4. ProcessNode (tte_classifier): Classify TTE (event) frames
5. ProcessNode (spec_classifier): Classify SPEC (spectra) frames
6. ProcessNode (hk_handler): Handle HK (housekeeping) frames
7. ExportNode: Save to FITS format

Classes:
    - Detector: Base class for detector implementations
    - GRID11BDetector: GRID-11B detector implementation
    - PipelineConfig: Pipeline configuration
    - DataflowPipeline: Main pipeline implementation
"""

from .detectors_b import GRIDBDetectorNew
from .detector_10b import GRID10BDetectorNew
from .detector_11b import GRID11BDetectorNew
from .pipeline_new import PipelineConfig, DataflowPipelineNew

__version__ = "1.0.1"

__all__ = [
    "GRIDBDetectorNew",
    "GRID10BDetectorNew",
    "GRID11BDetectorNew",
    "PipelineConfig",
    "DataflowPipelineNew",
]
