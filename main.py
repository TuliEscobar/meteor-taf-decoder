#!/usr/bin/env python3
"""METAR/TAF Decoder CLI - Parses ICAO & FAA aviation weather reports (Zero external dependencies)."""

import sys
import re
import json
from dataclasses import dataclass, field
from enum import Enum


class ReportType(Enum):
    METAR = "METAR"
    TAF = "TAF"


@dataclass
class Wind:
    direction: str
    speed: int
    gusts: int | None = None
    unit: str = "KT"


@dataclass
class Visibility:
    value: int
    unit: str
    cavok: bool = False


@dataclass
class CloudLayer:
    coverage: str
    height: int
    cloud_type: str | None = None
    height_unit: str = "ft"


@dataclass
class Temperature:
    value: int | None
    dew_point: int | None


@dataclass
class Altimeter:
    in_hg: float
    hpa: int


@dataclass
class METARReport:
    report_type: ReportType
    icao: str
    time_str: str
    wind: Wind
    visibility: Visibility
    clouds: list[CloudLayer]
    temperature: Temperature
    altimeter: Altimeter
    phenomena: list[str] = field(default_factory=list)
    flight_category: str = "VFR"
    remarks: str = ""
    raw_text: str = ""


WX_CODES = {
    "TS": "Thunderstorm",
    "TSRA": "Thunderstorm with Rain",
    "+TSRA": "Heavy Thunderstorm with Rain",
    "-RA": "Light Rain",
    "RA": "Moderate Rain",
    "+RA": "Heavy Rain",
    "SHRA": "Rain Showers",
    "-SHRA": "Light Rain Showers",
    "SN": "Snow",
    "-SN": "Light Snow",
    "FG": "Fog",
    "BR": "Mist",
    "HZ": "Haze",
    "DZ": "Drizzle",
    "SQ": "Squalls",
    "GR": "Hail",
}


def parse_wind(full_text: str) -> Wind:
    match = re.search(r'\b(\d{3}|VRB)(\d{2,3})(?:G(\d{2,3}))?(KT|MPS)\b', full_text)
    if match:
        direction = match.group(1)
        speed = int(match.group(2))
        gusts = int(match.group(3)) if match.group(3) else None
        unit = match.group(4)
        return Wind(direction=direction, speed=speed, gusts=gusts, unit=unit)
    return Wind(direction="000", speed=0, gusts=None, unit="KT")


def parse_visibility(parts: list[str], full_text: str) -> Visibility:
    if "CAVOK" in parts:
        return Visibility(value=10000, unit="M", cavok=True)

    sm_match = re.search(r'\b(P?\d+(?:/\d+)?)\s*SM\b', full_text)
    if sm_match:
        raw_val = sm_match.group(1).lstrip("P")
        if "/" in raw_val:
            num, den = raw_val.split("/", 1)
            val = max(1, round(int(num) / int(den)))
        else:
            val = int(raw_val)
        return Visibility(value=val, unit="SM")

    for part in parts[1:]:
        if re.fullmatch(r'\d{4}', part):
            return Visibility(value=int(part), unit="M")

    return Visibility(value=10, unit="SM")


def parse_clouds(parts: list[str], cavok: bool) -> list[CloudLayer]:
    if cavok:
        return [CloudLayer(coverage="CAVOK", height=5000)]

    clouds: list[CloudLayer] = []
    for part in parts:
        m = re.fullmatch(r'(FEW|SCT|BKN|OVC|VV)(\d{3})(CB|TCU)?', part.upper())
        if m:
            clouds.append(
                CloudLayer(
                    coverage=m.group(1),
                    height=int(m.group(2)) * 100,
                    cloud_type=m.group(3),
                )
            )
        elif part.upper() in ("CLR", "SKC", "NSC", "NCD"):
            clouds.append(CloudLayer(coverage=part.upper(), height=0))

    if not clouds:
        clouds.append(CloudLayer(coverage="NSC", height=0))
    return clouds


