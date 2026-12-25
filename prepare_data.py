
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd

DATA = Path(__file__).resolve().parent / "data"
CATALOG_URL = "https://zenodo.org/api/records/21628415/files/classified_sources.csv/content"
TAP_URL = "https://tap.alerce.online/tap/sync"
API_URL = "https://api.alerce.online/ztf/v1"
SEED = 42


def download(url, timeout=50):
    request = Request(url, headers={"User-Agent": "Nova educational astronomy project"})
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def get_photometry(ids):
    valid = [oid for oid in ids if isinstance(oid, str)
             and oid.startswith("ZTF") and oid.isalnum()]
    if not valid:
        return pd.DataFrame()
    values = ",".join("'" + oid + "'" for oid in valid)
    query = ("SELECT oid,mjd,fid,isdiffpos,magpsf,sigmapsf "
             "FROM ztf.detection WHERE oid IN (" + values +
             ") AND fid IN (1,2) AND isdiffpos=1")
    parameters = {"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv",
                  "MAXREC": 200000, "QUERY": query}
    result = pd.read_csv(BytesIO(download(TAP_URL + "?" + urlencode(parameters))))
    if "oid" not in result.columns or len(result) >= 200000:
        raise ValueError("Photometry query did not return a complete table.")
    return result


def prepare():
    DATA.mkdir(exist_ok=True)
    catalog = pd.read_csv(BytesIO(download(CATALOG_URL)))
    sn = catalog[catalog["classification"].str.startswith(("SN", "SLSN"), na=False)]
    agn = catalog[catalog["classification"] == "AGN"]
    count = min(800, len(sn), len(agn))
    sample = pd.concat([sn.sample(count, random_state=SEED),
                        agn.sample(count, random_state=SEED)])
    sample = sample[["ZTF_ID", "RA", "DEC", "classification"]].copy()
    sample.columns = ["oid", "ra", "dec", "original_class"]
    sample["label"] = sample["original_class"].apply(
        lambda label: "AGN" if label == "AGN" else "Supernova")
    ids = sample["oid"].tolist()
    batches = [ids[i:i + 80] for i in range(0, len(ids), 80)]
    print(f"Downloading observations for {len(ids)} catalog objects...", flush=True)
    frames = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, frame in enumerate(pool.map(get_photometry, batches), start=1):
            frames.append(frame)
            print(f"Photometry batch {i}/{len(batches)}: {len(frame):,} observations",
                  flush=True)
    observations = pd.concat(frames, ignore_index=True)
    observations = observations.drop_duplicates()
    sample.to_csv(DATA / "labels.csv", index=False)
    observations.to_csv(DATA / "observations.csv.gz", index=False, compression="gzip")
    print(f"Saved {len(sample):,} labels and {len(observations):,} observations.")


if __name__ == "__main__":
    prepare()
