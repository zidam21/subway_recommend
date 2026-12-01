"""Build monthly station activity and weekday alighting estimates from saved releases."""

import csv
from collections import defaultdict
from collections.abc import Callable
from datetime import date
from pathlib import Path
from statistics import median

from openpyxl import load_workbook


HOURS = ("07", "08", "18", "19")
ACTIVITY_HOURS = (*HOURS, "all")
HOLIDAYS = {2025: {3, 6, 7, 8, 9}, 2026: {5, 9}}
SEOUL_MONTH = "서울 열린데이터광장 OA-12252 2026-10 시간대별 승하차 월합계"
SEOUL_DAILY = "서울교통공사 15048032 2025-10 일별 하차"
KORAIL_MONTH = "코레일 2026-10 시간대별 승하차 월합계"
NAMYANGJU_DAILY = "남양주도시공사 2026-10 일별 시간대별 승하차"
INCHEON_MONTH = "인천교통공사 2026-10 역 시간대별 통행량"
INCHEON_DAILY = "인천교통공사 15159353 2025-10 일별 하차"
LINE_ALIASES = {
    "경부선": "1호선", "경인선": "1호선", "경원선": "1호선", "장항선": "1호선",
    "일산선": "3호선", "과천선": "4호선", "안산선": "4호선",
    "9호선2~3단계": "9호선", "분당선": "수인분당선", "수인선": "수인분당선",
}
KORAIL_SHARED_GATES = {
    ("경부선", "금정"): {"4호선"},
    ("경원선", "청량리"): {"수인분당선"},
    ("경원선", "왕십리"): {"수인분당선"},
    **{("안산선", station): {"수인분당선"} for station in (
        "한대앞", "중앙", "고잔", "초지", "안산", "신길온천", "정왕", "오이도"
    )},
}

Key = tuple[str, str, str]
Alighting = dict[Key, tuple[float, str]]


def _day_ratio(values: dict[date, float], year: int) -> float | None:
    if len(values) != 31:
        return None
    workdays = [v for day, v in values.items() if day.weekday() < 5 and day.day not in HOLIDAYS[year]]
    weekends = [v for day, v in values.items() if day.weekday() >= 5]
    workday_mean = sum(workdays) / len(workdays)
    if workday_mean > 0:
        return (sum(weekends) / len(weekends)) / workday_mean
    return None


def _october_ratios(path: Path, canon: Callable[[str], str], *, incheon: bool = False) -> dict[Key, float]:
    daily: dict[Key, dict[date, float]] = defaultdict(dict)
    if not path.exists():
        return {}
    with path.open(encoding="cp949", newline="") as stream:
        for row in csv.DictReader(stream):
            if not row["수송일자"].startswith("2025-10-") or row["승하차구분"] != "하차":
                continue
            if incheon and row["호선명"] != "7":
                continue
            line = "7호선" if incheon else row["호선"]
            station = canon(row["역명"])
            day = date.fromisoformat(row["수송일자"])
            for hour in HOURS:
                separator = "시-" if incheon else "-"
                label = f"{hour}{separator}{int(hour) + 1:02}시간대"
                key = (line, station, hour)
                daily[key][day] = daily[key].get(day, 0.0) + float(row[label])
    ratios = {}
    for key, values in daily.items():
        value = _day_ratio(values, 2025)
        if value is not None:
            ratios[key] = value
    return ratios


def _legacy_alighting(legacy: Path, stations: dict[str, set[str]], canon: Callable[[str], str]) -> Alighting:
    evidence = {}
    factors = legacy / "alighting_factors.csv"
    if factors.exists():
        with factors.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                key = (row["호선"], canon(row["역명"]), row["시작 시각"])
                evidence[key] = f"{row['월합계 출처']}, k: {row['k 출처']}"

    result = {}
    for number in (2, 3, 4):
        path = legacy / f"alighting_{number}.csv"
        line = f"{number}호선"
        if line not in stations or not path.exists():
            continue
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                station, hour = canon(row["역명"]), row["시작 시각"]
                value = row["평일 하루 평균 하차 인원"]
                if station in stations[line] and hour in HOURS and value.strip():
                    key = (line, station, hour)
                    note = f"기존 {path.name} 산출값 보존"
                    if key in evidence:
                        note += f" ({evidence[key]})"
                    result[key] = (float(value), note)
    return result