def parse_temperature_dewpoint(parts: list[str]) -> Temperature:
    def decode_val(s: str) -> int:
        return -int(s[1:]) if s.startswith("M") else int(s)

    for part in parts:
        m = re.fullmatch(r'(M?\d{2})/(M?\d{2})', part)
        if m:
            return Temperature(value=decode_val(m.group(1)), dew_point=decode_val(m.group(2)))
    return Temperature(value=None, dew_point=None)


def parse_altimeter(parts: list[str]) -> Altimeter:
    for part in parts:
        m_a = re.fullmatch(r'A(\d{4})', part)
        if m_a:
            in_hg = round(int(m_a.group(1)) / 100.0, 2)
            hpa = round(in_hg * 33.8639)
            return Altimeter(in_hg=in_hg, hpa=hpa)
        m_q = re.fullmatch(r'Q(\d{4})', part)
        if m_q:
            hpa = int(m_q.group(1))
            in_hg = round(hpa / 33.8639, 2)
            return Altimeter(in_hg=in_hg, hpa=hpa)
    return Altimeter(in_hg=29.92, hpa=1013)


def parse_phenomena(parts: list[str]) -> list[str]:
    found = []
    for p in parts:
        up = p.upper()
        if up in WX_CODES:
            found.append(f"{up} ({WX_CODES[up]})")
    return found


def compute_flight_category(vis: Visibility, clouds: list[CloudLayer]) -> str:
    vis_sm = vis.value if vis.unit == "SM" else vis.value / 1609.34
    ceilings = [c.height for c in clouds if c.coverage in ("BKN", "OVC", "VV") and c.height > 0]
    ceiling = min(ceilings) if ceilings else 99999

    if vis_sm < 1 or ceiling < 500:
        return "LIFR"
    if vis_sm < 3 or ceiling < 1000:
        return "IFR"
    if vis_sm <= 5 or ceiling <= 3000:
        return "MVFR"
    return "VFR"


def decode_report(report_text: str, override_icao: str = "") -> METARReport:
    raw_clean = report_text.strip()
    upper = raw_clean.upper()

    rtype = ReportType.METAR
    body = raw_clean
    if upper.startswith("TAF "):
        rtype = ReportType.TAF
        body = raw_clean[4:].strip()
    elif upper.startswith("METAR ") or upper.startswith("SPECI "):
        body = raw_clean[6:].strip()

    rmk_split = re.split(r'\bRMK\b', body, maxsplit=1)
    main_section = rmk_split[0].strip()
    remarks = rmk_split[1].strip() if len(rmk_split) > 1 else ""

    parts = main_section.split()
    icao = override_icao.upper() if override_icao else (parts[0].upper() if parts else "XXXX")

    time_formatted = "N/A"
    for p in parts[1:3]:
        tm = re.fullmatch(r'(\d{2})(\d{2})(\d{2})Z', p)
        if tm:
            time_formatted = f"Day {tm.group(1)} at {tm.group(2)}:{tm.group(3)} UTC"
            break

    wind = parse_wind(main_section)
    vis = parse_visibility(parts, main_section)
    clouds = parse_clouds(parts, vis.cavok)
    temp = parse_temperature_dewpoint(parts)
    alt = parse_altimeter(parts)
    wx = parse_phenomena(parts)
    flt_cat = compute_flight_category(vis, clouds)

    return METARReport(
        report_type=rtype,
        icao=icao,
        time_str=time_formatted,
        wind=wind,
        visibility=vis,
        clouds=clouds,
        temperature=temp,
        altimeter=alt,
        phenomena=wx,
        flight_category=flt_cat,
        remarks=remarks,
        raw_text=raw_clean,
    )


