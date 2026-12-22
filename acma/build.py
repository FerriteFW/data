"""Australia: the ACMA's Register of Radiocommunications Licences (RRL), land mobile.

Run from the repository root: python3 -m acma.build --cache DIR --out out [--download]

Reads spectra_rrl.zip in place, without unzipping. Joins licence (type, status, client), client (licensee, client
type, industry), device_details (frequency, emission, transmitter or receiver, station class, site) and site
(position). Keeps granted Land Mobile licences' transmitters in 136-174 and 400-470 MHz at a site with
coordinates; digital-only rows are left out (composite F9W rows are kept as analog: `row_mode`).

The ACMA's licence forbids publishing the client information of licensees who are natural persons (cl. 8), so a
licensee's name is published only when the client is an organization (`published_name`); the others' rows keep
their frequency, mode and a position rounded to about a kilometre under the name WITHHELD.
Columns are named in the zip's DOC/cr_tables_oracle.sql.
"""

import argparse
import csv
import datetime
import io
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common  # noqa: E402

URL = "https://cdn.acma.gov.au/rrl/spectra_rrl.zip"
UPSTREAM = (URL,)  # regenerated several times a day, so in practice rebuilt every day (build.py)
PAGE = "https://www.acma.gov.au/register-radiocommunication-licences-rrl"

LICENCE = "ACMA licence to use the Register of Radiocommunications Licences"
LICENCE_URL = "https://cdn.acma.gov.au/offline-rrl/doc/LICENCE.TXT"
ATTRIBUTION = "Based on Australian Communications and Media Authority information"  # the licence's own words (cl. 9)

# The name a natural person's row is published under (and an organization's whose name reads like a person's).
WITHHELD = "name withheld"
WITHHELD_DECIMALS = 2  # their positions, rounded to 0.01 degree (about 1 km)

LAND_MOBILE = "Land Mobile"  # licence.LICENCE_TYPE_NAME
GRANTED = {"1", "3"}  # licence.STATUS: Granted, Granted (Under modification)
MOBILE_CLASSES = {"ML", "MO"}  # device_details.CLASS_OF_STATION_CODE: land mobile / mobile station

# client_type.csv: TYPE_ID -> NAME
GOVERNMENT_TYPES = {"1", "2", "3", "4"}  # Commonwealth Department, Other Commonwealth Agency, State and Local Government
COMPANY = "5"
GROUP = "6"  # Community or Volunteer Group: clubs and brigades, but also farms and partnerships under people's names
PERSON = "7"

# industry_cat.csv: CAT_ID -> the tiles' category, when the name says nothing
INDUSTRY_CATEGORY = {"4": common.UTILITIES, "7": common.TRANSIT, "10": common.GOVERNMENT, "11": common.SCHOOLS,
                     "13": common.PUBLIC_SAFETY}

# Without an ACN, a company's or group's name is published only with one of these words in it: ACMA's Company and
# Community or Volunteer Group types also hold individuals (a farmer, a partnership of two people). Words that
# often follow a family's name ('Smith Pastoral Co', 'Smith Holdings', 'Smith Group') aren't enough.
ORG_WORDS = re.compile(r"\b(?:" + "|".join((
    "pty", "p/l", "ltd", "limited", "inc", "incorporated", "corporation", "nl", "authority", "department",
    "government", "association", "assoc", "club", "society", "league", "federation", "union", "council",
    "committee", "board", "brigade", "brigades", "rescue", "ses", "cfs", "emergency", "fire", "ambulance", "police",
    "coast guard", "volunteer", "volunteers", "service", "services", "church", "parish", "diocese", "mission",
    "education", "school", "college", "university", "hospital", "health", "hostel", "hall", "centre", "center",
    "foundation", "institute", "cooperative", "co-op", "repeater", "railway", "tramway", "museum", "shire",
    "city of", "aboriginal", "body corporate",
)) + r")\b", re.I)

# ... and none of these, which mark people even beside an organization word: a trust's trustee (often a person),
# a family, several parties ('A.K Smith & J Smith', 'Jones JB and JA'), initials ('P.J', a lone letter, 'IW Smith').
PERSON_SIGNS = re.compile(r"\btrustees?\b|\bfamily\b|&|\band\b|\+"
                          r"|(?:^|\s)(?:[A-Za-z]\.){1,3}[A-Za-z]?(?=\s|$)|(?:^|\s)[A-Za-z](?=\s|$)"
                          r"|^[A-Z]{1,2}\s+[A-Z][a-z]", re.I)


def published_name(client):
    """The licensee's full name as it may be published, or None (the row goes out as WITHHELD).

    client: a client.csv row (LICENCEE, ACN, CLIENT_TYPE_ID). The licence forbids publishing a natural person's
    client information (cl. 8), and a few clients of other types are people too, so a name is published only for:
    government (types 1-4); a company or community group (5, 6) with an ACN (a registered company, never a person);
    and one without an ACN whose name has an organization word and no sign of a person (PERSON_SIGNS). Never a
    person (7), an unknown client or an unknown type."""
    if not client:
        return None
    name = " ".join(client.get("LICENCEE", "").split())
    t = client.get("CLIENT_TYPE_ID", "").strip()
    if not name or t not in GOVERNMENT_TYPES | {COMPANY, GROUP}:
        return None
    if t in GOVERNMENT_TYPES or client.get("ACN", "").strip():
        return name
    if ORG_WORDS.search(name) and not PERSON_SIGNS.search(name):
        return name
    return None


