"""Rebuild the bundled examples from the original gravitr R data.
Run with Python + rdata and GDAL's ogr2ogr:
    python build_examples.py /path/to/gravitr /path/to/examples.gpkg
Only required for development; NOT used by plugin users.
"""
import datetime
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import rdata


def value(v):
    if pd.isna(v):
        return None
    if isinstance(v, np.generic):
        v = v.item()
    return None if isinstance(v, float) and not math.isfinite(v) else v


def make_collection(df, name):
    features = []
    attrs = [c for c in df.columns if c != "GEOMETRY"]
    for i, (_, row) in enumerate(df.iterrows(), 1):
        properties = {c: value(row[c]) for c in attrs}
        if name == "ratio_map":
            if properties["dt_situation"] is not None:
                properties["dt_situation"] = (datetime.date(1970,1,1) + datetime.timedelta(days=properties["dt_situation"])).isoformat()
            coords = [[np.asarray(ring).tolist() for ring in polygon] for polygon in row["GEOMETRY"]]
            geom = {"type":"MultiPolygon","coordinates":coords}
        else:
            properties["example_id"] = f"{name}_{i:04d}"
            geom = {"type":"Point","coordinates":[properties["x"],properties["y"]]}
        features.append({"type":"Feature","properties":properties,"geometry":geom})
    return {"type":"FeatureCollection","features":features,
            "crs":{"type":"name","properties":{"name":"EPSG:31370"}}}


def main():
    source, dst = Path(sys.argv[1]), Path(sys.argv[2])
    if dst.exists():
        raise FileExistsError(dst)
    with tempfile.TemporaryDirectory() as tmp:
        for i,name in enumerate(("supply","demand","ratio_map")):
            df=rdata.read_rda(source/"data"/(name+".rda"))[name]
            json_path=Path(tmp)/(name+".geojson")
            json_path.write_text(json.dumps(make_collection(df,name), ensure_ascii=False, allow_nan=False),encoding="utf-8")
            cmd=["ogr2ogr","-f","GPKG"]
            if i:
                cmd.append("-update")
            cmd += [str(dst),str(json_path),"-nln",name,"-a_srs","EPSG:31370"]
            subprocess.run(cmd,check=True)
            print(name,len(df))


if __name__=="__main__":
    main()
