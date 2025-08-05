import pandas as pd
import numpy as np
import requests
import logging
from datetime import datetime
import uuid
import csv
import os
from nelson_rules import AnomalyDetector
from chart_config import CHART_PARAMETERS

# Logging
logging.basicConfig(level=logging.INFO, filename='dashboard.log', filemode='a',
                    format='%(asctime)s - %(levelname)s - %(message)s')

# Config
MACHINE_DATA_URL = "https://api-prod.akebono-astra.co.id/p1/machine/get-machine-data/6"
TYPE_RUNNING_URL = "https://api-prod.akebono-astra.co.id/p1/machine/get-type-running/6"
CSV_FILE = "alert_history.csv"
MAX_DATA_POINTS = 20  # minimal 15 untuk rule 7

# Init CSV
if not os.path.exists(CSV_FILE):
    with open(CSV_FILE, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["Timestamp", "Title", "Rule", "Time", "Value"])

def fetch_api_data():
    """Fetch current type and machine data if type == '650 A'."""
    headers = {"Content-Type": "application/json"}
    current_type = "Unknown"
    
    try:
        type_response = requests.get(TYPE_RUNNING_URL, headers=headers)
        type_response.raise_for_status()
        type_data = type_response.json()
        current_type = type_data.get("data", "Unknown")
        logging.info(f"Fetched current type: {current_type}")
    except Exception as e:
        logging.error(f"Type API error: {e}")
        return None

    if current_type != "650 A":
        logging.info("Skipping machine data fetch (type != 650 A)")
        output = {
            "current_type": current_type,
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "alerts": []
        }
        for param in CHART_PARAMETERS:
            output[param] = []
        return output

    try:
        data_response = requests.get(MACHINE_DATA_URL, headers=headers)
        data_response.raise_for_status()
        machine_data = data_response.json()
        logging.info("Fetched machine data successfully")
        return process_data(machine_data, current_type)
    except Exception as e:
        logging.error(f"Machine data API error: {e}")
        output = {
            "current_type": current_type,
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "alerts": []
        }
        for param in CHART_PARAMETERS:
            output[param] = []
        return output

def process_data(api_data, current_type):
    """Process data and return dictionary with structure compatible to dashboard."""
    detector = AnomalyDetector()  # Gunakan kelas dari nelson.py

    if not api_data or current_type != "650 A":
        return {
            "current_type": current_type,
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "piston_data": [],
            "seal_data": []
        }

    if isinstance(api_data, dict) and "data" in api_data:
        api_data = api_data["data"]

    data_store = {}
    alerts = []

    for item in api_data:
        title = item.get("title")
        data_list = item.get("data", [])

        # Hanya proses parameter yang dibutuhkan
        if title not in CHART_PARAMETERS or not data_list:
            continue

        df = pd.DataFrame(data_list)
        
        # Handle missing columns
        required_columns = ["value", "minLimit", "maxLimit", "category"]
        if not all(col in df.columns for col in required_columns):
            logging.warning(f"Missing required columns in {title} data")
            continue
            
        # Konversi tipe data
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
        df["minLimit"] = pd.to_numeric(df["minLimit"], errors="coerce")
        df["maxLimit"] = pd.to_numeric(df["maxLimit"], errors="coerce")
        
        if "category" in df.columns:
            df["category"] = df["category"].astype(str).str.replace(".", ":", regex=False)
            
        df = df.dropna(subset=["value", "minLimit", "maxLimit", "category"])

        if df.empty:
            continue

        df = df.drop_duplicates(subset=["category"])
        df = df.tail(MAX_DATA_POINTS)  # Ambil data terbaru

        try:
            mean = df["value"].mean()
            sigma = df["value"].std() if len(df) > 1 else 0
            
            if sigma > 0:  # Hanya proses jika ada variasi data
                # Terapkan Nelson Rules
                df = detector.apply_rules(df, mean, sigma)

                # Deteksi anomali
                rule_columns = [col for col in df.columns if col.startswith('Rule')]
                if rule_columns:
                    # Tambahkan kolom AnyRule untuk menandai semua anomali
                    df['AnyRule'] = df[rule_columns].max(axis=1)
                    
                    # Catat semua pelanggaran aturan
                    for rule in rule_columns:
                        violations = df[df[rule] == 1]
                        for _, row in violations.iterrows():
                            alert = {
                                "id": str(uuid.uuid4()),
                                "title": title,
                                "rule": rule,
                                "time": row["category"],
                                "value": row["value"],
                                "mean": mean,
                                "sigma": sigma
                            }
                            alerts.append(alert)
                            
                            # Log ke CSV
                            try:
                                with open(CSV_FILE, 'a', newline='') as f:
                                    writer = csv.writer(f)
                                    writer.writerow([
                                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                        title, 
                                        rule, 
                                        alert["time"], 
                                        alert["value"],
                                        mean,
                                        sigma
                                    ])
                            except Exception as e:
                                logging.error(f"Error writing to CSV: {e}")
        except Exception as e:
            logging.error(f"Error processing {title} data: {e}")
            continue

        # Simpan data untuk output
        data_store[title] = df.to_dict('records')

    # Build output dict for all charts
    output = {
        "current_type": current_type,
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "alerts": alerts
    }
    for param in CHART_PARAMETERS:
        output[param] = data_store.get(param, [])
    return output

def clear_alerts():
    """Clear the alert history CSV file."""
    try:
        with open(CSV_FILE, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["Timestamp", "Title", "Rule", "Time", "Value", "Mean", "Sigma"])
        logging.info("Alert history cleared")
        return True
    except Exception as e:
        logging.error(f"Error clearing alert history: {e}")
        return False