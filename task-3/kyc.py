import dateutil
import ollama
import os
import pytesseract
from PIL import Image
import rapidfuzz as rf
import re
import sys

if len(sys.argv) < 2 or len(sys.argv) > 3 or (len(sys.argv) == 3 and '--debug' not in sys.argv):
    print(f"Usage: python {sys.argv[0]} <document_directory> [--debug]")
    sys.exit(1)

if debug := ('--debug' in sys.argv):
    sys.argv.remove('--debug')

doc_dir = sys.argv[1]

# for colored terminal output
bold_red = '\x1b[1;31m'
bold_green = '\x1b[1;32m'
bold_yellow = '\x1b[1;33m'
bold_blue = '\x1b[1;34m'
reset = '\x1b[0m'

document_schemas = {
    "aadhaar": {
        "number": r"^\d{4} \d{4} \d{4}$",
        "name": r"^[A-Za-z ]+$",
        "dob": r"^\d{2}-\d{2}-\d{4}$",
        "gender": r"^(MALE|FEMALE|OTHER)$",
        "address": r".+"
    },
    "pan": {
        "number": r"^[A-Z]{5}\d{4}[A-Z]$",
        "name": r"^[A-Za-z ]+$",
        "fathers_name": r"^[A-Za-z ]+$",
        "dob": r"^\d{2}-\d{2}-\d{4}$"
    },
    "passport": {
        "number": r"^[A-Z]\d{7}$",
        "surname": r"^[A-Za-z]+$",
        "given_names": r"^[A-Za-z ]+$",
        "dob": r"^\d{2}/\d{2}/\d{4}$",
        "sex": r"^(M|F|O)$",
        "place_of_birth": r"^[A-Za-z]+$"
    },
    "dl": {
        "number": r"^[A-Z]{2}\d{10}$",
        "name": r"^[A-Za-z ]+$",
        "sdw_of": r"^[A-Za-z ]+$",
        "dob": r"^\d{2}-\d{2}-\d{4}$",
        "address": r".+",
        "valid_till": r"^\d{2}/\d{2}/\d{4}$"
    }
}

document_type_hints = {
    'pan': 'permanent account number',
    'dl': 'driving licence'
}

document_val_hints = {
    'aadhaar': {
        'number': '1234 5678 9012',
        'dob': '01-01-2000',
        'gender': 'MALE',
    },
    'pan': {
        'number': 'ABCDE1234F',
        'dob': '01-01-2000',
    },
    'passport': {
        'number': 'A1234567',
        'dob': '01/01/2000',
        'sex': 'M',
    },
    'dl': {
        'number': 'AB1234567890',
        'dob': '01-01-2000',
        'valid_till': '01/01/2040',
    }
}

def llm_query(prompt):
    messages = [{'role': 'user', 'content': prompt}]

    if debug:
        print(f'{bold_red}LLM PROMPT:{reset}\n{prompt}\n')
        print(f'{bold_red}LLM RESPONSE:{reset}')

    ret = ''
    for chunk in ollama.chat('llama3.2', options={'top_k': 1}, messages=messages, stream=True):
        ret += chunk['message']['content']
        if debug:
            print(chunk['message']['content'], end='', flush=True)

    if debug:
        print('\n')
    return ret

def classify_extract_verify(path):
    with open(path, 'r', encoding='utf-8') as f:
        if path.endswith('.txt'):
            content = f.read().strip()
        else:
            # pass to ocr
            img = Image.open(path)
            content = pytesseract.image_to_string(img)

    # classify
    hinted_types = [(f'{key} ({document_type_hints[key]})' if key in document_type_hints.keys() else key) for key in document_schemas.keys()]
    classify_prompt = (
        f"Classify this document as one of: {', '.join(hinted_types)}. "
        f"Respond with ONLY the type name (one of {', '.join(document_schemas.keys())}) in lowercase, NOTHING else.\n\nContent:\n{content}"
    )
    doc_type = llm_query(classify_prompt).strip().lower()

    if doc_type not in document_schemas:
        print(f"Unknown document type '{doc_type}' for file {filename}. Skipping.")
        return None

    schema = document_schemas[doc_type]
    attribute_names = list(schema.keys())

    # extract attributes
    hinted_dict = {key: document_val_hints[doc_type].get(key, '...') for key in attribute_names}
    extract_prompt = (
        f"Extract attribute values from the content. "
        f"Interpret attribute names in the content flexibly (e.g., 'number' could be 'No' or '<document type> No'). "
        f"Use exact values from the content; do not modify them. "
        f"Set missing attributes to None. "
        f"Return a Python dict with only the following attribute names as keys, e.g., {hinted_dict}. "
        f"Return ONLY the Python dict, NOTHING else.\n\n"
        f"Content:\n{content}"
    )
    extracted_str = llm_query(extract_prompt)

    try:
        extracted_dict = eval(extracted_str)  # TODO use ast.literal_eval for safety in production
    except Exception as e:
        print(f"Error parsing extracted dict for {filename}: {e}")
        return None

    # verify
    verification_results = {}
    for attr, regex_pattern in schema.items():
        value = extracted_dict.get(attr, None)
        if value is None:
            verification_results[attr] = "Missing"
        elif re.match(regex_pattern, value.strip()):
            verification_results[attr] = "Valid"
        else:
            verification_results[attr] = "Invalid"

    print(f'{bold_green}SELF VERIFICATION RESULT:{reset}')
    print(f"Processing {filename} (Type: {doc_type})")
    print(f"Extracted Data: {extracted_dict}")
    print(f"Verification Results: {verification_results}\n")

    return {'type': doc_type, 'extracted': extracted_dict, 'verification': verification_results}