def format_report(report: METARReport) -> str:
    wind_str = "Calm" if report.wind.speed == 0 else f"{report.wind.direction}° at {report.wind.speed} {report.wind.unit}"
    if report.wind.gusts:
        wind_str += f" (gusting to {report.wind.gusts} {report.wind.unit})"

    vis_str = "CAVOK (>= 10 km)" if report.visibility.cavok else f"{report.visibility.value} {report.visibility.unit}"
    cloud_str = ", ".join(
        c.coverage if c.height == 0 else f"{c.coverage} at {c.height} ft{f' ({c.cloud_type})' if c.cloud_type else ''}"
        for c in report.clouds
    )
    temp_str = (
        f"{report.temperature.value}°C / Dew Point {report.temperature.dew_point}°C"
        if report.temperature.value is not None
        else "N/A (Forecast)"
    )

    lines = [
        f"=== {report.report_type.value} Report for {report.icao} [{report.flight_category}] ===",
        f"Time:        {report.time_str}",
        f"Wind:        {wind_str}",
        f"Visibility:  {vis_str}",
        f"Clouds:      {cloud_str}",
        f"Weather:     {', '.join(report.phenomena) if report.phenomena else 'None significant'}",
        f"Temperature: {temp_str}",
        f"Pressure:    QNH {report.altimeter.hpa} hPa ({report.altimeter.in_hg:.2f} inHg)",
    ]
    if report.remarks:
        lines.append(f"Remarks:     {report.remarks}")
    lines.append(f"Raw:         {report.raw_text}")
    return "\n".join(lines)


def format_table(report: METARReport) -> str:
    rows = [
        ("Station", report.icao),
        ("Type", report.report_type.value),
        ("Flight Cat", report.flight_category),
        ("Time", report.time_str),
        ("Wind", f"{report.wind.direction} @ {report.wind.speed}{f'G{report.wind.gusts}' if report.wind.gusts else ''} {report.wind.unit}"),
        ("Visibility", "CAVOK" if report.visibility.cavok else f"{report.visibility.value} {report.visibility.unit}"),
        ("Clouds", ", ".join(f"{c.coverage} {c.height}ft" for c in report.clouds)),
        ("Temp / Dew", f"{report.temperature.value}°C / {report.temperature.dew_point}°C" if report.temperature.value is not None else "N/A"),
        ("Pressure", f"{report.altimeter.hpa} hPa / {report.altimeter.in_hg:.2f} inHg"),
    ]
    border = "+" + "-" * 14 + "+" + "-" * 44 + "+"
    out = [border]
    for k, v in rows:
        out.append(f"| {k:<12} | {str(v)[:42]:<42} |")
    out.append(border)
    return "\n".join(out)


def main():
    if len(sys.argv) < 2:
        print('Usage: python main.py "<METAR/TAF string>" [--icao ICAO] [--output human|json|table]')
        print('Example: python main.py "METAR LEPA 101330Z 24016G26KT 9999 FEW025 BKN045 17/11 Q1018" --output human')
        sys.exit(1)

    report_text = sys.argv[1]
    icao = ""
    output_format = "human"

    args = sys.argv[2:]
    i = 0
    while i < len(args):
        if args[i] == "--icao" and i + 1 < len(args):
            icao = args[i + 1]
            i += 2
        elif args[i] == "--output" and i + 1 < len(args):
            output_format = args[i + 1].lower()
            i += 2
        else:
            i += 1

    report = decode_report(report_text, override_icao=icao)

    if output_format == "json":
        report_dict = {
            "report_type": report.report_type.value,
            "icao": report.icao,
            "flight_category": report.flight_category,
            "time": report.time_str,
            "wind": {
                "direction": report.wind.direction,
                "speed": report.wind.speed,
                "gusts": report.wind.gusts,
                "unit": report.wind.unit,
            },
            "visibility": {
                "value": report.visibility.value,
                "unit": report.visibility.unit,
                "cavok": report.visibility.cavok,
            },
            "phenomena": report.phenomena,
            "clouds": [
                {"coverage": c.coverage, "height_ft": c.height, "type": c.cloud_type}
                for c in report.clouds
            ],
            "temperature": {
                "value_c": report.temperature.value,
                "dew_point_c": report.temperature.dew_point,
            },
            "altimeter": {
                "in_hg": report.altimeter.in_hg,
                "hpa": report.altimeter.hpa,
            },
            "remarks": report.remarks,
            "raw": report.raw_text,
        }
        print(json.dumps(report_dict, indent=2))
    elif output_format == "table":
        print(format_table(report))
    else:
        print(format_report(report))


if __name__ == "__main__":
    main()
