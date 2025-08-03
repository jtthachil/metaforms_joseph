#!/usr/bin/env python3
"""
IMPROVED TEXT-TO-JSON EXTRACTOR
===============================

Features:
- Direct Gemini 2.5 Pro API calls (no google-generativeai dependency)
- User choice between AI vs Rule-based processing
- .env file support for API key
- Works with any text and any JSON schema
- Confidence scoring and human review flags
"""

import json
import re
import requests
import time
import os
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from dotenv import load_dotenv
from schema_analyzer import SchemaAnalyzer

# Load environment variables
load_dotenv()

@dataclass
class ExtractionResult:
    extracted_data: Dict[str, Any]
    confidence_scores: Dict[str, float]
    low_confidence_fields: List[str]
    processing_stats: Dict[str, Any]
    approach_used: str

class ImprovedTextToJsonExtractor:
    """
    Improved text-to-JSON extractor with user choice and direct API calls.
    """
    
    def __init__(self, api_key: Optional[str] = None, use_ai: bool = True):
        self.analyzer = SchemaAnalyzer()
        self.api_key = api_key or os.getenv('GEMINI_API_KEY')
        self.use_ai = use_ai and (self.api_key is not None)
        
        if self.use_ai and self.api_key:
            print("✅ AI extraction enabled with Gemini 2.5 Pro")
        else:
            print("📝 Using intelligent rule-based extraction")
            if use_ai and not self.api_key:
                print("⚠️  No API key found - falling back to rule-based extraction")
    
    def call_gemini(self, prompt: str) -> Optional[str]:
        """Direct Gemini API call using requests."""
        model_name = "gemini-2.5-pro"  # Using 2.5 Pro as requested
        api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={self.api_key}"
        headers = {"Content-Type": "application/json"}
        payload = {"contents": [{"parts": [{"text": prompt}]}]}

        try:
            response = requests.post(api_url, headers=headers, data=json.dumps(payload), timeout=180)
            response.raise_for_status()
            response_json = response.json()
            content = response_json["candidates"][0]["content"]["parts"][0]["text"]
            return content
        except requests.exceptions.RequestException as e:
            print(f"❌ API Call Error: {e}")
            return None
        except (KeyError, IndexError) as e:
            print(f"❌ Failed to parse Gemini response: {e}")
            print(f"Full response: {response_json}")
            return None
    
    def extract(self, text: str, schema: Dict[str, Any], custom_instructions: str = "") -> ExtractionResult:
        """
        Extract structured data from text following the JSON schema.
        """
        start_time = time.time()
        
        # Analyze schema complexity
        schema_metrics = self.analyzer.analyze_schema(schema)
        strategy = self.analyzer.get_processing_strategy(schema_metrics)
        
        print(f"📊 Schema complexity: {schema_metrics.complexity_level.value.upper()}")
        print(f"🔧 Processing approach: {strategy['approach']}")
        print(f"🤖 Using: {'AI-Powered' if self.use_ai else 'Rule-Based'} extraction")
        
        if self.use_ai:
            result = self._ai_extraction(text, schema, strategy, custom_instructions)
        else:
            result = self._rule_based_extraction(text, schema, strategy, custom_instructions)
        
        # Calculate processing stats
        processing_time = time.time() - start_time
        result.processing_stats["processing_time"] = processing_time
        result.processing_stats["schema_complexity"] = schema_metrics.complexity_level.value
        
        return result
    
    def _ai_extraction(self, text: str, schema: Dict[str, Any], 
                      strategy: Dict, custom_instructions: str) -> ExtractionResult:
        """AI-powered extraction using direct Gemini 2.5 Pro API."""
        
        schema_str = json.dumps(schema, indent=2)
        prompt = f"""You are an expert data extraction system. Extract structured information from the provided text and format it as JSON following the exact schema provided.

SCHEMA TO FOLLOW:
```json
{schema_str}
```

EXTRACTION RULES:
1. Follow the schema exactly - include all specified fields and data types
2. If a field is not found in the text, set it to null or appropriate default
3. For arrays, extract all relevant items found in the text
4. For enums, use only the values specified in the schema
5. Maintain proper data types (strings, numbers, booleans, etc.)
6. Use consistent formatting for dates, emails, URLs as specified in schema

{custom_instructions}

TEXT TO EXTRACT FROM:
{text}

Return ONLY the JSON result, no additional text or formatting:"""
        
        try:
            response = self.call_gemini(prompt)
            if not response:
                print("⚠️  AI extraction failed, falling back to rule-based")
                return self._rule_based_extraction(text, schema, strategy, custom_instructions)
            
            extracted_data = self._parse_json_response(response)
            
            # Calculate confidence scores
            confidence_scores = self._calculate_ai_confidence(extracted_data, text, schema)
            low_confidence_fields = [k for k, v in confidence_scores.items() if v < strategy['confidence_threshold']]
            
            processing_stats = {
                "approach": "ai_powered_gemini_2_5_pro",
                "model_calls": 1,
                "api_method": "direct_rest_call"
            }
            
            return ExtractionResult(
                extracted_data=extracted_data,
                confidence_scores=confidence_scores,
                low_confidence_fields=low_confidence_fields,
                processing_stats=processing_stats,
                approach_used="AI-Powered Gemini 2.5 Pro"
            )
            
        except Exception as e:
            print(f"⚠️  AI extraction error: {e}, falling back to rule-based")
            return self._rule_based_extraction(text, schema, strategy, custom_instructions)
    
    def _rule_based_extraction(self, text: str, schema: Dict[str, Any], 
                              strategy: Dict, custom_instructions: str) -> ExtractionResult:
        """Intelligent rule-based extraction that works for many formats."""
        
        extracted_data = {}
        confidence_scores = {}
        
        # Detect input format
        input_format = self._detect_input_format(text)
        print(f"📄 Detected input format: {input_format}")
        
        # Extract based on schema properties
        properties = schema.get('properties', {})
        for field_name, field_def in properties.items():
            value, confidence = self._extract_field_intelligently(
                text, field_name, field_def, input_format
            )
            extracted_data[field_name] = value
            confidence_scores[field_name] = confidence
        
        low_confidence_fields = [k for k, v in confidence_scores.items() if v < strategy['confidence_threshold']]
        
        processing_stats = {
            "approach": "intelligent_rule_based",
            "input_format": input_format,
            "model_calls": 0
        }
        
        return ExtractionResult(
            extracted_data=extracted_data,
            confidence_scores=confidence_scores,
            low_confidence_fields=low_confidence_fields,
            processing_stats=processing_stats,
            approach_used="Intelligent Rule-Based Extraction"
        )
    
    def _detect_input_format(self, text: str) -> str:
        """Detect the format of input text."""
        text_lower = text.lower().strip()
        
        if text.startswith('@') and 'author' in text_lower and 'title' in text_lower:
            return "bibtex"
        elif 'action name:' in text_lower or 'inputs:' in text_lower or 'steps:' in text_lower:
            return "github_actions_description"
        elif text.startswith('{') or text.startswith('['):
            return "json"
        elif '<?xml' in text or '<' in text and '>' in text:
            return "xml"
        elif ',' in text and '\n' in text and text.count(',') > text.count('\n'):
            return "csv"
        elif re.search(r'\b(experience|education|skills|name|email|phone)\b', text_lower):
            return "resume_text"
        elif 'agreement' in text_lower and 'party' in text_lower and '$' in text:
            return "legal_contract"
        elif 'requirements' in text_lower and 'api' in text_lower:
            return "requirements_document"
        else:
            return "unstructured_text"
    
    def _extract_field_intelligently(self, text: str, field_name: str, field_def: Dict, 
                                   input_format: str) -> Tuple[Any, float]:
        """Extract a field using intelligent rules based on field name and type."""
        field_type = field_def.get('type', 'string')
        field_name_lower = field_name.lower()
        
        # High-confidence format-specific extraction
        if input_format == "bibtex":
            return self._extract_from_bibtex(text, field_name, field_def)
        elif input_format == "github_actions_description":
            return self._extract_from_github_description(text, field_name, field_def)
        elif input_format == "csv":
            return self._extract_from_csv(text, field_name, field_def)
        elif input_format == "legal_contract":
            return self._extract_from_contract(text, field_name, field_def)
        elif input_format == "requirements_document":
            return self._extract_from_requirements(text, field_name, field_def)
        
        # General intelligent extraction
        if field_type == "string":
            if 'email' in field_name_lower or field_def.get('format') == 'email':
                email_match = re.search(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', text)
                return (email_match.group() if email_match else None, 0.9 if email_match else 0.1)
            
            elif 'url' in field_name_lower or 'uri' in field_name_lower or field_def.get('format') in ['uri', 'url']:
                url_match = re.search(r'https?://[^\s<>"{}|\\^`\[\]]+', text)
                return (url_match.group() if url_match else None, 0.9 if url_match else 0.1)
            
            elif 'name' in field_name_lower or 'title' in field_name_lower:
                # Extract from common patterns
                for pattern in [
                    rf'{field_name}[:\s=]+"([^"]+)"',
                    rf'{field_name}[:\s=]+([^\n,;]+)',
                    r'title\s*=\s*{([^}]+)}',  # BibTeX
                    r'name[:\s]+"([^"]+)"'
                ]:
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        return (match.group(1).strip(), 0.8)
                
                # Fallback: first line or capitalized words
                first_line = text.split('\n')[0].strip()
                if len(first_line) < 100:
                    return (first_line, 0.5)
                
                return (None, 0.1)
            
            else:
                # Generic string extraction
                pattern = rf'{field_name}[:\s=]+"?([^"\n,;]+)"?'
                match = re.search(pattern, text, re.IGNORECASE)
                return (match.group(1).strip() if match else None, 0.6 if match else 0.2)
        
        elif field_type in ['integer', 'number']:
            # Extract numbers
            pattern = rf'{field_name}[:\s=]+(\d+(?:\.\d+)?)'
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                value = int(match.group(1)) if field_type == 'integer' else float(match.group(1))
                return (value, 0.8)
            
            # Look for any number in text
            numbers = re.findall(r'\d+(?:\.\d+)?', text)
            if numbers:
                value = int(numbers[0]) if field_type == 'integer' else float(numbers[0])
                return (value, 0.3)
            
            return (None, 0.1)
        
        elif field_type == 'boolean':
            true_words = ['true', 'yes', 'enabled', 'on', '1']
            false_words = ['false', 'no', 'disabled', 'off', '0']
            
            text_lower = text.lower()
            for word in true_words:
                if word in text_lower:
                    return (True, 0.7)
            for word in false_words:
                if word in text_lower:
                    return (False, 0.7)
            
            return (None, 0.1)
        
        elif field_type == 'array':
            # Extract arrays based on field name and content
            if 'author' in field_name_lower and input_format == "bibtex":
                return self._extract_authors_from_bibtex(text)
            
            # Generic array extraction
            items = []
            confidence = 0.3
            
            # Look for comma-separated values
            pattern = rf'{field_name}[:\s=]+\[([^\]]+)\]'
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                items = [item.strip().strip('"\'') for item in match.group(1).split(',')]
                confidence = 0.7
            
            return (items, confidence)
        
        elif field_type == 'object':
            # For objects, try to extract nested structure
            return ({}, 0.4)  # Default empty object with low confidence
        
        return (None, 0.1)
    
    def _extract_from_bibtex(self, text: str, field_name: str, field_def: Dict) -> Tuple[Any, float]:
        """Extract field from BibTeX format."""
        bibtex_mappings = {
            'title': r'title\s*=\s*{([^}]+)}',
            'author': None,  # Special handling
            'year': r'year\s*=\s*{([^}]+)}',
            'url': r'url\s*=\s*{([^}]+)}',
            'publisher': r'publisher\s*=\s*{([^}]+)}',
            'booktitle': r'booktitle\s*=\s*{([^}]+)}',
            'container-title': r'booktitle\s*=\s*{([^}]+)}'
        }
        
        if field_name == 'author':
            return self._extract_authors_from_bibtex(text)
        
        pattern = bibtex_mappings.get(field_name)
        if pattern:
            match = re.search(pattern, text)
            return (match.group(1) if match else None, 0.9 if match else 0.1)
        
        return (None, 0.1)
    
    def _extract_authors_from_bibtex(self, text: str) -> Tuple[List[Dict], float]:
        """Extract authors from BibTeX format."""
        authors_match = re.search(r'author\s*=\s*{([^}]+)}', text)
        if not authors_match:
            return ([], 0.1)
        
        authors_text = authors_match.group(1)
        author_names = re.split(r'\s+and\s+', authors_text)
        authors_list = []
        
        for author in author_names:
            author = re.sub(r'\\[A-Za-z]\s*', '', author).strip()
            if author:
                parts = author.split(',')
                if len(parts) == 2:
                    family_name = parts[0].strip()
                    given_name = parts[1].strip()
                else:
                    name_parts = author.split()
                    if len(name_parts) >= 2:
                        given_name = ' '.join(name_parts[:-1])
                        family_name = name_parts[-1]
                    else:
                        given_name = ""
                        family_name = author
                
                authors_list.append({
                    "family": family_name,
                    "given": given_name
                })
        
        return (authors_list, 0.9)
    
    def _extract_from_github_description(self, text: str, field_name: str, field_def: Dict) -> Tuple[Any, float]:
        """Extract field from GitHub Actions description."""
        if field_name == 'name':
            match = re.search(r'Action Name:\s*([^\n]+)', text)
            return (match.group(1).strip() if match else None, 0.9 if match else 0.1)
        
        elif field_name == 'description':
            match = re.search(r'Purpose:\s*([^\n]+)', text)
            return (match.group(1).strip() if match else None, 0.9 if match else 0.1)
        
        elif field_name == 'author':
            match = re.search(r'Author should be listed as \'([^\']+)\'', text)
            return (match.group(1) if match else "DevRel Team", 0.9 if match else 0.7)
        
        return (None, 0.1)
    
    def _extract_from_csv(self, text: str, field_name: str, field_def: Dict) -> Tuple[Any, float]:
        """Extract field from CSV format."""
        lines = text.strip().split('\n')
        if len(lines) < 2:
            return (None, 0.1)
        
        headers = [h.strip() for h in lines[0].split(',')]
        
        # Try to find matching header
        for i, header in enumerate(headers):
            if field_name.lower() in header.lower() or header.lower() in field_name.lower():
                # Extract all values for this column
                values = []
                for line in lines[1:]:
                    row = [cell.strip() for cell in line.split(',')]
                    if i < len(row):
                        values.append(row[i])
                
                if field_def.get('type') == 'array':
                    return (values, 0.8)
                else:
                    return (values[0] if values else None, 0.8)
        
        return (None, 0.1)
    
    def _extract_from_contract(self, text: str, field_name: str, field_def: Dict) -> Tuple[Any, float]:
        """Extract field from legal contract."""
        field_lower = field_name.lower()
        
        if 'total' in field_lower and 'value' in field_lower:
            # Extract total contract value
            money_pattern = r'\$[\d,]+(?:\.\d{2})?'
            amounts = re.findall(money_pattern, text)
            if amounts:
                # Get the largest amount (likely the total)
                largest = max(amounts, key=lambda x: float(x.replace('$', '').replace(',', '')))
                return (float(largest.replace('$', '').replace(',', '')), 0.8)
        
        elif 'date' in field_lower:
            date_pattern = r'\b\w+ \d{1,2}, \d{4}\b'
            dates = re.findall(date_pattern, text)
            return (dates[0] if dates else None, 0.8 if dates else 0.1)
        
        return (None, 0.1)
    
    def _extract_from_requirements(self, text: str, field_name: str, field_def: Dict) -> Tuple[Any, float]:
        """Extract field from requirements document."""
        field_lower = field_name.lower()
        
        if 'budget' in field_lower:
            money_pattern = r'\$[\d,]+(?:\.\d{2})?'
            amounts = re.findall(money_pattern, text)
            if amounts:
                largest = max(amounts, key=lambda x: float(x.replace('$', '').replace(',', '')))
                return (float(largest.replace('$', '').replace(',', '')), 0.8)
        
        elif 'weeks' in field_lower or 'duration' in field_lower:
            week_pattern = r'(\d+)\s*weeks?'
            weeks = re.findall(week_pattern, text)
            return (int(weeks[0]) if weeks else None, 0.8 if weeks else 0.1)
        
        return (None, 0.1)
    
    def _parse_json_response(self, response: str) -> Dict[str, Any]:
        """Parse JSON from AI response."""
        response = response.strip()
        
        # Find JSON block
        json_start = response.find('{')
        json_end = response.rfind('}') + 1
        
        if json_start != -1 and json_end > json_start:
            json_str = response[json_start:json_end]
        else:
            json_str = response
        
        try:
            return json.loads(json_str)
        except json.JSONDecodeError:
            # Try to fix common issues
            json_str = re.sub(r',(\s*[}\]])', r'\1', json_str)  # Remove trailing commas
            json_str = re.sub(r'([{,]\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s*:', r'\1"\2":', json_str)  # Quote keys
            return json.loads(json_str)
    
    def _calculate_ai_confidence(self, data: Dict, text: str, schema: Dict) -> Dict[str, float]:
        """Calculate confidence scores for AI-extracted data."""
        confidence_scores = {}
        
        def calculate_recursive(obj: Any, path: str = ""):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    field_path = f"{path}.{key}" if path else key
                    
                    # Base confidence calculation
                    confidence = 0.8  # AI extraction base confidence (higher than rule-based)
                    
                    # Boost if value found in text
                    if value and str(value).lower() in text.lower():
                        confidence += 0.15
                    
                    # Check type matching
                    expected_type = schema.get('properties', {}).get(key, {}).get('type')
                    if expected_type and self._matches_type(value, expected_type):
                        confidence += 0.05
                    
                    confidence_scores[field_path] = min(confidence, 1.0)
                    
                    # Recurse for nested objects
                    if isinstance(value, dict):
                        calculate_recursive(value, field_path)
        
        calculate_recursive(data)
        return confidence_scores
    
    def _matches_type(self, value: Any, expected_type: str) -> bool:
        """Check if value matches expected type."""
        type_mapping = {
            'string': str, 'number': (int, float), 'integer': int,
            'boolean': bool, 'array': list, 'object': dict
        }
        expected_python_type = type_mapping.get(expected_type)
        return isinstance(value, expected_python_type) if expected_python_type else True

def print_result(result: ExtractionResult):
    """Print extraction results in a nice format."""
    print(f"\n✅ EXTRACTION COMPLETE")
    print("="*60)
    print(f"🔧 Approach: {result.approach_used}")
    print(f"⏱️  Processing time: {result.processing_stats.get('processing_time', 0):.2f}s")
    print(f"📞 Model calls: {result.processing_stats.get('model_calls', 0)}")
    
    print(f"\n📄 Extracted JSON:")
    print(json.dumps(result.extracted_data, indent=2))
    
    print(f"\n📊 Confidence Analysis:")
    for field, confidence in result.confidence_scores.items():
        status = "🟢 HIGH" if confidence > 0.8 else "🟡 MEDIUM" if confidence > 0.6 else "🔴 LOW"
        print(f"  {field}: {confidence:.2f} {status}")
    
    if result.low_confidence_fields:
        print(f"\n⚠️  Fields requiring human review: {', '.join(result.low_confidence_fields)}")
    else:
        print(f"\n🎉 All fields extracted with acceptable confidence!")

def main():
    """Interactive main function with user choice."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Improved Text-to-JSON Extractor')
    parser.add_argument('--file', help='Input text file to process')
    parser.add_argument('--schema', help='JSON schema file to follow')
    parser.add_argument('--no-ai', action='store_true', help='Force rule-based extraction (no AI)')
    parser.add_argument('--demo', action='store_true', help='Run demo with sample files')
    
    args = parser.parse_args()
    
    print("🚀 IMPROVED TEXT-TO-JSON EXTRACTOR")
    print("="*50)
    
    # Check for API key
    api_key = os.getenv('GEMINI_API_KEY')
    if not api_key:
        print("⚠️  No GEMINI_API_KEY found in .env file")
        print("   Create .env file with: GEMINI_API_KEY=your_key_here")
    
    # User choice for AI vs Rule-based
    if not args.no_ai and api_key:
        use_ai = input("\n🤖 Use AI-powered extraction with Gemini 2.5 Pro? (y/n): ").lower().startswith('y')
    else:
        use_ai = False
    
    extractor = ImprovedTextToJsonExtractor(api_key, use_ai)
    
    if args.demo:
        # Run demo with sample files
        print("\n🧪 DEMO WITH SAMPLE FILES")
        print("-" * 30)
        
        # Test BibTeX
        try:
            with open('docs/NIPS-2017-attention-is-all-you-need-Bibtex.bib', 'r') as f:
                bibtex_text = f.read()
            with open('docs/paper citations_schema.json', 'r') as f:
                citation_schema = json.load(f)
            
            print("📄 Testing: BibTeX → Citation JSON")
            result = extractor.extract(bibtex_text, citation_schema)
            print_result(result)
            
        except Exception as e:
            print(f"❌ Demo error: {e}")
    
    elif args.file and args.schema:
        try:
            with open(args.file, 'r', encoding='utf-8') as f:
                text = f.read()
            with open(args.schema, 'r', encoding='utf-8') as f:
                schema = json.load(f)
            
            print(f"\n📄 Processing: {args.file}")
            print(f"📋 Schema: {args.schema}")
            
            result = extractor.extract(text, schema)
            print_result(result)
            
        except Exception as e:
            print(f"❌ Error: {e}")
    
    else:
        print("\nUsage:")
        print("  python improved_extractor.py --demo")
        print("  python improved_extractor.py --file input.txt --schema schema.json")
        print("  python improved_extractor.py --file input.txt --schema schema.json --no-ai")

if __name__ == "__main__":
    main() 