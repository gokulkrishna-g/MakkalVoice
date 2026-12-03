"""Inspect all existing downloaded datasets in the workspace without modifying originals."""
from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET
from pypdf import PdfReader
import openpyxl
import pandas as pd
import geopandas as gpd

ROOT = Path(__file__).resolve().parent.parent

def inspect_pdfs():
    print("=== PDF DOCUMENTS ===")
    for p in sorted(ROOT.glob("tn-pwd-*.pdf")):
        reader = PdfReader(str(p))
        n_pages = len(reader.pages)
        sample_text = []
        for idx in range(min(3, n_pages)):
            txt = (reader.pages[idx].extract_text() or "").strip()
            if txt:
                sample_text.append(f"[p{idx+1}] " + " ".join(txt.split())[:350])
        meta = reader.metadata or {}
        print(f"\nFile: {p.name} | Pages: {n_pages} | Size: {p.stat().st_size:,} bytes")
        print(f"Metadata: title={meta.get('/Title')}, author={meta.get('/Author')}, creator={meta.get('/Creator')}")
        if sample_text:
            print("Extracted text sample:")
            for s in sample_text:
                print(" ", s)
        else:
            print("Extracted text sample: <NONE - scanned image PDF>")

def inspect_kml():
    print("\n=== KML WARD BOUNDARIES ===")
    kml_path = ROOT / "3111f6d4-f8db-44c2-a608-61c975e9b744.kml"
    gdf = gpd.read_file(str(kml_path), driver="KML")
    print(f"Shape: {gdf.shape}, CRS: {gdf.crs}")
    print("Columns:", list(gdf.columns))
    print("Bounds:", gdf.total_bounds)
    print("Nulls per column:\n", gdf.isna().sum().to_dict())
    print("Invalid geometries:", (~gdf.geometry.is_valid).sum())
    if "zone" in gdf.columns:
        print("Zones:", gdf["zone"].value_counts(dropna=False).to_dict())
    print(gdf.head(3).drop(columns=["geometry"]).to_string())

def inspect_excel():
    print("\n=== LAYER LIST EXCEL ===")
    wb = openpyxl.load_workbook(ROOT / "Layer List.xlsx", read_only=True)
    print("Sheets:", wb.sheetnames)
    df = pd.read_excel(ROOT / "Layer List.xlsx")
    print("Shape:", df.shape)
    print("Columns:", list(df.columns))
    print("Nulls:", df.isna().sum().to_dict())
    print("Unique themes:", df["theme"].nunique(), df["theme"].value_counts().head(10).to_dict())
    print("Unique departments:", df["department"].nunique())

def inspect_bmc():
    print("\n=== MUMBAI BMC ZIP ===")
    zpath = ROOT / "mumbai-nagar-seva-bmc-civic-complaint-resolution-2018-2024.zip"
    with zipfile.ZipFile(zpath) as zf:
        with zf.open("bmc_train.csv") as f:
            df = pd.read_csv(f, nrows=50000)
        print("Sampled 50k rows from bmc_train.csv")
        print("Complaint categories:", df["complaint_category"].value_counts().to_dict())
        print("Departments assigned:", df["department_assigned"].value_counts().to_dict())
        print("Complaint statuses:", df["complaint_status"].value_counts().to_dict())
        print("Estimated cost INR summary:", df["estimated_cost_inr"].describe().to_dict())
        print("Num reassignments value counts:", df["num_reassignments"].value_counts().sort_index().to_dict())

if __name__ == "__main__":
    inspect_pdfs()
    inspect_kml()
    inspect_excel()
    inspect_bmc()
