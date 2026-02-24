#!/usr/bin/env python3
"""
Basic Workflow Example
======================

This example demonstrates how to create and run a simple data processing
workflow using the GRID Pipeline Python interface.

The workflow consists of:
1. A LoadNode that reads/generates data
2. A ProcessNode that doubles all values
3. A FilterNode that keeps only positive values
4. An ExportNode that writes/exports results
"""

import grid_pipeline as gp


def main():
    print("=== GRID Pipeline Basic Example (Python) ===\n")
    
    # Create a workflow
    workflow = gp.Workflow("basic-example")
    
    # 1. Create a LoadNode - reads/loads data
    source = gp.LoadNode("data_source", "file", "input/*.dat")
    
    # 2. Create a ProcessNode - doubles each value
    def doubler_func(batch: gp.DataBatch) -> gp.DataBatch:
        """Double all values in the batch."""
        doubled_data = [v * 2.0 for v in batch.data]
        return gp.DataBatch(batch.id, doubled_data)
    
    transform = gp.ProcessNode("doubler", doubler_func)
    
    # 3. Create a FilterNode - keeps only batches with positive average
    def positive_filter(batch: gp.DataBatch) -> bool:
        """Keep batch if average value is positive."""
        if batch.empty:
            return False
        avg = sum(batch.data) / batch.size
        return avg > 0
    
    filter_node = gp.FilterNode("positive_filter", positive_filter)
    
    # 4. Create an ExportNode - writes/exports results
    sink = gp.ExportNode("output_sink", "file", "output/result.dat")
    
    # Add nodes to workflow
    workflow.add_node(source)
    workflow.add_node(transform)
    workflow.add_node(filter_node)
    workflow.add_node(sink)
    
    print("Nodes added:")
    for name, node in workflow.nodes.items():
        print(f"  - {name}: {node}")
    
    # Connect nodes with edges
    workflow.connect("data_source", "doubler", gp.EdgeMode.SYNC)
    workflow.connect("doubler", "positive_filter", gp.EdgeMode.SYNC)
    workflow.connect("positive_filter", "output_sink", gp.EdgeMode.SYNC)
    
    print(f"\nEdges created: {len(workflow.edges)}")
    for edge in workflow.edges:
        print(f"  - {edge.source_node.name} -> {edge.target_node.name}")
    
    # Validate workflow
    validation = workflow.validate()
    if not validation.valid:
        print(f"Workflow validation failed: {validation.message}")
        return 1
    
    print(f"\nWorkflow validation: {validation.message}")
    if validation.warnings:
        for warning in validation.warnings:
            print(f"  Warning: {warning}")
    
    # Compile workflow
    plan = workflow.compile(optimization_level=1)
    print(f"Compiled workflow with {plan.num_stages} stages")
    
    # Run workflow
    print("\nRunning workflow...")
    result = workflow.run()
    
    # Print results
    print("\n=== Results ===")
    print(f"Success: {'Yes' if result.success else 'No'}")
    print(f"Message: {result.message}")
    print(f"Total processed: {result.total_processed}")
    print(f"Duration: {result.duration_seconds:.4f} seconds")
    
    return 0 if result.success else 1


if __name__ == "__main__":
    exit(main())
