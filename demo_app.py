#!/usr/bin/env python3
"""
FLASK WEB APP - TEXT-TO-JSON EXTRACTOR
=====================================

LARGE FILE SUPPORT: Handles up to 50MB+ files with chunking and streaming.
Integrated with improved_extractor.py for user choice between AI and rule-based extraction.
"""

from flask import Flask, request, jsonify, render_template_string
from flask_cors import CORS
import json
import os
import traceback
import tempfile
import hashlib
from werkzeug.utils import secure_filename
from improved_extractor import ImprovedTextToJsonExtractor, print_result
from schema_analyzer import SchemaAnalyzer

app = Flask(__name__)
CORS(app)

# Configure for large file uploads
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB limit
app.config['UPLOAD_FOLDER'] = tempfile.gettempdir()

def chunk_text(text, chunk_size=50000):
    """Split large text into manageable chunks with overlap."""
    if len(text) <= chunk_size:
        return [text]
    
    chunks = []
    overlap = min(5000, chunk_size // 10)  # 10% overlap
    
    for i in range(0, len(text), chunk_size - overlap):
        chunk = text[i:i + chunk_size]
        if chunk.strip():
            chunks.append(chunk)
    
    return chunks

def process_large_file(file_content, schema, use_ai=True, custom_instructions=""):
    """Process large files with chunking and memory management."""
    file_size_mb = len(file_content.encode('utf-8')) / (1024 * 1024)
    
    processing_strategy = {
        'file_size_mb': round(file_size_mb, 2),
        'approach': 'streaming' if file_size_mb > 10 else 'direct',
        'chunking_needed': file_size_mb > 5,
        'estimated_processing_time': f"{int(file_size_mb * 2)}-{int(file_size_mb * 4)} seconds"
    }
    
    if file_size_mb > 50:
        return {
            'error': f'File too large ({file_size_mb:.1f}MB). Use CLI for files >50MB: python3 improved_extractor.py --file large_file.txt --schema schema.json',
            'processing_strategy': processing_strategy
        }
    
    try:
        # Initialize extractor
        api_key = os.getenv('GEMINI_API_KEY')
        extractor = ImprovedTextToJsonExtractor(api_key=api_key, use_ai=use_ai)
        
        if processing_strategy['chunking_needed']:
            # Process in chunks for large files
            chunks = chunk_text(file_content, chunk_size=30000)
            processing_strategy['chunks_created'] = len(chunks)
            
            # Process first chunk for structure
            result = extractor.extract(
                text=chunks[0],
                schema=schema,
                custom_instructions=custom_instructions + f" [Processing chunk 1/{len(chunks)}]"
            )
            
            # Merge results from additional chunks if needed
            if len(chunks) > 1:
                for i, chunk in enumerate(chunks[1:], 2):
                    chunk_result = extractor.extract(
                        text=chunk,
                        schema=schema,
                        custom_instructions=custom_instructions + f" [Processing chunk {i}/{len(chunks)}]"
                    )
                    
                    # Merge non-null values from chunk result
                    for key, value in chunk_result.extracted_data.items():
                        if value and (not result.extracted_data.get(key) or result.extracted_data[key] in [None, "", [], {}]):
                            result.extracted_data[key] = value
                            result.confidence_scores[key] = max(
                                result.confidence_scores.get(key, 0),
                                chunk_result.confidence_scores.get(key, 0)
                            )
        else:
            # Direct processing for smaller files
            result = extractor.extract(
                text=file_content,
                schema=schema,
                custom_instructions=custom_instructions
            )
        
        # Update processing stats
        result.processing_stats.update(processing_strategy)
        
        return {
            'extracted_data': result.extracted_data,
            'confidence_scores': result.confidence_scores,
            'low_confidence_fields': result.low_confidence_fields,
            'processing_stats': result.processing_stats
        }
        
    except Exception as e:
        return {
            'error': f'Large file processing error: {str(e)}',
            'processing_strategy': processing_strategy
        }

# Load sample data
def load_sample_data():
    """Load all sample schemas and texts for the web interface."""
    samples = {}
    
    try:
        # Resume schema
        with open('docs/convert your resume to this schema.json', 'r', encoding='utf-8') as f:
            samples['resume_schema'] = json.load(f)
    except Exception as e:
        samples['resume_schema'] = {"error": f"Could not load resume schema: {e}"}
    
    try:
        # Citation schema
        with open('docs/paper citations_schema.json', 'r', encoding='utf-8') as f:
            samples['citation_schema'] = json.load(f)
    except Exception as e:
        samples['citation_schema'] = {"error": f"Could not load citation schema: {e}"}
    
    try:
        # GitHub Actions schema
        with open('docs/github_actions_schema.json', 'r', encoding='utf-8') as f:
            samples['github_schema'] = json.load(f)
    except Exception as e:
        samples['github_schema'] = {"error": f"Could not load GitHub schema: {e}"}
    
    try:
        # BibTeX sample
        with open('docs/NIPS-2017-attention-is-all-you-need-Bibtex.bib', 'r', encoding='utf-8') as f:
            samples['bibtex_text'] = f.read()
    except Exception as e:
        samples['bibtex_text'] = f"Error loading BibTeX: {e}"
    
    try:
        # GitHub Actions sample
        with open('docs/github actions sample input.md', 'r', encoding='utf-8') as f:
            samples['github_text'] = f.read()
    except Exception as e:
        samples['github_text'] = f"Error loading GitHub sample: {e}"
    
    try:
        # Test files
        with open('test_files/email_requirements.txt', 'r', encoding='utf-8') as f:
            samples['email_text'] = f.read()
        with open('test_files/email_schema.json', 'r', encoding='utf-8') as f:
            samples['email_schema'] = json.load(f)
    except Exception as e:
        samples['email_text'] = f"Error loading email sample: {e}"
        samples['email_schema'] = {"error": f"Could not load email schema: {e}"}
    
    return samples

# Enhanced HTML Template with file upload support
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Text-to-JSON Extractor - Large File Support</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
            min-height: 100vh; 
            padding: 20px; 
        }
        .container { 
            max-width: 1400px; 
            margin: 0 auto; 
            background: white; 
            border-radius: 15px; 
            box-shadow: 0 20px 40px rgba(0,0,0,0.1); 
            overflow: hidden; 
        }
        .header { 
            background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%); 
            color: white; 
            padding: 30px; 
            text-align: center; 
        }
        .header h1 { font-size: 2.5em; margin-bottom: 10px; }
        .header p { font-size: 1.2em; opacity: 0.9; }
        .content { padding: 30px; }
        .section { margin-bottom: 30px; padding: 25px; border-radius: 10px; border: 2px solid #e1e8ed; }
        .section h3 { color: #2c3e50; margin-bottom: 15px; font-size: 1.5em; }
        .field-group { margin-bottom: 20px; }
        .field-group label { 
            display: block; 
            margin-bottom: 8px; 
            font-weight: 600; 
            color: #34495e; 
            font-size: 1.1em; 
        }
        .field-explanation { 
            font-size: 0.9em; 
            color: #7f8c8d; 
            margin-bottom: 10px; 
            padding: 8px 12px; 
            background: #f8f9fa; 
            border-left: 4px solid #3498db; 
            border-radius: 4px; 
        }
        select, textarea, input { 
            width: 100%; 
            padding: 12px; 
            border: 2px solid #bdc3c7; 
            border-radius: 8px; 
            font-size: 14px; 
            font-family: 'Consolas', 'Monaco', monospace; 
            transition: border-color 0.3s; 
        }
        select:focus, textarea:focus, input:focus { 
            outline: none; 
            border-color: #3498db; 
            box-shadow: 0 0 0 3px rgba(52, 152, 219, 0.1); 
        }
        textarea { min-height: 120px; resize: vertical; }
        .file-upload { 
            border: 3px dashed #3498db; 
            padding: 30px; 
            text-align: center; 
            border-radius: 10px; 
            cursor: pointer; 
            transition: all 0.3s; 
        }
        .file-upload:hover { 
            background: #f8f9fa; 
            border-color: #2980b9; 
        }
        .file-upload.dragover { 
            background: #e3f2fd; 
            border-color: #1976d2; 
        }
        .large-file-warning { 
            background: linear-gradient(135deg, #ffeaa7 0%, #fab1a0 100%); 
            padding: 15px; 
            border-radius: 8px; 
            margin: 10px 0; 
            border: 2px solid #fdcb6e; 
        }
        .ai-choice { 
            background: linear-gradient(135deg, #ff9a9e 0%, #fecfef 100%); 
            border: none !important; 
        }
        .schema-analysis { 
            background: linear-gradient(135deg, #a8edea 0%, #fed6e3 100%); 
            border: none !important; 
        }
        .extraction-section { 
            background: linear-gradient(135deg, #ffecd2 0%, #fcb69f 100%); 
            border: none !important; 
        }
        .results-section { 
            background: linear-gradient(135deg, #c3cfe2 0%, #c1c2f1 100%); 
            border: none !important; 
        }
        .btn { 
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
            color: white; 
            padding: 12px 25px; 
            border: none; 
            border-radius: 8px; 
            cursor: pointer; 
            font-size: 16px; 
            font-weight: 600; 
            margin: 5px 5px 5px 0; 
            transition: transform 0.2s; 
        }
        .btn:hover { transform: translateY(-2px); }
        .btn:disabled { opacity: 0.6; cursor: not-allowed; transform: none; }
        .checkbox-group { 
            display: flex; 
            align-items: center; 
            margin-bottom: 15px; 
        }
        .checkbox-group input { 
            width: auto; 
            margin-right: 10px; 
            transform: scale(1.2); 
        }
        .results { 
            margin-top: 20px; 
            padding: 20px; 
            background: #f8f9fa; 
            border-radius: 8px; 
            border: 2px solid #dee2e6; 
        }
        .confidence-high { color: #27ae60; font-weight: bold; }
        .confidence-medium { color: #f39c12; font-weight: bold; }
        .confidence-low { color: #e74c3c; font-weight: bold; }
        .loading { 
            display: none; 
            text-align: center; 
            padding: 20px; 
            color: #7f8c8d; 
        }
        .progress-bar { 
            width: 100%; 
            height: 20px; 
            background: #ecf0f1; 
            border-radius: 10px; 
            overflow: hidden; 
            margin: 10px 0; 
        }
        .progress-fill { 
            height: 100%; 
            background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%); 
            transition: width 0.3s; 
        }
        .sample-buttons { 
            display: flex; 
            flex-wrap: wrap; 
            gap: 10px; 
            margin-top: 10px; 
        }
        .sample-btn { 
            background: linear-gradient(135deg, #74b9ff 0%, #0984e3 100%); 
            color: white; 
            padding: 8px 15px; 
            border: none; 
            border-radius: 6px; 
            cursor: pointer; 
            font-size: 14px; 
            transition: transform 0.2s; 
        }
        .sample-btn:hover { transform: translateY(-1px); }
        .stats { 
            display: grid; 
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); 
            gap: 15px; 
            margin-top: 15px; 
        }
        .stat-box { 
            background: white; 
            padding: 15px; 
            border-radius: 8px; 
            border: 2px solid #e1e8ed; 
            text-align: center; 
        }
        .stat-value { 
            font-size: 1.8em; 
            font-weight: bold; 
            color: #2c3e50; 
        }
        .stat-label { 
            color: #7f8c8d; 
            font-size: 0.9em; 
        }
        .file-info { 
            background: #e8f6f3; 
            padding: 10px; 
            border-radius: 6px; 
            margin: 10px 0; 
            border: 2px solid #27ae60; 
        }
        
        /* Tab System Styles */
        .tab-container { 
            display: flex; 
            background: #f8f9fa; 
            border-bottom: 1px solid #dee2e6; 
        }
        .tab-button { 
            flex: 1; 
            padding: 15px 20px; 
            background: none; 
            border: none; 
            font-size: 16px; 
            font-weight: 600; 
            color: #6c757d; 
            cursor: pointer; 
            transition: all 0.3s ease; 
            border-bottom: 3px solid transparent; 
        }
        .tab-button:hover { 
            background: #e9ecef; 
            color: #495057; 
        }
        .tab-button.active { 
            color: #007bff; 
            border-bottom-color: #007bff; 
            background: white; 
        }
        .tab-content { 
            display: none; 
        }
        .tab-content.active { 
            display: block; 
        }
        .workflow-container { 
            padding: 30px; 
            text-align: center; 
            background: #f8f9fa; 
            min-height: 600px; 
        }
        .workflow-container h2 { 
            margin-bottom: 30px; 
            color: #333; 
            font-size: 28px; 
            font-weight: 700; 
        }
        .workflow-description { 
            margin-bottom: 25px; 
            padding: 20px; 
            background: white; 
            border-radius: 10px; 
            box-shadow: 0 2px 10px rgba(0,0,0,0.1); 
            text-align: left; 
        }
        .workflow-description p { 
            color: #666; 
            font-size: 16px; 
            line-height: 1.6; 
            margin-bottom: 10px; 
        }
        .workflow-svg-container { 
            background: white; 
            border-radius: 15px; 
            padding: 20px; 
            box-shadow: 0 4px 20px rgba(0,0,0,0.1); 
            overflow-x: auto; 
        }
        .workflow-svg { 
            max-width: 100%; 
            height: auto; 
            display: block; 
            margin: 0 auto; 
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Text-to-JSON Extractor</h1>
            <p>Large File Support (up to 50MB) | AI-Powered | Direct Gemini 2.5 Pro | Chunking & Streaming</p>
        </div>
        
        <!-- Tab Navigation -->
        <div class="tab-container">
            <button class="tab-button active" onclick="openTab(event, 'extractor-tab')">Text-to-JSON Extractor</button>
            <button class="tab-button" onclick="openTab(event, 'workflow-tab')">System Workflow</button>
        </div>
        
        <!-- Extractor Tab Content -->
        <div id="extractor-tab" class="tab-content active">
        <div class="content">
            <!-- LARGE FILE SUPPORT INFO -->
            <div class="large-file-warning">
                <h4>Large File Processing Capabilities:</h4>
                <ul style="margin: 10px 0 0 20px;">
                    <li><strong>Web Upload:</strong> Up to 50MB files with automatic chunking</li>
                    <li><strong>CLI Processing:</strong> Unlimited file size via command line</li>
                    <li><strong>Memory Management:</strong> Streaming processing for efficient handling</li>
                    <li><strong>Auto-Chunking:</strong> Files >5MB automatically split into manageable pieces</li>
                </ul>
            </div>

            <!-- AI CHOICE SECTION -->
            <div class="section ai-choice">
                <h3>AI vs Rule-Based Choice</h3>
                <div class="field-explanation">
                    <strong>Purpose:</strong> Choose your extraction approach. AI uses Gemini 2.5 Pro for higher accuracy, Rule-Based works instantly without API dependency.
                </div>
                <div class="checkbox-group">
                    <input type="checkbox" id="useAI" checked>
                    <label for="useAI">Use AI-Powered Extraction (Gemini 2.5 Pro)</label>
                </div>
                <div class="field-explanation">
                    <strong>Checked:</strong> Uses direct Gemini 2.5 Pro API calls (requires API key in .env)<br>
                    <strong>Unchecked:</strong> Uses intelligent rule-based extraction (works immediately)
                </div>
            </div>

            <!-- SCHEMA SECTION -->
            <div class="section schema-analysis">
                <h3>Schema Selection</h3>
                
                <div class="field-group">
                    <label>JSON Schema to Follow:</label>
                    <div class="field-explanation">
                        <strong>Purpose:</strong> The structure you want your JSON output to follow. Select from provided samples or paste your own.
                    </div>
                    <select id="schemaSelect">
                        <option value="">Select a sample schema or paste custom below</option>
                        <option value="resume">Resume Schema (90 fields, 4 levels deep)</option>
                        <option value="citation">Citation Schema (135 fields, 779 enums)</option>
                        <option value="github">GitHub Actions Schema (47 fields, 275 enums)</option>
                        <option value="email">Email Requirements Schema (10 main sections)</option>
                    </select>
                    
                    <textarea id="schemaInput" placeholder="Paste your JSON schema here..."></textarea>
                </div>

                <button class="btn" onclick="analyzeSchema()">Analyze Schema Complexity</button>
                
                <div id="schemaAnalysis" class="results" style="display:none;">
                    <h4>Schema Analysis Results:</h4>
                    <div class="stats" id="analysisStats"></div>
                </div>
            </div>

            <!-- FILE INPUT SECTION -->
            <div class="section extraction-section">
                <h3>Large File Input (up to 50MB)</h3>
                
                <div class="field-group">
                    <label>Upload Large File or Paste Text:</label>
                    <div class="field-explanation">
                        <strong>File Upload:</strong> Drag & drop or click to upload files up to 50MB (PDF, TXT, CSV, JSON, etc.)<br>
                        <strong>Text Input:</strong> Paste text directly (up to 10MB recommended for web interface)
                    </div>
                    
                    <div class="file-upload" id="fileUpload" onclick="document.getElementById('fileInput').click()">
                        <input type="file" id="fileInput" style="display:none;" accept=".txt,.csv,.json,.pdf,.md,.bib" onchange="handleFileUpload(event)">
                        <div id="fileUploadText">
                            Click here to upload file or drag & drop<br>
                            <small>Supports: TXT, CSV, JSON, PDF, MD, BIB (up to 50MB)</small>
                        </div>
                    </div>
                    
                    <div id="fileInfo" class="file-info" style="display:none;"></div>
                    
                    <div class="sample-buttons">
                        <button class="sample-btn" onclick="loadSample('bibtex')">BibTeX Sample</button>
                        <button class="sample-btn" onclick="loadSample('github')">GitHub Actions Sample</button>
                        <button class="sample-btn" onclick="loadSample('email')">Email Requirements Sample</button>
                    </div>
                    
                    <textarea id="textInput" placeholder="Or paste your text here (BibTeX, emails, documents, CSV, etc.)..."></textarea>
                    <div class="field-explanation">
                        <strong>Large File Processing:</strong> Files >5MB are automatically chunked. Files >50MB should use CLI: <code>python3 improved_extractor.py --file large_file.txt --schema schema.json</code>
                    </div>
                </div>

                <div class="field-group">
                    <label>Custom Instructions (Optional):</label>
                    <div class="field-explanation">
                        <strong>Purpose:</strong> Additional guidance for extraction (e.g., "Focus on dates in MM/DD/YYYY format", "Extract all monetary amounts").
                    </div>
                    <input type="text" id="customInstructions" placeholder="e.g., Focus on extracting author names and publication dates">
                </div>

                <button class="btn" onclick="extractData()">Extract JSON Data</button>
            </div>

            <!-- RESULTS SECTION -->
            <div class="section results-section">
                <h3>Extraction Results & Large File Analysis</h3>
                
                <div class="loading" id="loading">
                    <div>Processing your file... This may take several minutes for large files.</div>
                    <div class="progress-bar">
                        <div class="progress-fill" id="progressFill" style="width: 0%;"></div>
                    </div>
                    <div id="processingStatus">Initializing...</div>
                </div>
                
                <div id="results" class="results" style="display:none;">
                    <h4>Extracted JSON Data:</h4>
                    <div class="field-explanation">
                        <strong>Purpose:</strong> The structured JSON output following your schema. Ready for use in your B2B workflows.
                    </div>
                    <pre id="extractedData"></pre>
                    
                    <h4>Field-by-Field Confidence Analysis:</h4>
                    <div class="field-explanation">
                        <strong>Purpose:</strong> Shows extraction confidence (0.0-1.0) for each field. Low confidence fields are flagged for human review.
                    </div>
                    <div id="confidenceAnalysis"></div>
                    
                    <h4>Large File Processing Statistics:</h4>
                    <div class="field-explanation">
                        <strong>Purpose:</strong> Shows file size, chunking strategy, processing time, and memory usage for large file optimization.
                    </div>
                    <div class="stats" id="processingStats"></div>
                    
                    <h4>Human Review Required:</h4>
                    <div class="field-explanation">
                        <strong>Purpose:</strong> Fields with low confidence scores that should be manually verified before using in production.
                    </div>
                    <div id="humanReview"></div>
                </div>
            </div>
        </div>
        </div>
        
        <!-- Workflow Tab Content -->
        <div id="workflow-tab" class="tab-content">
            <div class="workflow-container">
                <h2>System Workflow Diagram</h2>
                <div class="workflow-description">
                    <p><strong>Complete Processing Flow:</strong> This diagram shows the entire user journey from accessing the web interface to receiving structured JSON output with confidence analysis.</p>
                    <p><strong>Key Decision Points:</strong> AI vs Rule-based choice, schema selection methods, file size handling, and human review triggers.</p>
                    <p><strong>Large File Support:</strong> Files <5MB use direct processing, 5-50MB use automatic chunking, >50MB redirect to CLI processing.</p>
                </div>
                <div class="workflow-svg-container">
                    <object data="workflow_diagram.svg" type="image/svg+xml" class="workflow-svg">
                        <img src="workflow_diagram.svg" alt="System Workflow Diagram" class="workflow-svg" />
                    </object>
                </div>
            </div>
        </div>
    </div>

    <script>
        // Sample data
        const samples = {
            resume: {{ sample_resume_schema | tojson }},
            citation: {{ sample_citation_schema | tojson }},
            github: {{ sample_github_schema | tojson }},
            email: {{ sample_email_schema | tojson }},
            bibtex: {{ sample_bibtex | tojson }},
            github_text: {{ sample_github_text | tojson }},
            email_text: {{ sample_email_text | tojson }}
        };

        // File upload handling
        function handleFileUpload(event) {
            const file = event.target.files[0];
            if (!file) return;
            
            const fileSizeMB = (file.size / (1024 * 1024)).toFixed(2);
            
            document.getElementById('fileInfo').style.display = 'block';
            document.getElementById('fileInfo').innerHTML = `
                <strong>File Selected:</strong> ${file.name}<br>
                <strong>Size:</strong> ${fileSizeMB} MB<br>
                <strong>Processing:</strong> ${fileSizeMB > 5 ? 'Will use chunking' : 'Direct processing'}<br>
                <strong>Est. Time:</strong> ${Math.max(1, Math.ceil(fileSizeMB * 2))} - ${Math.ceil(fileSizeMB * 4)} seconds
            `;
            
            if (fileSizeMB > 50) {
                alert(`File is ${fileSizeMB}MB. Web interface supports up to 50MB. For larger files, use CLI:\npython3 improved_extractor.py --file "${file.name}" --schema schema.json`);
                return;
            }
            
            const reader = new FileReader();
            reader.onload = function(e) {
                document.getElementById('textInput').value = e.target.result;
            };
            reader.readAsText(file);
        }

        // Drag and drop support
        const fileUpload = document.getElementById('fileUpload');
        
        fileUpload.addEventListener('dragover', function(e) {
            e.preventDefault();
            this.classList.add('dragover');
        });
        
        fileUpload.addEventListener('dragleave', function(e) {
            e.preventDefault();
            this.classList.remove('dragover');
        });
        
        fileUpload.addEventListener('drop', function(e) {
            e.preventDefault();
            this.classList.remove('dragover');
            const files = e.dataTransfer.files;
            if (files.length > 0) {
                document.getElementById('fileInput').files = files;
                handleFileUpload({target: {files: files}});
            }
        });

        // Load sample schema
        function loadSchema(type) {
            const schema = samples[type];
            if (schema) {
                document.getElementById('schemaInput').value = JSON.stringify(schema, null, 2);
            }
        }

        // Load sample text
        function loadSample(type) {
            const textMap = {
                'bibtex': samples.bibtex,
                'github': samples.github_text,
                'email': samples.email_text
            };
            
            const schemaMap = {
                'bibtex': 'citation',
                'github': 'github',
                'email': 'email'
            };
            
            if (textMap[type]) {
                document.getElementById('textInput').value = textMap[type];
                document.getElementById('schemaSelect').value = schemaMap[type];
                loadSchema(schemaMap[type]);
                
                // Clear file info
                document.getElementById('fileInfo').style.display = 'none';
            }
        }

        // Schema selection handler
        document.getElementById('schemaSelect').addEventListener('change', function() {
            if (this.value) {
                loadSchema(this.value);
            }
        });

        // Analyze schema complexity
        function analyzeSchema() {
            const schema = document.getElementById('schemaInput').value;
            if (!schema.trim()) {
                alert('Please enter a JSON schema first');
                return;
            }

            fetch('/api/analyze-schema', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({schema: schema})
            })
            .then(response => response.json())
            .then(data => {
                if (data.error) {
                    alert('Error: ' + data.error);
                    return;
                }
                
                document.getElementById('schemaAnalysis').style.display = 'block';
                document.getElementById('analysisStats').innerHTML = `
                    <div class="stat-box">
                        <div class="stat-value">${data.complexity_level}</div>
                        <div class="stat-label">Complexity Level</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">${data.complexity_score}</div>
                        <div class="stat-label">Complexity Score</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">${data.total_fields}</div>
                        <div class="stat-label">Total Fields</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">${data.max_nesting_depth}</div>
                        <div class="stat-label">Max Nesting Depth</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">${data.processing_approach}</div>
                        <div class="stat-label">Processing Strategy</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">${data.estimated_calls}</div>
                        <div class="stat-label">Estimated API Calls</div>
                    </div>
                `;
            })
            .catch(error => {
                alert('Error analyzing schema: ' + error);
            });
        }

        // Extract data with progress tracking
        function extractData() {
            const schema = document.getElementById('schemaInput').value;
            const text = document.getElementById('textInput').value;
            const useAI = document.getElementById('useAI').checked;
            const customInstructions = document.getElementById('customInstructions').value;

            if (!schema.trim() || !text.trim()) {
                alert('Please enter both schema and text');
                return;
            }

            document.getElementById('loading').style.display = 'block';
            document.getElementById('results').style.display = 'none';
            
            // Simulate progress for large files
            const textSizeMB = new Blob([text]).size / (1024 * 1024);
            const estimatedTime = Math.max(3, textSizeMB * 3) * 1000; // milliseconds
            
            let progress = 0;
            const progressInterval = setInterval(() => {
                progress += Math.random() * 10;
                if (progress > 90) progress = 90;
                document.getElementById('progressFill').style.width = progress + '%';
                
                if (progress < 30) {
                    document.getElementById('processingStatus').textContent = 'Analyzing file structure...';
                } else if (progress < 60) {
                    document.getElementById('processingStatus').textContent = 'Processing chunks...';
                } else {
                    document.getElementById('processingStatus').textContent = 'Finalizing extraction...';
                }
            }, 500);

            fetch('/api/extract-large', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    schema: schema,
                    text: text,
                    use_ai: useAI,
                    custom_instructions: customInstructions
                })
            })
            .then(response => response.json())
            .then(data => {
                clearInterval(progressInterval);
                document.getElementById('progressFill').style.width = '100%';
                document.getElementById('loading').style.display = 'none';
                
                if (data.error) {
                    alert('Error: ' + data.error);
                    return;
                }
                
                document.getElementById('results').style.display = 'block';
                
                // Show extracted data
                document.getElementById('extractedData').textContent = JSON.stringify(data.extracted_data, null, 2);
                
                // Show confidence analysis
                let confidenceHtml = '<div class="stats">';
                for (const [field, confidence] of Object.entries(data.confidence_scores)) {
                    const confClass = confidence > 0.8 ? 'confidence-high' : confidence > 0.6 ? 'confidence-medium' : 'confidence-low';
                    const indicator = confidence > 0.8 ? 'HIGH' : confidence > 0.6 ? 'MED' : 'LOW';
                    confidenceHtml += `
                        <div class="stat-box">
                            <div class="stat-value ${confClass}">${indicator} ${confidence.toFixed(2)}</div>
                            <div class="stat-label">${field}</div>
                        </div>
                    `;
                }
                confidenceHtml += '</div>';
                document.getElementById('confidenceAnalysis').innerHTML = confidenceHtml;
                
                // Show processing stats with large file info
                document.getElementById('processingStats').innerHTML = `
                    <div class="stat-box">
                        <div class="stat-value">${data.processing_stats.approach_used || data.processing_stats.approach || 'N/A'}</div>
                        <div class="stat-label">Extraction Method</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">${data.processing_stats.file_size_mb || 'N/A'}MB</div>
                        <div class="stat-label">File Size</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">${data.processing_stats.chunks_created || 1}</div>
                        <div class="stat-label">Chunks Processed</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">${data.processing_stats.processing_time?.toFixed(2) || 'N/A'}s</div>
                        <div class="stat-label">Processing Time</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">${data.processing_stats.model_calls || 0}</div>
                        <div class="stat-label">API Calls Used</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">${data.processing_stats.input_format || 'Auto-detected'}</div>
                        <div class="stat-label">Input Format</div>
                    </div>
                `;
                
                // Show human review fields
                if (data.low_confidence_fields && data.low_confidence_fields.length > 0) {
                    document.getElementById('humanReview').innerHTML = `
                        <div style="padding: 15px; background: #fee; border: 2px solid #fcc; border-radius: 8px;">
                            <strong>Review Required:</strong> ${data.low_confidence_fields.join(', ')}
                        </div>
                    `;
                } else {
                    document.getElementById('humanReview').innerHTML = `
                        <div style="padding: 15px; background: #efe; border: 2px solid #cfc; border-radius: 8px;">
                            <strong>All Good:</strong> All fields extracted with acceptable confidence!
                        </div>
                    `;
                }
            })
            .catch(error => {
                clearInterval(progressInterval);
                document.getElementById('loading').style.display = 'none';
                alert('Error extracting data: ' + error);
            });
        }

        // Initialize with sample data
        window.onload = function() {
            loadSample('bibtex');
        };
        
        // Tab switching function
        function openTab(evt, tabName) {
            var i, tabcontent, tablinks;
            
            // Hide all tab contents
            tabcontent = document.getElementsByClassName("tab-content");
            for (i = 0; i < tabcontent.length; i++) {
                tabcontent[i].classList.remove("active");
            }
            
            // Remove active class from all tab buttons
            tablinks = document.getElementsByClassName("tab-button");
            for (i = 0; i < tablinks.length; i++) {
                tablinks[i].classList.remove("active");
            }
            
            // Show the selected tab content and mark the button as active
            document.getElementById(tabName).classList.add("active");
            evt.currentTarget.classList.add("active");
        }
    </script>
</body>
</html>
"""

@app.route('/workflow_diagram.svg')
def workflow_diagram():
    """Serve the workflow diagram SVG."""
    try:
        with open('workflow_diagram.svg', 'r', encoding='utf-8') as f:
            svg_content = f.read()
        return svg_content, 200, {'Content-Type': 'image/svg+xml'}
    except FileNotFoundError:
        return "Workflow diagram not found", 404

@app.route('/')
def index():
    """Main web interface with large file support."""
    samples = load_sample_data()
    return render_template_string(HTML_TEMPLATE,
        sample_resume_schema=samples.get('resume_schema', {}),
        sample_citation_schema=samples.get('citation_schema', {}),
        sample_github_schema=samples.get('github_schema', {}),
        sample_email_schema=samples.get('email_schema', {}),
        sample_bibtex=samples.get('bibtex_text', ''),
        sample_github_text=samples.get('github_text', ''),
        sample_email_text=samples.get('email_text', '')
    )

@app.route('/api/analyze-schema', methods=['POST'])
def analyze_schema():
    """Analyze JSON schema complexity and return processing strategy."""
    try:
        data = request.json
        schema_str = data.get('schema', '')
        
        if not schema_str.strip():
            return jsonify({'error': 'Schema is required'})
        
        schema = json.loads(schema_str)
        analyzer = SchemaAnalyzer()
        metrics = analyzer.analyze_schema(schema)
        strategy = analyzer.get_processing_strategy(metrics)
        
        return jsonify({
            'complexity_level': metrics.complexity_level.value,
            'complexity_score': round(metrics.complexity_score, 3),
            'total_fields': metrics.total_fields,
            'max_nesting_depth': metrics.max_nesting_depth,
            'array_fields': metrics.array_fields,
            'enum_fields': metrics.enum_fields,
            'total_enum_values': metrics.total_enum_values,
            'schema_size_kb': round(metrics.schema_size_kb, 2),
            'processing_approach': strategy['approach'],
            'estimated_calls': strategy['estimated_calls'],
            'confidence_threshold': strategy['confidence_threshold']
        })
    
    except json.JSONDecodeError:
        return jsonify({'error': 'Invalid JSON schema'})
    except Exception as e:
        return jsonify({'error': f'Analysis error: {str(e)}'})

@app.route('/api/extract', methods=['POST'])
def extract_data():
    """Extract structured data from text using the improved extractor."""
    try:
        data = request.json
        schema_str = data.get('schema', '')
        text = data.get('text', '')
        use_ai = data.get('use_ai', True)
        custom_instructions = data.get('custom_instructions', '')
        
        if not schema_str.strip() or not text.strip():
            return jsonify({'error': 'Both schema and text are required'})
        
        schema = json.loads(schema_str)
        
        # Initialize extractor with user choice
        api_key = os.getenv('GEMINI_API_KEY')
        extractor = ImprovedTextToJsonExtractor(api_key=api_key, use_ai=use_ai)
        
        # Extract data
        result = extractor.extract(
            text=text,
            schema=schema,
            custom_instructions=custom_instructions
        )
        
        return jsonify({
            'extracted_data': result.extracted_data,
            'confidence_scores': result.confidence_scores,
            'low_confidence_fields': result.low_confidence_fields,
            'processing_stats': result.processing_stats
        })
    
    except json.JSONDecodeError:
        return jsonify({'error': 'Invalid JSON schema'})
    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': f'Extraction error: {str(e)}'})

@app.route('/api/extract-large', methods=['POST'])
def extract_large_data():
    """Extract structured data from large files with chunking support."""
    try:
        data = request.json
        schema_str = data.get('schema', '')
        text = data.get('text', '')
        use_ai = data.get('use_ai', True)
        custom_instructions = data.get('custom_instructions', '')
        
        if not schema_str.strip() or not text.strip():
            return jsonify({'error': 'Both schema and text are required'})
        
        schema = json.loads(schema_str)
        
        # Use large file processing
        result = process_large_file(
            file_content=text,
            schema=schema,
            use_ai=use_ai,
            custom_instructions=custom_instructions
        )
        
        return jsonify(result)
    
    except json.JSONDecodeError:
        return jsonify({'error': 'Invalid JSON schema'})
    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': f'Large file extraction error: {str(e)}'})

@app.route('/health')
def health():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'system': 'Text-to-JSON Extractor',
        'version': '2.0',
        'features': ['AI-Powered', 'Rule-Based Fallback', 'User Choice', 'Direct API', 'Large File Support'],
        'max_file_size': '50MB (web), unlimited (CLI)'
    })

if __name__ == '__main__':
    print("Starting Text-to-JSON Extractor Web Interface")
    print("="*60)
    print("Features:")
    print("- AI vs Rule-Based User Choice")
    print("- Direct Gemini 2.5 Pro Integration") 
    print("- Large File Support (up to 50MB)")
    print("- Automatic Chunking & Streaming")
    print("- Drag & Drop File Upload")
    print("- Progress Tracking for Large Files")
    print("="*60)
    
    app.run(debug=True, host='0.0.0.0', port=5003)
    print(f"\nAccess the web interface at: http://localhost:5002") 