def row_mode(emission):
    """'nfm' / 'fm' / 'dig' / None from one emission designator, as common.mode, except that FM or PM composite
    emissions (F9W, G9W: analog and digital together; F8W: several analog channels) count as analog: the ACMA's
    usual 12.5 kHz land-mobile designator is 10K1F9W, analog voice with data signalling, which Ferrite can hear."""
    d = emission.strip().upper()
    if len(d) >= 6 and d[4] in "FG" and d[5] in "89":
        d = d[:4] + "F3E"
    return common.mode([d])


def row_category(name, client):
    """The tiles' category: the name's words, else the client's type (government) or industry."""
    k = common.category(name) if name else common.BUSINESS
    if k != common.BUSINESS:
        return k
    if client and client.get("CLIENT_TYPE_ID", "").strip() in GOVERNMENT_TYPES:
        return common.GOVERNMENT
    return INDUSTRY_CATEGORY.get((client or {}).get("CAT_ID", "").strip(), common.BUSINESS)


def build_rows(licences, clients, sites, devices, stats=None):
    """Rows from the four tables, each an iterable of dicts (csv.DictReader rows)."""
    stats = stats if stats is not None else {}
    for k in ("withheld", "named", "numbered", "no_site", "coords", "devices"):
        stats.setdefault(k, 0)
    lic = {r["LICENCE_NO"]: r["CLIENT_NO"] for r in licences
           if r.get("LICENCE_TYPE_NAME") == LAND_MOBILE and r.get("STATUS", "").strip() in GRANTED}
    wanted = set(lic.values())
    cli = {r["CLIENT_NO"]: r for r in clients if r.get("CLIENT_NO") in wanted}
    # Per client: (published short name, category), worked out once.
    who = {}
    for no, c in cli.items():
        full = published_name(c)
        if full and common.is_generic_number_name(full):
            who[no] = None  # numbered companies say nothing: left out, as the TAFL's are
        else:
            who[no] = (common.smart_name(full) or WITHHELD if full else WITHHELD, row_category(full, c))
    pos = {}
    for r in sites:
        try:
            lat, lon = float(r["LATITUDE"]), float(r["LONGITUDE"])
        except (KeyError, ValueError):
            continue
        if -90 <= lat <= 90 and -180 <= lon <= 180 and not (lat == 0 and lon == 0):
            pos[r["SITE_ID"]] = (lat, lon)
    rows = common.Rows()
    for d in devices:
        if d.get("DEVICE_TYPE") != "T" or d.get("LICENCE_NO") not in lic:
            continue
        try:
            mhz = float(d["FREQUENCY"]) / 1e6
        except (KeyError, ValueError):
            continue
        if not common.in_band(mhz):
            continue
        stats["devices"] += 1
        client = lic[d["LICENCE_NO"]]
        w = who.get(client, (WITHHELD, common.BUSINESS))
        if w is None:
            stats["numbered"] += 1
            continue
        if not d.get("SITE_ID"):
            stats["no_site"] += 1  # ambulatory licences: an area, no site
            continue
        ll = pos.get(d["SITE_ID"])
        if ll is None:
            stats["coords"] += 1
            continue
        name, k = w
        stats["withheld" if name == WITHHELD else "named"] += 1
        if name == WITHHELD:  # a person's site may be their home: about a kilometre, not the exact place
            ll = (round(ll[0], WITHHELD_DECIMALS), round(ll[1], WITHHELD_DECIMALS))
        rows.add(name, ll[0], ll[1], common.khz(mhz), row_mode(d.get("EMISSION", "")),
                 d.get("CLASS_OF_STATION_CODE", "") in MOBILE_CLASSES, k=k)
    return rows


def table(z, name):
    return csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8", errors="replace", newline=""))


def build(cache, download=False):
    zpath = common.download(URL, os.path.join(cache, "spectra_rrl.zip"), download)
    z = zipfile.ZipFile(zpath)
    source_date = datetime.date(*z.getinfo("licence.csv").date_time[:3]).isoformat()
    stats = {}
    rows = build_rows(table(z, "licence.csv"), table(z, "client.csv"), table(z, "site.csv"),
                      table(z, "device_details.csv"), stats)
    stats["digital"] = rows.drop_digital()
    print(f"acma: {stats}", flush=True)
    meta = {
        "source": "acma",
        "title": "Australia: ACMA Register of Radiocommunications Licences, land mobile",
        "source_url": URL,
        "source_page": PAGE,
        "source_date": source_date,
        "licence": LICENCE,
        "licence_url": LICENCE_URL,
        "attribution": ATTRIBUTION + ".",
    }
    return rows, meta


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cache", required=True, help="folder for the 72 MB zip (read in place, never unzipped)")
    p.add_argument("--out", default="out")
    p.add_argument("--download", action="store_true", help="download again even if cached")
    a = p.parse_args()
    rows, meta = build(a.cache, a.download)
    meta["build_date"] = datetime.date.today().isoformat()
    common.write_source(a.out, "acma", rows, meta)


if __name__ == "__main__":
    main()
