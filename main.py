#!/usr/bin/env python3
"""METAR/TAF Decoder CLI - Parses aviation weather reports."""

import sys
import re
from dataclasses import dataclass
from enum import Enum


class ReportType(Enum):
    METAR = "METAR"
    TAF = "TAF"


@dataclass
class Wind:
    direction: str
    speed: int
    gusts: int | None = None


@dataclass
class Visibility:
    value: int
    unit: str


@dataclass
class CloudLayer:
    coverage: str
    height: int
    height_unit: str = "ft"


@dataclass
class WeatherPhenomenon:
    pass


@dataclass
class Weather:
    phenomena: list = None
    visibility: Visibility | None = None
    remarks: str = ""


@dataclass
class Temperature:
    value: int
    dew_point: int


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
    remarks: str = ""
    raw_text: str = ""


def parse_metar(report_text: str) -> METARReport:
    """Parse a METAR report text into structured data."""
    report_text = report_text.strip()
    
    if report_text.upper().startswith("METAR "):
        report_text = report_text[6:].strip()
    elif report_text.upper().startswith("TAF "):
        report_text = report_text[4:].strip()
    
    parts = report_text.split()
    icao = parts[0] if parts else ""
    remaining = parts[1:] if len(parts) > 1 else []
    
    # Parse time
    time_str = remaining[0] if len(remaining) > 0 else "000000"
    day = time_str[4:6] if len(time_str) >= 6 else "01"
    hour = time_str[0:2] if len(time_str) >= 2 else "00"
    minute = time_str[2:4] if len(time_str) >= 4 else "00"
    
    # Parse wind
    wind = parse_wind(remaining)
    
    # Parse visibility
    visibility = parse_visibility(remaining)
    
    # Parse clouds
    clouds = parse_clouds(remaining)
    
    # Parse temperature and dew point
    temp_data = parse_temperature_dewpoint(remaining)
    
    # Parse altimeter
    altimeter = parse_altimeter(remaining)
    
    return METARReport(
        report_type=ReportType.METAR,
        icao=icao,
        time_str=f"{day}{hour}:{minute}00Z",
        wind=wind,
        visibility=visibility,
        clouds=clouds,
        temperature=Temperature(
            value=temp_data.get("temp", 0),
            dew_point=temp_data.get("dew_point", 0)
        ),
        altimeter=altimeter,
        raw_text=report_text
    )


def parse_wind(parts: list) -> Wind:
    """Parse wind information from report parts."""
    direction = "000"
    speed = 0
    gusts = None
    
    full_text = " ".join(parts)
    
    # Handle VRB (variable)
    if re.search(r'VRB', full_text, re.IGNORECASE):
        direction = "VRB"
        vrb_match = re.search(r'VRB(\d{2,3})KT', full_text, re.IGNORECASE)
        if vrb_match:
            try:
                speed = int(vrb_match.group(1))
            except ValueError:
                pass
        return Wind(direction=direction, speed=speed, gusts=gusts)
    
    # Check for gusts pattern (e.g., "25015G20KT")
    gust_match = re.search(r'(\d{2,3})G(\d{2,3})KT', full_text)
    if gust_match:
        try:
            speed = int(gust_match.group(1)) if not speed else speed
            gusts = int(gust_match.group(2))
        except ValueError:
            pass
    
    # Find wind component in first few parts
    for i, part in enumerate(parts[:3]):
        kt_index = part.upper().find("KT")
        if kt_index > 0:
            wind_part = part[:kt_index]
            if len(wind_part) >= 3:
                try:
                    direction = wind_part[:3]
                    speed_val = wind_part[3:kt_index]
                    speed = int(speed_val) if speed_val.isdigit() else 0
                except (ValueError, IndexError):
                    pass
            break
    
    return Wind(direction=direction, speed=speed, gusts=gusts)


def parse_visibility(parts: list) -> Visibility:
    """Parse visibility from report parts."""
    for part in parts:
        lower = part.lower()
        if lower.endswith("sm") or lower.endswith("s m"):
            value_str = part[:-2]
            try:
                value = int(value_str)
                return Visibility(value=value, unit="SM")
            except ValueError:
                pass
        elif lower.endswith("m") and not lower.endswith("km"):
            value_str = part[:-1]
            try:
                value = int(value_str)
                return Visibility(value=value, unit="M")
            except ValueError:
                pass
    
    return Visibility(value=10, unit="SM")


