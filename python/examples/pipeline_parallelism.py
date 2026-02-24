#!/usr/bin/env python3
"""
Pipeline Parallelism Example
============================

This example demonstrates how to use the PipelineExecutor for 
chunk-by-chunk pipeline parallel processing of large datasets.

Pipeline parallelism allows multiple stages to process different
chunks of data concurrently, maximizing throughput.
"""

import grid_pipeline as gp
import math


def main():
    print("=== GRID Pipeline Parallelism Example (Python) ===\n")
    
    # Create workflow
    workflow = gp.Workflow("pipeline-example")
    
    # Configure workflow for parallel execution
    config = gp.WorkflowConfig()
    config.execution_mode = "parallel"
    config.metrics_enabled = True
    workflow.configure(config)
    
    # Create processing nodes
    
    # 1. Load node
    source = gp.LoadNode("input", "memory")
    
    # 2. Process node - compute square root
    def sqrt_transform(batch: gp.DataBatch) -> gp.DataBatch:
        """Compute square root of positive values."""
        result = []
        for v in batch.data:
            if v >= 0:
                result.append(math.sqrt(v))
            else:
                result.append(0.0)
        return gp.DataBatch(batch.id, result)
    
    processor = gp.ProcessNode("sqrt_processor", sqrt_transform)
    
    # 3. Filter node - keep only non-zero results
    def nonzero_filter(batch: gp.DataBatch) -> bool:
        """Keep batch if it has any non-zero values."""
        return any(v > 0 for v in batch.data)
    
    filter_node = gp.FilterNode("nonzero_filter", nonzero_filter)
    
    # 4. Export node
    sink = gp.ExportNode("output", "memory")
    
    # Build workflow graph
    workflow.add_node(source)
    workflow.add_node(processor)
    workflow.add_node(filter_node)
    workflow.add_node(sink)
    
    workflow.connect("input", "sqrt_processor", gp.EdgeMode.STREAM)
    workflow.connect("sqrt_processor", "nonzero_filter", gp.EdgeMode.STREAM)
    workflow.connect("nonzero_filter", "output", gp.EdgeMode.STREAM)
    
    # Validate and compile
    validation = workflow.validate()
    if not validation:
        print(f"Validation failed: {validation.message}")
        return 1
    
    plan = workflow.compile()
    print(f"Compiled workflow with {plan.num_stages} stages\n")
    
    # Generate test data: 100,000 random values
    import random
    random.seed(42)
    input_data = [random.uniform(-100, 100) for _ in range(100000)]
    
    print(f"Input data size: {len(input_data)} values")
    
    # Create PipelineExecutor with specific configuration
    executor = gp.PipelineExecutor(
        chunk_size=10000,    # Process 10k items per chunk
        max_in_flight=4      # Allow 4 chunks to be processed simultaneously
    )
    
    print(f"\nExecutor configuration:")
    print(f"  Chunk size: {executor.chunk_size}")
    print(f"  Max in-flight: {executor.max_in_flight}")
    
    # Demonstrate chunk creation
    chunks = executor.create_chunks(input_data[:25])  # Sample
    print(f"\nSample chunking (first 25 values into {len(chunks)} chunks):")
    for i, chunk in enumerate(chunks):
        print(f"  Chunk {i}: {chunk.size} items")
    
    # Execute workflow
    print("\nExecuting workflow with pipeline parallelism...")
    result = executor.execute(workflow, input_data)
    
    # Report results
    print("\n=== Results ===")
    print(f"Success: {'Yes' if result else 'No'}")
    print(f"Message: {result.message}")
    print(f"Total processed: {result.total_processed}")
    print(f"Duration: {result.duration_seconds:.4f} seconds")
    
    if result.total_processed > 0:
        throughput = result.total_processed / max(result.duration_seconds, 0.001)
        print(f"Throughput: {throughput:.0f} items/second")
    
    return 0 if result else 1


if __name__ == "__main__":
    exit(main())