def _median_by_line_hour(values: dict[Key, float]) -> tuple[dict[tuple[str, str], float], dict[str, float]]:
    line_groups = defaultdict(list)
    hour_groups = defaultdict(list)
    for (line, _, hour), value in values.items():
        line_groups[line, hour].append(value)
        hour_groups[hour].append(value)
    return (
        {key: median(series) for key, series in line_groups.items()},
        {hour: median(series) for hour, series in hour_groups.items()},
    )


def read_ridership(
    raw: Path,
    legacy: Path,
    stations: dict[str, set[str]],
    canon: Callable[[str], str],
) -> tuple[Alighting, dict[Key, float]]:
    """Return weekday alighting estimates with provenance and monthly activity totals."""
    departures: dict[Key, float] = {}
    activity: dict[Key, float] = {}
    sources: dict[Key, str] = {}
    shared_gate_keys: set[Key] = set()
    with (raw / "seoul-ridership-202610.csv").open(encoding="cp949", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["사용월"] != "202610":
                continue
            label = row["호선명"]
            line, station = LINE_ALIASES.get(label, label), canon(row["지하철역"])
            if station not in stations.get(line, set()):
                continue
            activity_key = (line, station, "all")
            total = sum(float(value) for column, value in row.items() if column.endswith(("승차인원", "하차인원")))
            activity[activity_key] = activity.get(activity_key, 0.0) + total
            for hour in HOURS:
                prefix = f"{hour}시-{int(hour) + 1:02}시"
                key = (line, station, hour)
                boarded = float(row[f"{prefix} 승차인원"])
                alighted = float(row[f"{prefix} 하차인원"])
                departures[key] = departures.get(key, 0.0) + alighted
                activity[key] = activity.get(key, 0.0) + boarded + alighted
                sources[key] = SEOUL_MONTH

    ratios = _october_ratios(raw / "seoul-daily-ridership-2025.csv", canon)
    ratio_sources = dict.fromkeys(ratios, SEOUL_DAILY)
    incheon_ratios = _october_ratios(raw / "incheon-daily-ridership-2025-202606.csv", canon, incheon=True)
    ratios.update(incheon_ratios)
    ratio_sources.update(dict.fromkeys(incheon_ratios, INCHEON_DAILY))
    incheon_path = raw / "incheon-ridership-202610.xlsx"
    if "7호선" in stations and incheon_path.exists():
        workbook = load_workbook(incheon_path, read_only=True, data_only=True)
        rows = iter(workbook["7호선"].values)
        columns = next(row for row in rows if row[3] == "05시")
        boarded = {}
        station = ""
        for row in rows:
            if row[0]:
                station = canon(row[0])
            if station not in stations["7호선"]:
                continue
            if row[1] == "승차":
                boarded[station] = row
            if row[1] == "하차" and station in boarded:
                for hour in ACTIVITY_HOURS:
                    key = ("7호선", station, hour)
                    index = 2 if hour == "all" else columns.index(f"{hour}시")
                    activity.setdefault(key, float(row[index]) + float(boarded[station][index]))
                    if hour in HOURS:
                        departures.setdefault(key, float(row[index]))
                        sources.setdefault(key, INCHEON_MONTH)
        workbook.close()

    namyangju_path = raw / "jinjeop-daily-ridership-202610.xlsx"
    if namyangju_path.exists():
        workbook = load_workbook(namyangju_path, read_only=True, data_only=True)
        for sheet in workbook.worksheets:
            line, label = sheet.title.split(maxsplit=1)
            station = canon(label.removesuffix("역"))
            if station not in stations.get(line, set()):
                continue
            rows = iter(sheet.values)
            columns = next(rows)
            by_kind: dict[str, dict[date, tuple]] = defaultdict(dict)
            for row in rows:
                if isinstance(row[0], str) and row[0].startswith("2026/10/") and row[1] in {"승차", "하차"}:
                    day = date.fromisoformat(row[0].replace("/", "-"))
                    by_kind[row[1]][day] = row
            if not all(len(by_kind[kind]) == 31 for kind in ("승차", "하차")):
                continue
            for hour in ACTIVITY_HOURS:
                column = "합계" if hour == "all" else f"{hour}~{int(hour) + 1:02}"
                index = columns.index(column)
                key = (line, station, hour)
                alighted = {day: float(row[index]) for day, row in by_kind["하차"].items()}
                boarded = sum(float(row[index]) for row in by_kind["승차"].values())
                activity.setdefault(key, boarded + sum(alighted.values()))
                if hour == "all":
                    continue
                departures.setdefault(key, sum(alighted.values()))
                sources.setdefault(key, NAMYANGJU_DAILY)
                ratio = _day_ratio(alighted, 2026)
                if ratio is not None and key not in ratios:
                    ratios[key] = ratio
                    ratio_sources[key] = NAMYANGJU_DAILY
        workbook.close()

    korail_path = raw / "korail-ridership-202610.xlsx"
    if korail_path.exists():
        workbook = load_workbook(korail_path, read_only=True, data_only=True)
        rows = iter(workbook["(10월) 시간대별 승하차"].values)
        columns = next(row for row in rows if row[:3] == ("노선명", "역명", "구분"))
        records = defaultdict(dict)
        for row in rows:
            source_line, label, kind = row[:3]
            if label and kind in {"승차", "하차"}:
                records[source_line, canon(label)][kind] = row
        workbook.close()
        for (source_line, station), by_kind in records.items():
            if set(by_kind) != {"승차", "하차"}:
                continue
            display_line = LINE_ALIASES.get(source_line, source_line)
            shared_lines = KORAIL_SHARED_GATES.get((source_line, station), set())
            for line in {display_line, *shared_lines}:
                if station not in stations.get(line, set()):
                    continue
                source = f"{KORAIL_MONTH} ({source_line})"
                if line in shared_lines:
                    source += " 공유 개찰구 대체자료"
                for hour in ACTIVITY_HOURS:
                    key = (line, station, hour)
                    column = "합계" if hour == "all" else f"{hour}시"
                    index = columns.index(column)
                    if key not in activity:
                        activity[key] = sum(float(row[index]) for row in by_kind.values())
                    if hour in HOURS and key not in departures:
                        departures[key] = float(by_kind["하차"][index])
                        sources[key] = source
                        if line in shared_lines:
                            shared_gate_keys.add(key)

    alighting = _legacy_alighting(legacy, stations, canon)
    line_ratio, hour_ratio = _median_by_line_hour(ratios)
    for key, monthly_total in departures.items():
        if key in alighting:
            continue
        line, _, hour = key
        if key in ratios:
            prefix, ratio_note, ratio = "산출", ratio_sources[key] + " 동일 역·시간 k", ratios[key]
        elif (line, hour) in line_ratio:
            prefix, ratio_note, ratio = "대체 추정", "동일 노선·시간대 k 중앙값", line_ratio[line, hour]
        elif hour in hour_ratio:
            prefix, ratio_note, ratio = "대체 추정", "확보한 역의 동일 시간대 k 중앙값", hour_ratio[hour]
        else:
            continue
        alighting[key] = (monthly_total / (20 + 11 * ratio), f"{prefix} ({sources[key]}, {ratio_note}, 20일/11일)")

    line_alighting, hour_alighting = _median_by_line_hour({
        key: value for key, (value, _) in alighting.items() if key not in shared_gate_keys
    })
    line_activity, hour_activity = _median_by_line_hour({
        key: value for key, value in activity.items()
        if value > 0 and key not in shared_gate_keys
    })
    for line, station_names in stations.items():
        for station in station_names:
            activity_notes = []
            for hour in ACTIVITY_HOURS:
                key = (line, station, hour)
                if key not in activity:
                    if (line, hour) in line_activity:
                        activity[key] = line_activity[line, hour]
                        level = "동일 노선"
                    else:
                        activity[key] = hour_activity[hour]
                        level = "확보한 전체 역"
                    activity_notes.append((hour, f"승하차 월합계 {level} 중앙값으로 대체"))
            for hour in HOURS:
                key = (line, station, hour)
                if key not in alighting:
                    if (line, hour) in line_alighting:
                        value, level = line_alighting[line, hour], "동일 노선"
                    else:
                        value, level = hour_alighting[hour], "확보한 전체 역"
                    alighting[key] = (value, f"대체 추정 (역별 하차 월합계 결측, {level} 동일 시간대 평일 하차 산출값 중앙값)")
                note_suffix = [note for start, note in activity_notes if start == hour]
                note_suffix.extend(f"일합산 {note}" for start, note in activity_notes if start == "all")
                if note_suffix:
                    value, note = alighting[key]
                    alighting[key] = (value, f"{note}. {' / '.join(note_suffix)}")

    return alighting, activity