def parse_clouds(parts: list) -> list[CloudLayer]:
    """Parse cloud layer information."""
    clouds = []
    i = 0
    while i < len(parts):
        part = parts[i]
        coverage = part.upper()
        if coverage in ["FEW", "SCT", "BKN", "OVC"] and i + 1 < len(parts):
            height_part = parts[i + 1]
            height_match = re.search(r'(\d{2,3})', height_part)
            height_ft = 0
            if height_match:
                try:
                    height_ft = int(height_match.group(1)) * 100
                except ValueError:
                    pass
            clouds.append(CloudLayer(coverage=coverage, height=height_ft, height_unit="ft"))
            i += 2
        else:
            i += 1
    
    if not clouds:
        clouds.append(CloudLayer(coverage="NSC", height=0, height_unit="ft"))
    
    return clouds


def parse_temperature_dewpoint(parts: list) -> dict:
    """Parse temperature and dew point."""
    result = {"temp": 0, "dew_point": 0}
    
    for part in parts:
        if "/" in part:
            try:
                temp_str, dp_str = part.split("/", 1)
                result["temp"] = int(temp_str) if temp_str.lstrip('-').isdigit() else 0
                result["dew_point"] = int(dp_str) if dp_str.lstrip('-').isdigit() else 0
            except (ValueError, IndexError):
                pass
    
    return result


def parse_altimeter(parts: list) -> Altimeter:
    """Parse altimeter setting."""
    for part in parts:
        if part.startswith("A") and len(part) >= 5:
            try:
                hpa_value = int(part[1:])
                in_hg = round(hpa_value / 100, 2)
                return Altimeter(in_hg=in_hg, hpa=hpa_value)
            except (ValueError, IndexError):
                pass
    
    return Altimeter(in_hg=29.92, hpa=1013)


def decode_report(report_text: str) -> METARReport:
    """Main function to decode a METAR or TAF report."""
    return parse_metar(report_text)


def format_report(report: METARReport) -> str:
    """Format a METAR report as human-readable string."""
    lines = [
        f"METAR Report for {report.icao} ({report.report_type.value})",
        f"Time: {report.time_str}",
        f"Wind: {report.wind.direction} at {report.wind.speed} knots",
    ]
    
    if report.wind.gusts:
        lines[-1] += f" (gusts to {report.wind.gusts} knots)"
    
    lines.extend([
        f"Visibility: {report.visibility.value} {report.visibility.unit}",
        f"Clouds:",
    ])
    
    for cloud in report.clouds:
        height_str = f"{cloud.height // 100}" if cloud.height >= 100 else str(cloud.height)
        lines[-1] += f"  {cloud.coverage}{height_str} ({(cloud.height // 100)}00 ft)"
    
    lines.extend([
        f"Temperature: {report.temperature.value}°C / Dew point: {report.temperature.dew_point}°C",
        f"Altimeter: {report.altimeter.in_hg} inHg ({report.altimeter.hpa} hPa)",
    ])
    
    if report.raw_text:
        lines.append(f"Raw: {report.raw_text[:50]}...")
    
    return "\n".join(lines)


def main():
    """Main entry point for the CLI."""
    if len(sys.argv) < 2:
        print("Usage: python main.py \"<report METAR/TAF>\" [--icao ICAO] [--output FORMAT]")
        print("Example: python main.py \"METAR KJFK 091853Z 25015G20KT 10SM FEW020 SCT150 23/12 A3012\" --icao KJFK")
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
    
    report = decode_report(report_text)
    
    if output_format == "json":
        import json
        report_dict = {
            "report_type": report.report_type.value,
            "icao": report.icao,
            "time": report.time_str,
            "wind": {
                "direction": report.wind.direction,
                "speed_knots": report.wind.speed,
                "gusts_knots": report.wind.gusts
            },
            "visibility": {
                "value": report.visibility.value,
                "unit": report.visibility.unit
            },
            "clouds": [
                {"coverage": c.coverage, "height_ft": c.height}
                for c in report.clouds
            ],
            "temperature": {
                "value_c": report.temperature.value,
                "dew_point_c": report.temperature.dew_point
            },
            "altimeter": {
                "in_hg": report.altimeter.in_hg,
                "hpa": report.altimeter.hpa
            }
        }
        print(json.dumps(report_dict, indent=2))
    else:
        print(format_report(report))


if __name__ == "__main__":
    main()