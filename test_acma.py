"""Tests for the ACMA (Australia) source: python3 -m unittest (from the repository root).

Every name here is made up."""

import csv
import io
import os
import tempfile
import unittest
import zipfile

import common
from acma import build as acma

LICENCE = """LICENCE_NO,CLIENT_NO,SV_ID,SS_ID,LICENCE_TYPE_NAME,LICENCE_CATEGORY_NAME,DATE_ISSUED,DATE_OF_EFFECT,DATE_OF_EXPIRY,STATUS,STATUS_TEXT,AP_ID,AP_PRJ_IDENT,SHIP_NAME,BSL_NO,AWL_TYPE
1/1,10,3,301,Land Mobile,Land Mobile System - > 30MHz,2026-01-01,2026-01-01,2027-01-01,1,Granted,,,,,
2/1,20,3,301,Land Mobile,Land Mobile System - > 30MHz,2026-01-01,2026-01-01,2027-01-01,1,Granted,,,,,
3/1,30,3,301,Land Mobile,Land Mobile System - > 30MHz,2026-01-01,2026-01-01,2027-01-01,1,Granted,,,,,
4/1,40,3,301,Land Mobile,Land Mobile System - > 30MHz,2026-01-01,2026-01-01,2027-01-01,-2,Canceled,,,,,
5/1,50,2,201,Fixed,Point to Point,2026-01-01,2026-01-01,2027-01-01,1,Granted,,,,,
6/1,60,3,301,Land Mobile,Land Mobile System - > 30MHz,2026-01-01,2026-01-01,2027-01-01,1,Granted,,,,,
"""

CLIENT = """CLIENT_NO,LICENCEE,TRADING_NAME,ACN,ABN,POSTAL_STREET,POSTAL_SUBURB,POSTAL_STATE,POSTAL_POSTCODE,CAT_ID,CLIENT_TYPE_ID,FEE_STATUS_ID
10,Exampletown Shire Council,,,,PO Box 1,EXAMPLETOWN,NSW,2000,10,4,1
20,Pat Example,Example Farm Supplies,,,1 Example Rd,EXAMPLETOWN,NSW,2000,1,7,1
30,Sample Haulage Pty Ltd,,000000000,,PO Box 2,SAMPLEVILLE,VIC,3000,7,5,1
40,Cancelled Example Pty Ltd,,000000001,,PO Box 3,SAMPLEVILLE,VIC,3000,15,5,1
50,Fixed Link Example Pty Ltd,,000000002,,PO Box 4,SAMPLEVILLE,VIC,3000,15,5,1
60,A.B Sample & C.D Sample,,,,5 Sample Rd,SAMPLEVILLE,VIC,3000,1,6,1
"""

SITE = """SITE_ID,LATITUDE,LONGITUDE,NAME,STATE,LICENSING_AREA_ID,POSTCODE,SITE_PRECISION,ELEVATION,HCIS_L2
100,-33.861234,151.201234,Example Hill,NSW,2,2000,Unknown,,
200,-37.812345,144.962345,Sample Tower,VIC,3,3000,Unknown,,
"""

DEVICE_COLS = ("SDD_ID,LICENCE_NO,FREQUENCY,BANDWIDTH,EMISSION,DEVICE_TYPE,SITE_ID,CLASS_OF_STATION_CODE").split(",")


def devices(*rows):
    return [dict(zip(DEVICE_COLS, r)) for r in rows]


def table(text):
    return list(csv.DictReader(io.StringIO(text)))


def rows_of(rows):
    return {(name, f, lat, lon): v for (name, f, lat, lon), v in rows.rows.items()}


class PublishedName(unittest.TestCase):
    def name(self, licencee, type_id, acn=""):
        return acma.published_name({"LICENCEE": licencee, "CLIENT_TYPE_ID": type_id, "ACN": acn})

    def test_person_never(self):
        for t in ("7", "", "8", "x"):
            self.assertIsNone(self.name("Pat Example", t), t)
        self.assertIsNone(acma.published_name(None))
        self.assertIsNone(acma.published_name({}))

    def test_government(self):
        for t in ("1", "2", "3", "4"):
            self.assertEqual(self.name("Department of Examples", t), "Department of Examples")

    def test_registered_company(self):
        self.assertEqual(self.name("Sample Haulage Pty Ltd", "5", "000000000"), "Sample Haulage Pty Ltd")
        self.assertEqual(self.name("Sample Family Trust", "6", "000000000"), "Sample Family Trust")  # a trustee company

    def test_without_acn_needs_an_organization(self):
        self.assertEqual(self.name("Examplevale Rural Fire Brigade", "6"), "Examplevale Rural Fire Brigade")
        self.assertEqual(self.name("Example Golf Club Inc", "6"), "Example Golf Club Inc")
        self.assertEqual(self.name("Sample Motors Pty Ltd", "5"), "Sample Motors Pty Ltd")
        for n in ("Pat Example", "Sample Pastoral Co", "Sample Holdings", "Sample Group", "Example Station"):
            self.assertIsNone(self.name(n, "6"), n)
            self.assertIsNone(self.name(n, "5"), n)

    def test_without_acn_signs_of_people(self):
        for n in ("A.B Sample & C.D Sample", "AB Sample", "A B Sample Pty Ltd", "Sample AB and CD",
                  "The Trustee for the Sample Club Trust", "Sample Family Club Inc", "P.J. Example Inc",
                  "AB Example Club"):
            self.assertIsNone(self.name(n, "6"), n)


