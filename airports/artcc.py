"""US Center frequencies from the FAA's 28-day NASR ARTCC Facilities file."""

import datetime
import os
import re
import zipfile
from collections import Counter
from pathlib import Path

import common

PAGE = "https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/"
BASE = "https://nfdc.faa.gov/webContent/28DaySub/"


def current(html, today):
    # The next subscription is also available, before the current one on the page.
    section = html.partition("<h2>Current</h2>")[2].partition("</ul>")[0]
    match = re.search(r"NASR_Subscription/(\d{4}-\d\d-\d\d)", section)
    if not match:
        raise ValueError("FAA current subscription not found")
    date = datetime.date.fromisoformat(match[1])
    if not 0 <= (today - date).days < 28:
        raise ValueError(f"FAA subscription out of date: {date}")
    return date


def degrees(field, hemispheres, limit):
    # AFF1 FF4S and FF5S: total arcseconds followed by the hemisphere.
    if not re.fullmatch(r"[0-9]{6}\.[0-9]{3}[" + hemispheres + "]", field):
        return None
    value = float(field[:-1]) / 3600
    if value <= limit:
        return value if field[-1] == hemispheres[0] else -value


def frequency(field):
    if not re.fullmatch(r"[0-9]{3}(?:\.[0-9]{1,3})?", field):
        return None
    mhz, _, fraction = field.partition(".")
    return int(mhz) * 1000 + int(fraction.ljust(3, "0"))


def facilities(lines, date):
    # Layout_Data/aff_rf.txt: each AFF1 starts a site, followed by its AFF2/3/4 records.
    header = None
    for line in lines:
        kind = line[:4]
        if len(line) != 254 or kind not in ("AFF1", "AFF2", "AFF3", "AFF4"):
            raise ValueError("unexpected FAA AFF record layout")
        if kind == "AFF1":
            if header:
                yield header, records
            if line[133:143] != date.strftime("%m/%d/%Y"):
                raise ValueError("wrong FAA effective date")
            header, records = line, []
            key = line[4:8] + line[48:78] + line[128:133]
        elif not header or line[4:43] != key:
            raise ValueError("FAA record without matching site")
        else:
            records.append(line)
    if header:
        yield header, records


def parse(lines, date):
    rows = common.Rows()
    skipped = Counter()
    for header, records in facilities(lines, date):
        center, site, facility = header[8:48].strip(), header[48:78].strip(), header[128:133].strip()
        ident = header[4:8].strip()
        lat = degrees(header[189:200], "NS", 90)
        lon = degrees(header[214:225], "EW", 180)
        # AFF has no operational status field. Check site and frequency remarks separately.
        inactive = any(re.search(r"\b(INACTIVE|DISCONTINUED)\b", r[47:247]) for r in records if r.startswith("AFF2"))
        excluded = {frequency(r[43:51].strip()) for r in records if r.startswith("AFF4")
                    and re.search(r"\b(INACTIVE|DISCONTINUED|DATA ONLY|APCH|DEP|CD/P|MOA)\b", r[53:])}
        # Console combines the row name and service label into a 16-character channel name.
        name = center if len(center) <= 8 else ident
        words = site.split()
        label = "".join(w[0] for w in words) if len(words) >= 3 else site
        if label == "CENTER":  # Console would translate this site name to the service CENTRE.
            label = f"{site} {header[173:175]}".strip()

        for r in records:
            if not r.startswith("AFF3"):
                continue
            # The coordinates later in AFF3 are the airport served, not the radio.
            f, altitude = frequency(r[43:51].strip()), r[51:61].strip()
            if inactive or facility not in ("ARTCC", "RCAG", "CERAP"):
                skipped["facility"] += 1
            elif not ident or not center or not site or lat is None or lon is None:
                skipped["site"] += 1
            elif f is None or not 118000 <= f < 137000:
                skipped["band"] += 1
            elif f == 121500:
                skipped["guard"] += 1
            elif f in excluded or altitude not in ("LOW", "HIGH", "LOW/HIGH", "ULTRA-HIGH"):
                skipped["use"] += 1
            else:
                details = {"id": ident, "name": center, "site": site, "altitude": altitude}
                if not rows.add(name + " CTR", lat, lon, f, t=label, artcc=details):
                    skipped["duplicate"] += 1
    print(f"airports: FAA {date}: {len(rows)} rows, skipped {dict(skipped)}", flush=True)
    return rows


def build(cache, download):
    page = os.path.join(cache, "nasr.html")
    common.download(PAGE, page, download)
    date = current(Path(page).read_text(), datetime.datetime.now(datetime.timezone.utc).date())
    path = os.path.join(cache, f"AFF-{date}.zip")
    url = f"{BASE}{date}/AFF.zip"
    # The daily refresh checks the small index. A cycle's archive doesn't need downloading again.
    common.download(url, path)
    try:
        with zipfile.ZipFile(path) as z:
            rows = parse(z.read("AFF.txt").decode("ascii").splitlines(), date)
        if len(rows) < 1100 or len({name for name, *_ in rows.rows}) < 22:
            raise ValueError("FAA Center coverage looks short")
    except Exception:
        os.remove(path)  # retry a broken download next run
        raise
    return rows, date.isoformat(), url
