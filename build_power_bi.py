"""Build the Power BI project from the clean request-level CSV."""
import argparse
import base64
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import zlib

ROOT = Path(__file__).resolve().parent
PROJECT = "Lab Turnaround"
TABLE = "Requests"
SCHEMA_ROOT = "https://developer.microsoft.com/json-schemas/fabric/"
REPORT_SCHEMA = "item/report/definition/"
FIELDS = [
    ("record_id", "Request ID", "string"),
    ("site", "Site", "string"),
    ("test_name", "Test", "string"),
    ("priority", "Priority", "string"),
    ("received_month", "Month received", "string"),
    ("status", "Status", "string"),
    ("tat_minutes", "Turnaround minutes", "int64"),
    ("queue_minutes", "Wait minutes", "int64"),
    ("processing_minutes", "Test minutes", "int64"),
    ("breached", "Late flag", "int64"),
    ("open_overdue", "Overdue flag", "int64"),
]
MEASURES = [
    ("Requests received", "COUNTROWS ( 'Requests' )", "#,0"),
    ("Tests finished", "COUNT ( 'Requests'[Turnaround minutes] )", "#,0"),
    ("Tests finished late", "COALESCE ( SUM ( 'Requests'[Late flag] ), 0 )", "#,0"),
    ("Finished late %", "DIVIDE ( [Tests finished late], [Tests finished] )", "0.0%"),
    ("Median turnaround (h)", "DIVIDE ( MEDIAN ( 'Requests'[Turnaround minutes] ), 60 )", "0.0"),
    ("Still open", "[Requests received] - [Tests finished]", "#,0"),
    ("Open and overdue", "COALESCE ( SUM ( 'Requests'[Overdue flag] ), 0 )", "#,0"),
    ("Average wait (h)", "DIVIDE ( CALCULATE ( AVERAGE ( 'Requests'[Wait minutes] ), "
     "KEEPFILTERS ( 'Requests'[Status] = \"Completed\" ) ), 60 )", "0.0"),
    ("Average test time (h)", "DIVIDE ( AVERAGE ( 'Requests'[Test minutes] ), 60 )", "0.0"),
]


def write_json(path, content, schema=None):
    if schema:
        content = {"$schema": SCHEMA_ROOT + schema, **content}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def csv_payload():
    """Embed the small CSV so Desktop can refresh it from any folder."""
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([name for _, name, _ in FIELDS])
    with (ROOT / "data" / "request_metrics.csv").open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            writer.writerow([row[source] for source, _, _ in FIELDS])
    compressor = zlib.compressobj(level=9, wbits=-15)
    compressed = compressor.compress(buffer.getvalue().encode("utf-8")) + compressor.flush()
    return base64.b64encode(compressed).decode("ascii")


def write_model(folder):
    number_fields = ", ".join(f'"{name}"' for _, name, kind in FIELDS if kind == "int64")
    types = ", ".join(
        f'{{"{name}", {"Int64.Type" if kind == "int64" else "type text"}}}'
        for _, name, kind in FIELDS
    )
    power_query = [
        "let",
        f'    File = Binary.Decompress(Binary.FromText("{csv_payload()}", BinaryEncoding.Base64), Compression.Deflate),',
        '    Rows = Csv.Document(File, [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
        "    Headers = Table.PromoteHeaders(Rows, [PromoteAllScalars=true]),",
        f'    Blanks = Table.ReplaceValue(Headers, "", null, Replacer.ReplaceValue, {{{number_fields}}}),',
        f'    Typed = Table.TransformColumnTypes(Blanks, {{{types}}}, "en-US")',
        "in",
        "    Typed",
    ]
    columns = [
        {"name": name, "dataType": kind, "sourceColumn": name, "summarizeBy": "none",
         "isHidden": kind == "int64"}
        for _, name, kind in FIELDS
    ]
    model = {
        "name": PROJECT,
        "compatibilityLevel": 1550,
        "model": {
            "culture": "en-US",
            "sourceQueryCulture": "en-US",
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "tables": [{
                "name": TABLE,
                "columns": columns,
                "measures": [
                    {"name": name, "expression": expression, "formatString": format_string}
                    for name, expression, format_string in MEASURES
                ],
                "partitions": [{
                    "name": TABLE, "mode": "import",
                    "source": {"type": "m", "expression": power_query},
                }],
            }],
        },
    }
    write_json(folder / "definition.pbism", {"version": "4.2", "settings": {}},
               "item/semanticModel/definitionProperties/1.0.0/schema.json")
    write_json(folder / "model.bim", model)


def object_id(name):
    return sha256(name.encode("utf-8")).hexdigest()[:20]


def projection(name, *, column=False, active=False):
    field_type = "Column" if column else "Measure"
    field = {field_type: {"Expression": {"SourceRef": {"Entity": TABLE}}, "Property": name}}
    result = {"field": field, "queryRef": f"{TABLE}.{name}", "nativeQueryRef": name}
    if active:
        result["active"] = True
    return result


def literal(value):
    return {"expr": {"Literal": {"Value": value}}}