class Mode(unittest.TestCase):
    def test_modes(self):
        self.assertEqual(acma.row_mode("11K0F3E"), "nfm")
        self.assertEqual(acma.row_mode("10K1F9W  "), "nfm")  # composite: analog voice with data
        self.assertEqual(acma.row_mode("16K0F3E"), "fm")
        self.assertEqual(acma.row_mode("16K0G9W"), "fm")
        self.assertEqual(acma.row_mode("7K60FXE"), "dig")
        self.assertEqual(acma.row_mode("10K1D7W"), "dig")
        self.assertIsNone(acma.row_mode(""))


class BuildRows(unittest.TestCase):
    def build(self, *devs):
        stats = {}
        rows = acma.build_rows(table(LICENCE), table(CLIENT), table(SITE), devices(*devs), stats)
        return rows, stats

    def test_join_and_filter(self):
        rows, stats = self.build(
            ("1", "1/1", "156825000", "12500", "10K1F9W", "T", "100", "FB"),   # council: named
            ("2", "1/1", "156825000", "12500", "10K1F9W", "R", "100", "FB"),   # a receiver: out
            ("3", "1/1", "151825000", "12500", "11K0F3E", "T", "100", "ML"),   # a mobile
            ("4", "3/1", "462500000", "25000", "16K0F3E", "T", "200", "FB"),   # company: named, FM
            ("5", "4/1", "462600000", "12500", "11K0F3E", "T", "200", "FB"),   # cancelled: out
            ("6", "5/1", "462700000", "12500", "11K0F3E", "T", "200", "FB"),   # not land mobile: out
            ("7", "3/1", "520000000", "12500", "11K0F3E", "T", "200", "FB"),   # out of band
            ("8", "3/1", "462900000", "12500", "7K60FXE", "T", "200", "FB"),   # digital only (dropped later)
            ("9", "1/1", "157000000", "12500", "11K0F3E", "T", "", "ML"),      # no site
            ("10", "1/1", "157100000", "12500", "11K0F3E", "T", "999", "FB"),  # unknown site
        )
        got = rows_of(rows)
        council = common.smart_name("Exampletown Shire Council")
        self.assertEqual(got[(council, 156825, -33.86123, 151.20123)][:2], ["nfm", False])
        self.assertEqual(got[(council, 151825, -33.86123, 151.20123)][:2], ["nfm", True])
        haulage = (common.smart_name("Sample Haulage Pty Ltd"), 462500, round(-37.812345, 5), round(144.962345, 5))
        self.assertEqual(got[haulage][0], "fm")
        self.assertEqual(got[haulage][3], common.TRANSIT)  # from the industry (Transport/Storage)
        self.assertEqual(got[(council, 156825, -33.86123, 151.20123)][3], common.GOVERNMENT)
        self.assertEqual(len(got), 4)
        self.assertEqual(rows.drop_digital(), 1)
        self.assertEqual(stats["no_site"], 1)
        self.assertEqual(stats["coords"], 1)

    def test_people_withheld(self):
        rows, stats = self.build(
            ("1", "2/1", "151500000", "12500", "11K0F3E", "T", "100", "FB"),  # a person
            ("2", "6/1", "151600000", "12500", "11K0F3E", "T", "200", "FB"),  # people as a "group"
        )
        got = rows_of(rows)
        self.assertEqual(set(got), {(acma.WITHHELD, 151500, -33.86, 151.2), (acma.WITHHELD, 151600, -37.81, 144.96)})
        self.assertEqual(stats["withheld"], 2)
        text = repr(common.columnar(rows.tiles()[common.grid4(-33.86, 151.2)]))
        for part in ("Pat", "Example", "Sample", "Farm"):
            self.assertNotIn(part, text)

    def test_zip(self):
        """build() reads the tables from the zip in place."""
        with tempfile.TemporaryDirectory() as d:
            with zipfile.ZipFile(os.path.join(d, "spectra_rrl.zip"), "w") as z:
                z.writestr("licence.csv", LICENCE)
                z.writestr("client.csv", CLIENT)
                z.writestr("site.csv", SITE)
                z.writestr("device_details.csv", ",".join(DEVICE_COLS) + "\n"
                           + "1,1/1,156825000,12500,10K1F9W,T,100,FB\n2,2/1,151500000,12500,11K0F3E,T,100,FB\n")
            rows, meta = acma.build(d)
        self.assertEqual(len(rows), 2)
        self.assertEqual(meta["source"], "acma")
        self.assertEqual(meta["attribution"], "Based on Australian Communications and Media Authority information.")


if __name__ == "__main__":
    unittest.main()
