"""Airports and the FAA's fixed-width AFF records: python3 -m unittest."""

import datetime
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import build
import common
from airports import artcc
from airports import build as airports

DATE = datetime.date(2026, 12, 24)
PAGE = '''<h2>Next</h2><a href="./../NASR_Subscription/2027-01-21">
<h2>Current</h2>
<ul><li><a href="./../NASR_Subscription/2026-12-24">Current</a></li></ul>'''


def site(name="WEST PALM BEACH", lat="096025.230N", lon="288654.160W", kind="RCAG", ident="ZMA", center="MIAMI"):
    key = f"{ident:4}{name:30}{kind:5}"
    header = f"AFF1{ident:4}{center:40}{name:30}{'':50}{kind:5}12/24/2026"
    return header.ljust(189) + lat.ljust(11) + " " * 14 + lon.ljust(11) + " " * 29, key


def assignment(key, freq="135.175", use="LOW"):
    return f"AFF3{key}{freq:8}{use:10}".ljust(254)


class Centers(unittest.TestCase):
    def test_sites(self):
        a, k = site()
        b, j = site("OTHER", lon="518400.000E")
        lines = [a, assignment(k), assignment(k), assignment(k, "132.15"), b, assignment(j)]
        rows = artcc.parse(lines, DATE)
        self.assertEqual(len(rows), 3)
        self.assertIn(("MIAMI CTR", 135175, 26.67367, -80.18171), rows.rows)
        self.assertIn(("MIAMI CTR", 135175, 26.67367, 144), rows.rows)
        tile = common.columnar(rows.tiles(2)["EL"])
        self.assertEqual(tile["tn"], ["WPB"])
        self.assertEqual(tile["f"], [264300, 6050])
        self.assertEqual(tile, common.columnar(artcc.parse([b, assignment(j)] + lines[:4], DATE).tiles(2)["EL"]))

    def test_center_and_site_labels(self):
        a, k = site("PAHOKEE")
        b, j = site("VERO BEACH")
        rows = artcc.parse([a, assignment(k), b, assignment(j, "132.25")], DATE)
        self.assertEqual(common.columnar(rows.tiles(2)["EL"])["tn"], ["PAHOKEE", "VERO BEACH"])
        a, k = site("ADAK", ident="ZAN", center="ANCHORAGE")
        rows = artcc.parse([a, assignment(k)], DATE)
        self.assertEqual(common.columnar(rows.tiles(2)["EL"])["n"], ["ZAN CTR"])

    def test_site_named_center(self):
        a, k = site("CENTER", ident="ZFW", center="FORT WORTH")
        rows = artcc.parse([a[:173] + "TX" + a[175:], assignment(k)], DATE)
        self.assertEqual(common.columnar(rows.tiles(2)["EL"])["tn"], ["CENTER TX"])

    def test_details_follow_encoded_row_order(self):
        a, k = site()
        high = assignment(k, "135.175", "HIGH")
        rows = artcc.parse([a, high, high, assignment(k, "132.15")], DATE)
        rows.add("KABC", 26, -81, 118100, t="TWR")
        rows.add("CYVR", 49, -123, 118700, t="TWR")
        tiles = rows.tiles(2)
        tile = common.columnar(tiles["EL"])
        self.assertEqual(tile["f"], [236200, 28100, 6050])
        site_info = {"id": "ZMA", "name": "MIAMI", "site": "WEST PALM BEACH"}
        self.assertEqual(tile["artcc"], {"1": dict(site_info, altitude="LOW"), "2": dict(site_info, altitude="HIGH")})
        self.assertNotIn("artcc", common.columnar(tiles["CN"]))

    def test_boundary(self):
        a, k = site(lon="288000.000W")
        b, j = site(lon="288001.000W")
        rows = artcc.parse([a, assignment(k), b, assignment(j)], DATE)
        self.assertEqual(set(rows.tiles(2)), {"EL", "FL"})

    def test_exclusions(self):
        for args in ({"lat": ""}, {"lon": "700000.000E"}, {"lat": "096025.230W"}, {"kind": "ARSR"}):
            a, k = site(**args)
            self.assertFalse(artcc.parse([a, assignment(k)], DATE))
        a, k = site()
        lines = [assignment(k, f) for f in ("abc", "111.1", "135.1234", "243", "121.5", "137")]
        self.assertFalse(artcc.parse([a, *lines, assignment(k, use="DATA")], DATE))
        for remark in (f"AFF2{k}1   INACTIVE", f"AFF4{k}135.175 1 DATA ONLY", f"AFF4{k}135.175 1 USE: DEP/P"):
            self.assertFalse(artcc.parse([a, assignment(k), remark.ljust(254)], DATE))

    def test_schema(self):
        a, k = site()
        for lines in ([a[:-1]], [a.replace("AFF1", "AFF5")], [assignment(k)], [a, assignment(k.replace("ZMA", "ZNY"))],
                      [a.replace("2026", "2027")]):
            with self.assertRaises(ValueError):
                artcc.parse(lines, DATE)

    def test_cycle(self):
        self.assertEqual(artcc.current(PAGE, DATE), DATE)
        for days in (-1, 28):
            with self.assertRaises(ValueError):
                artcc.current(PAGE, DATE + datetime.timedelta(days=days))
        with self.assertRaises(ValueError):
            artcc.current("missing", DATE)

    def test_airport_compatibility(self):
        a, key = site()
        centers = artcc.parse([a, assignment(key)], DATE)
        with tempfile.TemporaryDirectory() as cache, mock.patch.object(airports, "MIN_AIRPORT_ROWS", 1), \
                mock.patch.object(artcc, "build", return_value=(centers, DATE.isoformat(), "url")):
            Path(cache, "ourairports-airports.csv").write_text(
                "id,type,icao_code,latitude_deg,longitude_deg\n1,large_airport,KABC,26,-81\n2,closed,KDEF,26,-81\n")
            Path(cache, "ourairports-frequencies.csv").write_text(
                "airport_ref,frequency_mhz,type\n1,118.1,TWR\n2,121.7,GND\n")
            rows, meta = airports.build(cache)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows.rows["KABC", 118100, 26, -81][2], "TWR")
            self.assertEqual(common.columnar(rows.tiles(2)["EL"])["artcc"]["1"]["site"], "WEST PALM BEACH")
            self.assertEqual(meta["faa_effective"], DATE.isoformat())
            self.assertIn("OurAirports", meta["attribution"])
            self.assertIn("FAA", meta["attribution"])

    def test_short_archive(self):
        with tempfile.TemporaryDirectory() as cache, mock.patch.object(artcc, "current", return_value=DATE):
            Path(cache, "nasr.html").write_text(PAGE)
            path = Path(cache, f"AFF-{DATE}.zip")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("AFF.txt", site()[0])
            with self.assertRaisesRegex(ValueError, "short"):
                artcc.build(cache, False)
            self.assertFalse(path.exists())

    def test_published_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            live = Path(d, "live")
            rows = common.Rows()
            rows.add("KABC", 26, -81, 119000, t="TWR")
            rows.add("MIAMI CTR", 26, -81, 132150, t="TEST")
            common.write_source(live, "airports", rows, {}, 2)
            entry = {"source": "airports", "rows": 2, **build.write_bundle(live, "airports")}
            (live / "index.json").write_text(json.dumps({"sources": [entry]}))
            out = Path(d, "out")
            args = ["build.py", "--only", "airports", "--cache", d, "--out", str(out), "--live", live.as_uri()]
            with mock.patch("sys.argv", args), mock.patch.object(common, "download", side_effect=OSError), \
                    mock.patch.object(build.landing, "write"):
                build.main()
                self.assertEqual((out / "airports.zip").read_bytes(), (live / "airports.zip").read_bytes())
                (live / "airports.zip").unlink()
                with self.assertRaises(OSError):
                    build.main()
