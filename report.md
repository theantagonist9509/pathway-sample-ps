# Report

# Task 1: Deploying Pathway on Docker

- I already had Docker installed.
- Upon building, `Dockerfile` fetches Pathways's image from Docker Hub, and sets up Python with the `pathway` package from `requirements.txt`.
- Upon running, `test.py` is executed, which processes a dummy stream and dumps it into a CSV file.

# Task 3: KYC Checker

## Features
- ✨ Uses OCR for image format documents.
- ✨ Automatically detects document type (e.g., Aadhaar, PAN, Passport, Driving Licence).
- ✨ Detects missing, malformed attributes w.r.t. inferred document type.
- ✨ Cross-verifies attributes requiring uniqueness accross documents.
- ✨ Uses either exact, or fuzzy matching based on the attribute.
- ✨ Clusters documents for each attribute so that the clusters are internally consistent, with multiple clusters indicating value discrepancies.
- ✨ Outputs in a user-friendly format.

## Building

- First, ensure you have the following installed:  
    - [uv](https://github.com/astral-sh/uv)
    - [Tesseract OCR](https://github.com/tesseract-ocr/tesseract)

- Then, run `uv sync` to fetch all the Python dependencies.

## Usage

- `Usage: python kyc.py [--debug] <document_directory>`
- Sample documents are provided within `sample-docs/`, which contains a mix of image and text formats.
- The corresponding output (or debug output) is dumped in `sample-output.txt` (or `sample-debug-output.txt`).

![sample-output.png](task-3/sample-output.png)

## Working

- The checker is entirely contained within the `kyc.py` script, which processes the documents in a multi-step fashion.
- OCR
    - Uses Tesseract OCR to extract text from image-based documents.

- Classification
    - Classifies documents into types (e.g., Aadhaar, PAN, Passport, Driving Licence) using an LLM-based prompt.

- Extraction
    - Extracts attributes from the document content using LLM-based prompts, with flexible interpretation of attribute names.

- Self Verification
    - Verifies extracted attributes against predefined schemas using regex patterns.

- Cross Verification
    - Performs global consistency checks for attributes requiring uniqueness across documents (e.g., name, DOB, gender).
    - Uses fuzzy matching for attributes like name and address, and exact matching for attributes like DOB and gender.

- Candidate Filtering
    - Extracts candidates for cross-verification from the processed documents.

- Candidate Clustering
    - Groups candidates into clusters based on similarity (using exact or fuzzy matching) and identifies discrepancies if multiple clusters exist.

## Limitations & Possible Improvements

- LLM-based classification is slow and resource-intensive.
    - Suggestion: Fine-tune a BERT model for faster and more efficient classification.

- Naive LLM-based extraction may have sub-optimal performance for documents with many attributes.
    - Suggestions:
        - Implement prompt caching and query one attribute at a time to improve speed and accuracy.
        - Enable greater parallelism if hardware resources are available.
        - Use citations for large documents via tool-calling or post-retrieval methods.

- Fuzzy string matching requires careful fine-tuning.
    - Suggestion: Use a dataset to tune hyperparameters for better accuracy.

- Due to time constraints (this submission was made within a day), further optimizations and refinements could not be implemented.