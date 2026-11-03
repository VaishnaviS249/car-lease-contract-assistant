import re

def extract_vin_with_regex(text: str):
    """
    Extracts a 17-character Vehicle Identification Number (VIN) from text.
    Handles common OCR misinterpretations (O->0, I->1, Q->0) and checks
    both labeled VINs and isolated VIN patterns.
    """
    if not text:
        return None

    # Priority 1: Labeled VIN (e.g. VIN: 1HGCV1F18RA123456 or Chassis No: ...)
    labeled_pattern = r'(?:VIN|Vehicle Identification Number|Chassis No|Serial Number)[:\s#]*([A-HJ-NPR-Z0-9]{17})\b'
    labeled_match = re.search(labeled_pattern, text, re.IGNORECASE)
    if labeled_match:
        vin = labeled_match.group(1).upper()
        return vin.replace('O', '0').replace('I', '1').replace('Q', '0')

    # Priority 2: Standard 17-character alphanumeric string (strict VIN charset excluding I, O, Q)
    strict_pattern = r'\b[A-HJ-NPR-Z0-9]{17}\b'
    match = re.search(strict_pattern, text)
    if match:
        vin = match.group(0).upper()
        return vin.replace('O', '0').replace('I', '1').replace('Q', '0')

    # Priority 3: Looser 17-character pattern that might contain OCR errors like O, I, Q
    loose_pattern = r'\b[A-Z0-9]{17}\b'
    loose_match = re.search(loose_pattern, text)
    if loose_match:
        raw_vin = loose_match.group(0).upper()
        return raw_vin.replace('O', '0').replace('I', '1').replace('Q', '0')

    return None
