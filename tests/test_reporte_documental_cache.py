import json
import unittest

from scripts.build_reporte_documental_cache import (
    build_cache,
    parse_date,
    parse_gviz_response,
    parse_time,
    time_minutes,
)


HEADERS = [
    "date",
    "id",
    "type",
    "startTime",
    "endTime",
    "lateCorrections",
    "lateErrors",
    "fQuantity",
    "plQuantity",
    "apportionmentQ",
    "lateApportionment",
    "changesPkgsWeightFreight",
]


class ReporteDocumentalCacheTests(unittest.TestCase):
    def test_builds_daily_type_aggregates_without_identifiers(self):
        values = [
            HEADERS,
            ["20/10/2026", "internal-1", "Sea", 9 / 24, 9.5 / 24, 1, 0, 3, 1, 0, 0, 1],
            ["20/10/2026", "internal-1", "Sea", 10 / 24, 10.5 / 24, 2, 1, 4, 2, 1, 1, 2],
            ["20/10/2026", "internal-2", "Sea", 11 / 24, 11.5 / 24, 0, 1, 5, 3, 0, 0, 1],
        ]

        cache = build_cache(values, "2026-10-28T00:00:00+00:00")
        self.assertEqual(cache["meta"]["recordCount"], 2)
        self.assertEqual(len(cache["records"]), 1)
        aggregate = cache["records"][0]
        self.assertEqual(aggregate["recordCount"], 2)
        self.assertEqual(aggregate["timedRecordCount"], 2)
        self.assertAlmostEqual(aggregate["processingMinutes"], 60)
        self.assertEqual(aggregate["lateCorrections"], 2)
        self.assertEqual(aggregate["lateErrors"], 2)
        self.assertNotIn("id", aggregate)
        self.assertNotIn("internal-1", json.dumps(cache))
        self.assertNotIn("internal-2", json.dumps(cache))
        self.assertEqual(len(cache["cases"]), 2)
        self.assertEqual(cache["cases"][0]["invoiceCount"], 4)
        self.assertEqual(cache["cases"][0]["caseNumber"], "Case 001")
        self.assertNotIn("internal-1", json.dumps(cache["cases"]))
        self.assertNotIn("startMinute", json.dumps(cache["records"]))
        self.assertNotIn("processingMinutes", json.dumps(cache["cases"]))

    def test_parses_sheet_serial_dates_and_times(self):
        self.assertEqual(parse_date(46315), "2026-10-20")
        self.assertAlmostEqual(parse_time(0.5), 720)
        self.assertEqual(parse_time(0), 0)

    def test_parses_gviz_dates_and_times(self):
        self.assertEqual(parse_date("Date(2026,9,20)"), "2026-10-20")
        self.assertEqual(parse_date("Date(206,11,7)"), "2026-12-07")
        self.assertIsNone(parse_time("Date(1899,11,30)"))
        self.assertEqual(time_minutes("Date(1899,11,30,0,0,0)"), 0)
        self.assertEqual(time_minutes("Date(1899,11,30,9,30,0)"), 570)

    def test_refuses_to_build_an_empty_cache(self):
        with self.assertRaisesRegex(ValueError, "no valid data records"):
            build_cache([HEADERS])

    def test_parses_gviz_query_response(self):
        response = (
            'google.visualization.Query.setResponse({"status":"ok","table":{'
            '"cols":[{"label":"date"},{"label":"id"}],'
            '"rows":[{"c":[{"v":"Date(2026,9,20)"},{"v":"case-1"}]}]'
            '}});'
        )

        self.assertEqual(
            parse_gviz_response(response),
            [["date", "id"], ["Date(2026,9,20)", "case-1"]],
        )

    def test_uses_sheet_times_literally_across_the_full_day(self):
        values = [
            HEADERS,
            ["20/10/2026", "early-start", "Land", "1:43", "13:55", 0, 0, 1, 1, 0, 0, 0],
            ["21/10/2026", "midnight-start", "Land", "0:50", "13:07", 0, 0, 1, 1, 0, 0, 0],
            ["22/10/2026", "numeric-start", "Land", 103 / 1440, 835 / 1440, 0, 0, 1, 1, 0, 0, 0],
        ]

        cases = build_cache(values)["cases"]
        self.assertEqual(cases[0]["startMinute"], 103)
        self.assertEqual(cases[0]["endMinute"], 835)
        self.assertEqual(cases[0]["durationMinutes"], 732)
        self.assertEqual(cases[1]["startMinute"], 50)
        self.assertEqual(cases[1]["endMinute"], 787)
        self.assertEqual(cases[1]["durationMinutes"], 737)
        self.assertAlmostEqual(cases[2]["startMinute"], 103)
        self.assertAlmostEqual(cases[2]["endMinute"], 835)
        self.assertAlmostEqual(cases[2]["durationMinutes"], 732)

    def test_accepts_overtime_and_overnight_hours(self):
        values = [
            HEADERS,
            ["20/10/2026", "evening", "Land", "17:27", "18:06", 0, 0, 1, 1, 0, 0, 0],
            ["20/10/2026", "late", "Land", "18:30", "20:15", 0, 0, 1, 1, 0, 0, 0],
            ["21/10/2026", "overnight", "Sea", "22:00", "1:30", 0, 0, 1, 1, 0, 0, 0],
            ["22/10/2026", "early", "Sea", "6:00", "7:00", 0, 0, 1, 1, 0, 0, 0],
            ["22/10/2026", "midnight", "Sea", "23:59", "0:00", 0, 0, 1, 1, 0, 0, 0],
        ]

        cache = build_cache(values)
        self.assertEqual(cache["meta"]["recordCount"], 5)
        cases = {case["caseNumber"]: case for case in cache["cases"]}
        self.assertEqual(cases["Case 001"]["startMinute"], 17 * 60 + 27)
        self.assertEqual(cases["Case 001"]["endMinute"], 18 * 60 + 6)
        self.assertEqual(cases["Case 001"]["durationMinutes"], 39)
        self.assertEqual(cases["Case 002"]["startMinute"], 18 * 60 + 30)
        self.assertEqual(cases["Case 002"]["endMinute"], 20 * 60 + 15)
        self.assertEqual(cases["Case 002"]["durationMinutes"], 105)
        self.assertEqual(cases["Case 003"]["startMinute"], 22 * 60)
        self.assertEqual(cases["Case 003"]["endMinute"], 90)
        self.assertEqual(cases["Case 003"]["durationMinutes"], 210)
        self.assertEqual(cases["Case 004"]["startMinute"], 6 * 60)
        self.assertEqual(cases["Case 004"]["durationMinutes"], 60)
        self.assertEqual(cases["Case 005"]["startMinute"], 23 * 60 + 59)
        self.assertEqual(cases["Case 005"]["endMinute"], 0)
        self.assertEqual(cases["Case 005"]["durationMinutes"], 1)

    def test_rejects_invalid_time_values(self):
        for invalid in ("24:00", "12:60"):
            values = [
                HEADERS,
                ["20/10/2026", "bad-time", "Land", invalid, "13:00", 0, 0, 1, 1, 0, 0, 0],
            ]

            with self.assertRaisesRegex(ValueError, "invalid date, type, or time data"):
                build_cache(values)

    def test_workday_durations_are_included(self):
        values = [
            HEADERS,
            ["20/10/2026", "morning", "Sea", 8.5 / 24, 9.25 / 24, 0, 0, 1, 1, 0, 0, 0],
            ["22/10/2026", "closing", "Sea", 17.75 / 24, 18 / 24, 0, 0, 1, 1, 0, 0, 0],
        ]

        cache = build_cache(values)
        self.assertEqual(cache["meta"]["recordCount"], 2)
        self.assertEqual(cache["records"][0]["timedRecordCount"], 1)
        self.assertAlmostEqual(cache["records"][0]["processingMinutes"], 45)
        self.assertEqual(cache["records"][1]["timedRecordCount"], 1)
        self.assertAlmostEqual(cache["records"][1]["processingMinutes"], 15)

    def test_counts_cases_started_during_another_timed_case(self):
        values = [
            HEADERS,
            ["20/10/2026", "first", "Sea", 8 / 24, 9 / 24, 0, 0, 1, 1, 0, 0, 0],
            ["20/10/2026", "second", "Sea", 8.25 / 24, 8.5 / 24, 0, 0, 1, 1, 0, 0, 0],
            ["20/10/2026", "third", "Sea", 8.5 / 24, 9.25 / 24, 0, 0, 1, 1, 0, 0, 0],
            ["20/10/2026", "after", "Sea", 9.25 / 24, 9.5 / 24, 0, 0, 1, 1, 0, 0, 0],
        ]

        cache = build_cache(values)
        aggregates = {record["date"]: record for record in cache["records"]}
        self.assertEqual(aggregates["2026-10-20"]["overlappingStartCount"], 2)
        cases = {case["caseNumber"]: case for case in cache["cases"]}
        self.assertEqual(cases["Case 001"]["overlapsWith"], ["Case 002", "Case 003"])
        self.assertEqual(cases["Case 002"]["overlapsWith"], ["Case 001"])
        self.assertEqual(cases["Case 003"]["overlapsWith"], ["Case 001"])
        self.assertEqual(cases["Case 004"]["overlapsWith"], [])
        self.assertNotIn("startMinute", json.dumps(cache["records"]))
        self.assertIn("startMinute", json.dumps(cache["cases"]))
        self.assertNotIn("startedDuringAnother", json.dumps(cache))

    def test_missing_identifier_fails_without_building_partial_cache(self):
        values = [HEADERS, ["20/10/2026", "", "Sea", 0.4, 0.5, 0, 0, 1, 1, 0, 0, 0]]
        with self.assertRaisesRegex(ValueError, "missing its id"):
            build_cache(values)

    def test_required_headers_are_validated(self):
        with self.assertRaisesRegex(ValueError, "Missing required columns"):
            build_cache([["date", "id"]])


if __name__ == "__main__":
    unittest.main()
