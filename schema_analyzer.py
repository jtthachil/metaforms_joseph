import json
import re
from typing import Dict, List, Set, Tuple, Any
from dataclasses import dataclass
from enum import Enum

class ComplexityLevel(Enum):
    SIMPLE = "simple"       # Basic schemas, direct extraction
    MODERATE = "moderate"   # Some nesting, chunked processing
    COMPLEX = "complex"     # Deep nesting, multi-stage processing
    EXTREME = "extreme"     # Very complex, hierarchical processing

@dataclass
class SchemaMetrics:
    max_nesting_depth: int
    total_fields: int
    array_fields: int
    object_fields: int
    enum_fields: int
    pattern_fields: int
    required_fields: int
    total_enum_values: int
    schema_size_kb: float
    complexity_score: float
    complexity_level: ComplexityLevel

class SchemaAnalyzer:
    """
    Analyzes JSON schemas to determine processing complexity and optimal strategies.
    """
    
    def __init__(self):
        self.complexity_thresholds = {
            ComplexityLevel.SIMPLE: 0.2,
            ComplexityLevel.MODERATE: 0.5,
            ComplexityLevel.COMPLEX: 0.8,
            ComplexityLevel.EXTREME: 1.0
        }
    
    def analyze_schema(self, schema: Dict[str, Any]) -> SchemaMetrics:
        """
        Analyze a JSON schema and return complexity metrics.
        """
        schema_str = json.dumps(schema, indent=2)
        schema_size_kb = len(schema_str.encode('utf-8')) / 1024
        
        # Initialize counters
        max_depth = 0
        total_fields = 0
        array_fields = 0
        object_fields = 0
        enum_fields = 0
        pattern_fields = 0
        required_fields = 0
        total_enum_values = 0
        
        # Recursive analysis
        def analyze_node(node: Any, current_depth: int = 0) -> None:
            nonlocal max_depth, total_fields, array_fields, object_fields
            nonlocal enum_fields, pattern_fields, required_fields, total_enum_values
            
            max_depth = max(max_depth, current_depth)
            
            if isinstance(node, dict):
                # Count required fields
                if 'required' in node and isinstance(node['required'], list):
                    required_fields += len(node['required'])
                
                # Analyze properties
                if 'properties' in node:
                    total_fields += len(node['properties'])
                    for prop_name, prop_def in node['properties'].items():
                        analyze_node(prop_def, current_depth + 1)
                
                # Check for array items
                if 'items' in node:
                    array_fields += 1
                    analyze_node(node['items'], current_depth + 1)
                
                # Check for nested objects
                if 'type' in node:
                    if node['type'] == 'object' and current_depth > 0:
                        object_fields += 1
                    elif node['type'] == 'array':
                        array_fields += 1
                
                # Check for enums
                if 'enum' in node:
                    enum_fields += 1
                    if isinstance(node['enum'], list):
                        total_enum_values += len(node['enum'])
                
                # Check for patterns
                if 'pattern' in node:
                    pattern_fields += 1
                
                # Check definitions
                if 'definitions' in node:
                    for def_name, def_value in node['definitions'].items():
                        analyze_node(def_value, current_depth)
                
                # Handle $ref and other schema constructs
                for key, value in node.items():
                    if key not in ['properties', 'items', 'definitions', 'required', 'type', 'enum', 'pattern']:
                        if isinstance(value, (dict, list)):
                            analyze_node(value, current_depth)
            
            elif isinstance(node, list):
                for item in node:
                    analyze_node(item, current_depth)
        
        analyze_node(schema)
        
        # Calculate complexity score (0.0 to 1.0)
        complexity_score = self._calculate_complexity_score(
            max_depth, total_fields, array_fields, object_fields,
            enum_fields, pattern_fields, total_enum_values, schema_size_kb
        )
        
        # Determine complexity level
        complexity_level = self._determine_complexity_level(complexity_score)
        
        return SchemaMetrics(
            max_nesting_depth=max_depth,
            total_fields=total_fields,
            array_fields=array_fields,
            object_fields=object_fields,
            enum_fields=enum_fields,
            pattern_fields=pattern_fields,
            required_fields=required_fields,
            total_enum_values=total_enum_values,
            schema_size_kb=schema_size_kb,
            complexity_score=complexity_score,
            complexity_level=complexity_level
        )
    
    def _calculate_complexity_score(self, max_depth: int, total_fields: int,
                                   array_fields: int, object_fields: int,
                                   enum_fields: int, pattern_fields: int,
                                   total_enum_values: int, schema_size_kb: float) -> float:
        """
        Calculate a normalized complexity score (0.0 to 1.0).
        """
        # Weighted scoring system
        depth_score = min(max_depth / 10.0, 1.0) * 0.25
        field_score = min(total_fields / 200.0, 1.0) * 0.20
        array_score = min(array_fields / 50.0, 1.0) * 0.15
        object_score = min(object_fields / 100.0, 1.0) * 0.15
        enum_score = min(total_enum_values / 1000.0, 1.0) * 0.15
        size_score = min(schema_size_kb / 100.0, 1.0) * 0.10
        
        total_score = (depth_score + field_score + array_score + 
                      object_score + enum_score + size_score)
        
        return min(total_score, 1.0)
    
    def _determine_complexity_level(self, score: float) -> ComplexityLevel:
        """
        Determine complexity level based on score.
        """
        if score <= self.complexity_thresholds[ComplexityLevel.SIMPLE]:
            return ComplexityLevel.SIMPLE
        elif score <= self.complexity_thresholds[ComplexityLevel.MODERATE]:
            return ComplexityLevel.MODERATE
        elif score <= self.complexity_thresholds[ComplexityLevel.COMPLEX]:
            return ComplexityLevel.COMPLEX
        else:
            return ComplexityLevel.EXTREME
    
    def get_processing_strategy(self, metrics: SchemaMetrics) -> Dict[str, Any]:
        """
        Determine the optimal processing strategy based on schema metrics.
        """
        strategies = {
            ComplexityLevel.SIMPLE: {
                "approach": "direct_extraction",
                "chunk_size": None,
                "max_iterations": 1,
                "confidence_threshold": 0.8,
                "use_schema_guidance": True,
                "parallel_processing": False,
                "estimated_calls": 1
            },
            ComplexityLevel.MODERATE: {
                "approach": "chunked_processing", 
                "chunk_size": 50,
                "max_iterations": 2,
                "confidence_threshold": 0.75,
                "use_schema_guidance": True,
                "parallel_processing": True,
                "estimated_calls": "2-4"
            },
            ComplexityLevel.COMPLEX: {
                "approach": "hierarchical_processing",
                "chunk_size": 30,
                "max_iterations": 3,
                "confidence_threshold": 0.7,
                "use_schema_guidance": True,
                "parallel_processing": True,
                "estimated_calls": "3-6"
            },
            ComplexityLevel.EXTREME: {
                "approach": "multi_stage_processing",
                "chunk_size": 20,
                "max_iterations": 5,
                "confidence_threshold": 0.65,
                "use_schema_guidance": True,
                "parallel_processing": True,
                "estimated_calls": "5-10"
            }
        }
        
        return strategies[metrics.complexity_level]
    
    def print_analysis(self, metrics: SchemaMetrics) -> str:
        """
        Generate a human-readable analysis report.
        """
        strategy = self.get_processing_strategy(metrics)
        
        report = f"""
Schema Complexity Analysis
==========================

Schema Metrics:
- Maximum Nesting Depth: {metrics.max_nesting_depth}
- Total Fields: {metrics.total_fields}
- Array Fields: {metrics.array_fields}
- Object Fields: {metrics.object_fields}
- Enum Fields: {metrics.enum_fields} (Total Values: {metrics.total_enum_values})
- Pattern Fields: {metrics.pattern_fields}
- Required Fields: {metrics.required_fields}
- Schema Size: {metrics.schema_size_kb:.1f} KB

Complexity Assessment:
- Complexity Score: {metrics.complexity_score:.2f} / 1.00
- Complexity Level: {metrics.complexity_level.value.upper()}

Recommended Processing Strategy:
- Approach: {strategy['approach']}
- Estimated Model Calls: {strategy['estimated_calls']}
- Confidence Threshold: {strategy['confidence_threshold']}
- Max Iterations: {strategy['max_iterations']}
"""
        
        return report.strip()

# Test with the provided schemas
if __name__ == "__main__":
    analyzer = SchemaAnalyzer()
    
    # Test with resume schema
    with open('docs/convert your resume to this schema.json', 'r') as f:
        resume_schema = json.load(f)
    
    print("Analyzing Resume Schema...")
    resume_metrics = analyzer.analyze_schema(resume_schema)
    print(analyzer.print_analysis(resume_metrics))
    print("\n" + "="*50 + "\n")
    
    # Test with paper citations schema  
    with open('docs/paper citations_schema.json', 'r') as f:
        citations_schema = json.load(f)
    
    print("Analyzing Paper Citations Schema...")
    citations_metrics = analyzer.analyze_schema(citations_schema)
    print(analyzer.print_analysis(citations_metrics))
    print("\n" + "="*50 + "\n")
    
    # Test with GitHub Actions schema
    with open('docs/github_actions_schema.json', 'r') as f:
        github_schema = json.load(f)
    
    print("Analyzing GitHub Actions Schema...")
    github_metrics = analyzer.analyze_schema(github_schema)  
    print(analyzer.print_analysis(github_metrics)) 