# cross verification (globally unique fields)

# extract candidates
candidates = {
    'name': [],
    'dob': [],
    'gender': [],
    'fathers_name': [],
    'address': [],
}

for filename in os.listdir(doc_dir):
    filepath = os.path.join(doc_dir, filename)
    parsed = classify_extract_verify(filepath)
    if parsed is None:
        continue

    match parsed['type']:
        case 'aadhaar':
            for attr in ['name', 'gender', 'address']:
                if val := parsed['extracted'][attr]:
                    candidates[attr].append({'path': filepath, 'value': val})

            if dob := parsed['extracted']['dob']:
                candidates['dob'].append({'path': filepath, 'value': dateutil.parser.parse(dob, fuzzy=True).strftime('%d/%m/%Y')})

        case 'pan':
            for attr in ['name', 'fathers_name']:
                if val := parsed['extracted'][attr]:
                    candidates[attr].append({'path': filepath, 'value': val})

            if dob := parsed['extracted']['dob']:
                candidates['dob'].append({'path': filepath, 'value': dateutil.parser.parse(dob, fuzzy=True).strftime('%d/%m/%Y')})

        case 'passport':
            if (sur := parsed['extracted']['surname']) is not None and (giv := parsed['extracted']['given_names']) is not None:
                candidates['name'].append({'path': filepath, 'value': f"{giv} {sur}"})

            if dob := parsed['extracted']['dob']:
                candidates['dob'].append({'path': filepath, 'value': dateutil.parser.parse(dob, fuzzy=True).strftime('%d/%m/%Y')})

            if sex := parsed['extracted']['sex']:
                genders = {'M': 'MALE', 'F': 'FEMALE', 'O': 'OTHER'}
                candidates['gender'].append({'path': filepath, 'value': genders[sex]})

        case 'dl':
            for attr in ['name', 'address']:
                if val := parsed['extracted'][attr]:
                    candidates[attr].append({'path': filepath, 'value': val})

            if fathers_name := parsed['extracted']['sdw_of']:
                candidates['fathers_name'].append({'path': filepath, 'value': fathers_name})

            if dob := parsed['extracted']['dob']:
                candidates['dob'].append({'path': filepath, 'value': dateutil.parser.parse(dob, fuzzy=True).strftime('%d/%m/%Y')})

if debug:
    print(f'{bold_yellow}CROSS VERIFICATION CANDIDATES:{reset}')
    print(candidates)
    print('')

criteria = {
    'name': 'fuzzy',
    'dob': 'exact',
    'gender': 'exact',
    'fathers_name': 'fuzzy',
    'address': 'fuzzy',
}

# verify candidates
print(f'{bold_blue}CROSS VERIFICATION MISMATCHES:{reset}')

# for clustering
class UnionFind:
    def __init__(self, size):
        self.parent = list(range(size))
        self.rank = [0] * size

    def find(self, p):
        if self.parent[p] != p:
            self.parent[p] = self.find(self.parent[p])
        return self.parent[p]

    def union(self, p, q):
        root_p = self.find(p)
        root_q = self.find(q)
        if root_p == root_q:
            return False
        if self.rank[root_p] < self.rank[root_q]:
            self.parent[root_p] = root_q
        elif self.rank[root_p] > self.rank[root_q]:
            self.parent[root_q] = root_p
        else:
            self.parent[root_q] = root_p
            self.rank[root_p] += 1
        return True

for attr, vals in candidates.items():
    if len(vals) < 2:
        continue

    n = len(vals)
    uf = UnionFind(n)

    norms = [val['value'].strip().lower() for val in vals]

    match criteria[attr]:
        case 'exact':
            for i in range(n):
                for j in range(i + 1, n):
                    if norms[i] == norms[j]:
                        uf.union(i, j)

        case 'fuzzy':
            for i in range(n):
                for j in range(i + 1, n):
                    ratio = rf.fuzz.token_sort_ratio(norms[i], norms[j])
                    if ratio >= 80:
                        uf.union(i, j)

    clusters = {}
    for i in range(n):
        root = uf.find(i)
        if root not in clusters:
            clusters[root] = []
        clusters[root].append(vals[i])

    if len(clusters) > 1:
        print(f"'{attr}' has discrepancies across {len(clusters)} clusters:")
        for cluster_id, cluster in enumerate(clusters.values(), 1):
            print(f"Cluster {cluster_id}:")
            for item in cluster:
                print(f"  {item['path']}: {item['value']}")
            print("")
        print("")