def write_page(folder):
    page_id = object_id("Lab turnaround overview")
    write_json(folder / "pages.json", {"pageOrder": [page_id], "activePageName": page_id},
               REPORT_SCHEMA + "pagesMetadata/1.0.0/schema.json")
    page = folder / page_id
    write_json(page / "page.json", {
        "name": page_id, "displayName": "Lab turnaround", "displayOption": "FitToPage",
        "width": 1240, "height": 850,
    }, REPORT_SCHEMA + "page/2.1.0/schema.json")

    def add_visual(label, bounds, kind, order, roles=None, *, title=None, sort=None, objects=None):
        visual_id = object_id(label)
        x, y, width, height = bounds
        visual = {"visualType": kind}
        if roles:
            visual["query"] = {"queryState": {
                role: {"projections": fields} for role, fields in roles.items()
            }}
        if sort:
            field, direction = sort
            visual["query"]["sortDefinition"] = {
                "sort": [{"field": field["field"], "direction": direction}],
            }
        if title:
            visual["visualContainerObjects"] = {"title": [{"properties": {
                "show": literal("true"), "text": literal("'" + title + "'"),
            }}]}
        if objects:
            visual["objects"] = objects
        write_json(page / "visuals" / visual_id / "visual.json", {
            "name": visual_id,
            "position": {"x": x, "y": y, "width": width, "height": height,
                         "z": order, "tabOrder": order},
            "visual": visual,
        }, REPORT_SCHEMA + "visualContainer/2.7.0/schema.json")

    add_visual("Heading", (24, 12, 1192, 71), "textbox", 0, objects={
        "general": [{"properties": {"paragraphs": [
            {"textRuns": [{"value": "Where did lab requests get stuck?",
                           "textStyle": {"fontSize": "24pt", "fontWeight": "bold"}}]},
            {"textRuns": [{"value": "Made-up lab data | January to June 2026",
                           "textStyle": {"fontSize": "12pt", "color": "#52646A"}}]},
        ]}}],
    })
    for i, name in enumerate(("Site", "Test", "Priority", "Month received")):
        add_visual(name + " filter", (24 + i * 300, 86, 292, 72), "slicer", i + 1,
                   {"Values": [projection(name, column=True, active=True)]},
                   objects={"data": [{"properties": {"mode": literal("'Dropdown'")}}]})
    for i, name in enumerate(("Requests received", "Tests finished", "Finished late %",
                              "Median turnaround (h)", "Still open", "Open and overdue")):
        add_visual(name, (24 + i * 200, 171, 192, 95), "cardVisual", i + 5,
                   {"Data": [projection(name)]})

    month = projection("Month received", column=True, active=True)
    site = projection("Site", column=True, active=True)
    add_visual("Monthly late trend", (24, 282, 580, 254), "lineChart", 11,
               {"Category": [month], "Y": [projection("Finished late %")]},
               title="How often were tests late?", sort=(month, "Ascending"))
    add_visual("Wait vs test time", (620, 282, 596, 254), "clusteredColumnChart", 12,
               {"Category": [site], "Y": [projection("Average wait (h)"),
                                          projection("Average test time (h)")]},
               title="Waiting vs testing", sort=(site, "Ascending"))

    late = projection("Tests finished late")
    columns = [projection("Site", column=True), projection("Test", column=True),
               projection("Tests finished"), late, projection("Finished late %"),
               projection("Average wait (h)"), projection("Average test time (h)"),
               projection("Still open"), projection("Open and overdue")]
    add_visual("Site and test details", (24, 551, 1192, 274), "tableEx", 13,
               {"Values": columns}, title="Which site and test had the most late requests?",
               sort=(late, "Descending"))


def build(output):
    report_folder = output / f"{PROJECT}.Report"
    model_folder = output / f"{PROJECT}.SemanticModel"
    write_json(output / f"{PROJECT}.pbip", {
        "version": "1.0", "artifacts": [{"report": {"path": report_folder.name}}],
    }, "pbip/pbipProperties/1.0.0/schema.json")
    write_json(report_folder / "definition.pbir", {
        "version": "4.0", "datasetReference": {"byPath": {"path": "../" + model_folder.name}},
    }, "item/report/definitionProperties/2.0.0/schema.json")
    write_model(model_folder)
    definition = report_folder / "definition"
    write_json(definition / "version.json", {"version": "2.0.0"},
               REPORT_SCHEMA + "versionMetadata/1.0.0/schema.json")
    theme = "CY26SU02"
    write_json(definition / "report.json", {
        "themeCollection": {"baseTheme": {
            "name": theme, "type": "SharedResources",
            "reportVersionAtImport": {"visual": "2.6.0", "report": "3.1.0", "page": "2.3.0"},
        }},
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                              "items": [{"name": theme, "path": f"BaseThemes/{theme}.json",
                                         "type": "BaseTheme"}]}],
    }, REPORT_SCHEMA + "report/3.2.0/schema.json")
    write_json(report_folder / "StaticResources" / "SharedResources" / "BaseThemes" / f"{theme}.json",
               {"name": theme, "dataColors": ["#157E70", "#547A9F", "#C77C3D"],
                "background": "#FFFFFF", "foreground": "#20323B", "tableAccent": "#157E70"})
    write_page(definition / "pages")
    print(f"Open {output / (PROJECT + '.pbip')} in Power BI Desktop.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "power-bi",
                        help="Folder for the generated Power BI project")
    build(parser.parse_args().output)


if __name__ == "__main__":
    main()
