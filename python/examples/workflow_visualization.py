#!/usr/bin/env python3
"""
Workflow Visualization Example
================================

This example demonstrates how to use the visualization feature to generate
a visual representation of a workflow's dataflow graph before execution.

The visualization helps with:
- Understanding workflow structure
- Debugging pipeline issues
- Documenting pipeline architectures

This example creates a sample workflow and exports it in multiple formats.
"""

import grid_pipeline as gp


def main():
    print("=== GRID Pipeline Visualization Example ===\n")
    
    # Create a more complex workflow to demonstrate visualization
    workflow = gp.Workflow("data-processing-pipeline")
    
    print("Building workflow...")
    
    # 1. Data ingestion stage
    data_source = gp.LoadNode("raw_data_source", "file", "input/raw_data.dat")
    
    # 2. Processing stage - multiple transformations
    def normalize_func(batch: gp.DataBatch) -> gp.DataBatch:
        """Normalize data values to [0, 1] range."""
        if batch.empty:
            return batch
        data = batch.data
        if len(data) > 0:
            min_val = min(data)
            max_val = max(data)
            if max_val > min_val:
                normalized = [(v - min_val) / (max_val - min_val) for v in data]
            else:
                normalized = data
            return gp.DataBatch(batch.id, normalized)
        return batch
    
    normalizer = gp.ProcessNode("normalizer", normalize_func)
    
    def amplify_func(batch: gp.DataBatch) -> gp.DataBatch:
        """Amplify normalized values by 10x."""
        amplified = [v * 10.0 for v in batch.data]
        return gp.DataBatch(batch.id, amplified)
    
    amplifier = gp.ProcessNode("amplifier", amplify_func)
    
    # 3. Quality control stage - filter out outliers
    def quality_filter(batch: gp.DataBatch) -> bool:
        """Keep only batches where all values are within acceptable range."""
        if batch.empty:
            return False
        return all(0 <= v <= 15 for v in batch.data)
    
    quality_check = gp.FilterNode("quality_check", quality_filter)
    
    # 4. Dual output stage - export to different destinations
    processed_sink = gp.ExportNode("processed_output", "file", "output/processed.dat")
    archive_sink = gp.ExportNode("archive", "file", "archive/data.dat")
    
    # Add all nodes to workflow
    workflow.add_node(data_source)
    workflow.add_node(normalizer)
    workflow.add_node(amplifier)
    workflow.add_node(quality_check)
    workflow.add_node(processed_sink)
    workflow.add_node(archive_sink)
    
    print(f"Added {len(workflow.nodes)} nodes to workflow\n")
    
    # Create connections with different edge modes to demonstrate styling
    print("Connecting nodes...")
    workflow.connect("raw_data_source", "normalizer", gp.EdgeMode.STREAM)
    workflow.connect("normalizer", "amplifier", gp.EdgeMode.SYNC)
    workflow.connect("amplifier", "quality_check", gp.EdgeMode.ASYNC)
    workflow.connect("quality_check", "processed_output", gp.EdgeMode.BATCH)
    workflow.connect("quality_check", "archive", gp.EdgeMode.BROADCAST)
    
    print(f"Created {len(workflow.edges)} edges\n")
    
    # Display edge information
    print("Workflow structure:")
    for edge in workflow.edges:
        print(f"  {edge.source_node.name} --[{edge.mode}]--> {edge.target_node.name}")
    print()
    
    # Validate workflow
    validation = workflow.validate()
    if not validation.valid:
        print(f"ERROR: Workflow validation failed: {validation.message}")
        return 1
    
    print(f"✓ Workflow validation: {validation.message}\n")
    
    # Generate visualizations in multiple formats
    print("Generating visualizations...")
    
    try:
        # 1. Generate PDF (high quality, good for documentation)
        pdf_path = workflow.visualize("workflow_visualization.pdf")
        print(f"  ✓ PDF visualization saved to: {pdf_path}")
        
        # 2. Generate PNG (for embedding in web pages or presentations)
        png_path = workflow.visualize("workflow_visualization.png", format="png")
        print(f"  ✓ PNG visualization saved to: {png_path}")
        
        # 3. Generate SVG (vector format, scalable)
        svg_path = workflow.visualize("workflow_visualization.svg", format="svg")
        print(f"  ✓ SVG visualization saved to: {svg_path}")
        
        # 4. Save raw DOT file (for manual editing or other tools)
        dot_path = workflow.save_dot("workflow_visualization.dot")
        print(f"  ✓ DOT file saved to: {dot_path}")
        
        # Alternative: use standalone function
        # gp.visualize_workflow(workflow, "workflow_visualization.pdf")
        
        print("\nVisualization complete!")
        print("\nThe generated files show:")
        print("  - Nodes colored by type (LoadNode=blue, ProcessNode=green, etc.)")
        print("  - Different edge styles for different transfer modes")
        print("  - Node labels showing names and types")
        print("  - Clear dataflow direction (left to right)")
        
    except gp.VisualizationError as e:
        print(f"\n⚠ Visualization failed: {e}")
        print("\nTo enable visualization, install graphviz:")
        print("  pip install 'grid_pipeline[visualization]'")
        print("  or: pip install graphviz")
        return 1
    
    # Optional: Display the DOT source
    print("\n" + "="*60)
    print("DOT Source (Graphviz format):")
    print("="*60)
    dot_source = workflow.to_dot()
    print(dot_source)
    print("="*60)
    
    return 0


if __name__ == "__main__":
    exit(main())
