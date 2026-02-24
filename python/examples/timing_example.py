#!/usr/bin/env python3
"""
Node-Level Timing Example
=========================

This example demonstrates the node-level timing feature in the GRID Pipeline
Framework. It shows how to:
1. Use the default timing feature (enabled automatically)
2. Access timing data programmatically
3. Disable timing if needed

The workflow includes nodes with deliberate delays to clearly show the timing
measurements.
"""
import sys
import os
import time

# Add python directory to path for examples run from source
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import grid_pipeline as gp


def main():
    print("=== Node-Level Timing Example ===\n")
    
    # Create a workflow - timing is enabled by default
    workflow = gp.Workflow("timing-demo")
    
    # Create nodes with processing delays to test timing
    source = gp.LoadNode("data_source", "memory")
    
    def slow_process(batch):
        """A processing function that takes some time."""
        time.sleep(0.1)  # Simulate 100ms processing
        doubled_data = [v * 2.0 for v in batch.data]
        return gp.DataBatch(batch.id, doubled_data)
    
    transform = gp.ProcessNode("slow_processor", slow_process)
    
    def filter_func(batch):
        """Filter function with some delay."""
        time.sleep(0.05)  # Simulate 50ms processing
        return True
    
    filter_node = gp.FilterNode("filter", filter_func)
    
    sink = gp.ExportNode("output_sink", "memory")
    
    # Add nodes to workflow
    workflow.add_node(source)
    workflow.add_node(transform)
    workflow.add_node(filter_node)
    workflow.add_node(sink)
    
    # Connect nodes
    workflow.connect("data_source", "slow_processor", gp.EdgeMode.SYNC)
    workflow.connect("slow_processor", "filter", gp.EdgeMode.SYNC)
    workflow.connect("filter", "output_sink", gp.EdgeMode.SYNC)
    
    # Check that timing is enabled by default
    timing_monitor = workflow.get_timing_monitor()
    print(f"Timing monitor enabled: {timing_monitor.is_enabled()}")
    
    # Validate and compile
    validation = workflow.validate()
    if not validation.valid:
        print(f"Validation failed: {validation.message}")
        return 1
    
    print("Workflow validated successfully")
    
    plan = workflow.compile(optimization_level=1)
    print(f"Compiled workflow with {plan.num_stages} stages\n")
    
    # Run workflow - this should automatically print timing report
    print("Running workflow...\n")
    result = workflow.run()
    
    # Print results
    print("\n=== Workflow Results ===")
    print(f"Success: {result.success}")
    print(f"Message: {result.message}")
    print(f"Total processed: {result.total_processed}")
    print(f"Duration: {result.duration_seconds:.4f} seconds")
    
    # Access timing data programmatically
    print("\n=== Programmatic Access to Timing Data ===")
    all_durations = timing_monitor.get_all_durations()
    for node_name, duration in all_durations.items():
        print(f"{node_name}: {duration:.6f} seconds")
    
    return 0 if result.success else 1


if __name__ == "__main__":
    exit(main())
