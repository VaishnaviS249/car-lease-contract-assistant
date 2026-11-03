import requests
import logging

logger = logging.getLogger(__name__)

def get_vehicle_details(vin: str):
    """
    Looks up vehicle make, model, year from the NHTSA API.
    Uses short connect and read timeouts so it never blocks if offline.
    """
    if not vin or len(str(vin)) != 17:
        return {}

    url = f"https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/{vin}?format=json"
    try:
        response = requests.get(url, timeout=(2, 2))
        data = response.json()
        if "Results" in data and len(data["Results"]) > 0:
            results = data['Results'][0]
            make = results.get("Make")
            model = results.get("Model")
            year = results.get("ModelYear")
            if make and model:
                return {
                    "make": make,
                    "model": model,
                    "year": year,
                    "body_class": results.get("BodyClass"),
                }
    except Exception as e:
        logger.debug(f"NHTSA Lookup Notice: {e}")
    return {}
