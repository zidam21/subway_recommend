"""공개 자료와 출처가 표시된 대체값으로 확장 추천 자료를 만든다."""

import csv
import json
import re
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from statistics import median

from network_ridership import read_ridership
from network_timetable import read_timetables


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import subway_recommend as model


DATA = ROOT / "data"
RAW = DATA / "raw"
OUT = DATA / "network"
HOURS = model.HOURS
LINE_CARS = dict(zip([f"{i}호선" for i in range(1, 10)] + ["수인분당선"], (10, 10, 10, 10, 8, 8, 8, 6, 6, 6)))
STATION_ALIASES = {
    "서울": "서울역", "신수원": "수원", "지하서울역": "서울역",
    "당고개": "불암산", "이수": "총신대입구", "동대문운동장": "동대문역사문화공원",
    "능길": "신길온천", "신길온": "신길온천", "성내": "잠실나루", "신천": "잠실새내",
    "남동인더스": "남동인더스파크",
}
CORAIL_BOUNDARY = {
    ("1호선", True): (93, 95, 50, 30), ("1호선", False): (23, 31, 62, 62),
    ("수인분당선", True): (82, 118, 66, 50), ("수인분당선", False): (56, 75, 101, 84),
}
SHARED_TRACK_LINES = {"4호선", "수인분당선"}
SHARED_TRACK_STATIONS = {"한대앞", "중앙", "고잔", "초지", "안산", "신길온천", "정왕", "오이도"}


def canon(value):
    """자료원별 별칭과 괄호 부역명을 정규화한다."""
    value = re.sub(r"\([^)]*\)|\s+방면$", "", value.strip())
    value = "".join(value.split())
    return STATION_ALIASES.get(value, value)


def line_name(value):
    """숫자 호선 및 수인분당선 원본 표기를 통일한다."""
    value = value.strip()
    if value.isdecimal():
        return value + "호선"
    if value in {"수인분당", "수인분당선", "분당", "분당선", "수인", "수인선"}:
        return "수인분당선"
    return value


def read_file(name, encoding="utf-8-sig"):
    """공식 다운로드 CSV를 원본 인코딩으로 읽는다."""
    with (RAW / name).open(encoding=encoding, newline="") as stream:
        return list(csv.DictReader(stream))


def seconds(value):
    """환승 거리 자료의 분:초를 파싱하고 구조적 0이나 공란을 제외한다."""
    if not value or ":" not in value:
        return None
    minute, second = value.split(":", 1)
    return (60 * int(minute) + int(second)) or None


def door_number(car, door, line):
    """호차와 문 번호가 일반열차 편성의 범위에 있으면 전역 문 위치로 바꾼다."""
    car, door = car.strip(), door.strip()
    if car.isdigit() and door.isdigit() and 1 <= int(car) <= LINE_CARS[line] and 1 <= int(door) <= 4:
        return model.door_index(int(car), int(door))
    return None


def read_transfer_sources(stations, codes, neighbours, terminals):
    """방향별 소요시간·문 번호와 노선쌍 단위 거리 자료를 읽는다."""
    pairs, metro, national, distances = set(), defaultdict(list), defaultdict(set), {}

    def pair(station, line, target):
        """두 노선에 실제로 존재하는 환승역만 등록한다."""
        if line != target and station in stations.get(line, ()) and station in stations.get(target, ()):
            pairs.add((station, line, target))
            pairs.add((station, target, line))
            return True
        return False

    for row in read_file("directional-transfers.csv", "cp949"):
        station, line = canon(row["환승시작역"]), line_name(row["환승시작 호선"])
        target_stop = canon(row["환승 열차 방면"])
        target_code = row["환승종료역"].strip()
        connected = codes.get(target_code)
        if connected and connected[1] == target_stop:
            targets = [connected[0]]
        else:
            targets = [line for line in stations if (line, station, target_stop) in neighbours]
        eligible = [target for target in targets if target != line and station in stations.get(target, ())]
        if len(eligible) != 1 or not pair(station, line, eligible[0]):
            continue
        target = eligible[0]
        incoming = neighbours.get((line, station, canon(row["하차 열차 방면"])), set())
        outgoing = neighbours.get((target, station, target_stop), set())
        path_time = seconds(row["소요시간"])
        door = door_number(row["하차위치(호차)"], row["하차위치(문)"], line)
        if len(incoming) == len(outgoing) == 1:
            key = station, line, next(iter(incoming)), target, next(iter(outgoing))
            metro[key].append((path_time, door, row["고유번호"]))

    for row in read_file("national-fast-transfer.csv"):
        station, line, target = canon(row["역명"]), line_name(row["노선명"]), line_name(row["환승선명"])
        if not pair(station, line, target):
            continue
        into = terminals.get((line, station, canon(row["종착역명"])), set())
        out = neighbours.get((target, station, canon(row["환승이후역명"])), set())
        if not out:
            out = terminals.get((target, station, canon(row["환승기점역명"])), set())
        door = door_number(row["차량순서"], row["차량출입문번호"], line)
        if door and len(into) == len(out) == 1:
            national[station, line, next(iter(into)), target, next(iter(out))].add(door)

    for row in read_file("seoul-transfer-distances.csv"):
        station, line, target = canon(row["환승역명"]), line_name(row["호선"]), line_name(row["환승노선"])
        path_time = seconds(row["환승소요시간"])
        if path_time and pair(station, line, target):
            distances[station, line, target] = path_time, int(row["환승거리"])
    # 같은 이름이어도 서로 다른 환승 단지일 수 있어 원본에서 확인한 노선쌍만 사용한다.
    # 초지역 두 노선은 양 시간표의 정차 기록과 안산시 공용 구간 자료로 교차 확인된다.
    pair("초지", "4호선", "수인분당선")
    return pairs, metro, national, distances


def entrances_for(pairs, metro, national, distances, services, neighbours, legacy):
    """공식값 우선으로 타는 방향·갈아탈 방향별 경로를 만들고 빈칸의 근거를 남긴다."""
    can_arrive = defaultdict(set)
    can_leave = defaultdict(set)
    for (line, direction), patterns in services.items():
        for stops, _, masks, _ in patterns:
            for station, mask in zip(stops[1:], masks[1:]):
                if mask:
                    can_arrive[line, station].add(direction)
    for (line, station, _), directions in neighbours.items():
        can_leave[line, station].update(directions)
    pair_times, station_times = defaultdict(list), defaultdict(list)
    for key, rows in metro.items():
        station, line, _, target, _ = key
        for path_time, _, _ in rows:
            if path_time is not None:
                pair_times[station, line, target].append(path_time)
                station_times[station].append(path_time)
    for (station, line, target), (path_time, _) in distances.items():
        pair_times[station, line, target].append(path_time)
        station_times[station].append(path_time)
    system_median = round(median(value for values in station_times.values() for value in values))
    output = []
    for station, line, target in sorted(pairs):
        for direction in sorted(can_arrive[line, station]):
            for outgoing in sorted(can_leave[target, station]):
                key = station, line, direction, target, outgoing
                if key in legacy.routes:
                    output.append((
                        *key, legacy.fast_doors[key], legacy.transfer_seconds[station, line, target],
                        legacy.routes[key], ["기존 실험: 서울교통공사 환승거리·시설 자료 및 국가 빠른 환승 문. 미확인 설비는 기존 가정 적용."],
                        False,
                    ))
                    continue
                official = sorted(metro.get(key, ()), key=lambda item: (item[0] or 99999, item[1] or 99999))
                selected = next((row for row in official if row[0] and row[1]), None)
                if selected is None and official:
                    selected = official[0]
                path_time, door, row_id = selected or (None, None, "")
                notes = []
                official_doors = national.get(key, set())
                if not door and len(official_doors) == 1:
                    door = next(iter(official_doors))
                    notes.append("빠른 환승 문: 국토교통부 2026-11-13 방향 일치 자료.")
                elif door:
                    notes.append(f"빠른 환승 문: 서울교통공사 방향별 환승정보 {row_id}행.")
                inferred = not door
                if inferred:
                    door = LINE_CARS[line] * 2
                    notes.append("추정 기준 문: 유효한 방향별 문 번호가 없어 편성 중앙 문을 사용했습니다.")
                if path_time:
                    notes.append(f"환승 통로 시간: 서울교통공사 방향별 환승정보 {row_id}행.")
                else:
                    direct = distances.get((station, line, target))
                    reverse = distances.get((station, target, line))
                    if direct:
                        path_time = direct[0]
                        notes.append("환승 통로 시간: 서울교통공사 노선쌍 공통 소요시간.")
                    elif reverse:
                        path_time = reverse[0]
                        notes.append("추정 통로 시간: 동일 역·노선쌍의 반대 환승 방향 공개값.")
                    else:
                        values = pair_times[station, line, target] or pair_times[station, target, line]
                        if not values and {line, target} == SHARED_TRACK_LINES and station in SHARED_TRACK_STATIONS:
                            same_corridor = [
                                elapsed for adjacent in sorted(SHARED_TRACK_STATIONS)
                                for elapsed in pair_times[adjacent, line, target]
                            ]
                            if same_corridor:
                                path_time = round(median(same_corridor))
                                notes.append("추정 통로 시간: 안산시가 확인한 한대앞~오이도 공용 구간의 같은 노선쌍 환승시간 중앙값.")
                        if values:
                            path_time = round(median(values))
                            notes.append("추정 통로 시간: 동일 역·노선쌍의 공개 방면별 값 중앙값.")
                        elif path_time is None and station_times[station]:
                            path_time = round(median(station_times[station]))
                            notes.append("추정 통로 시간: 해당 역 다른 환승 통로의 공개값 중앙값.")
                        elif path_time is None:
                            path_time = system_median
                            notes.append("추정 통로 시간: 공개 방향별 환승 소요시간 전체 중앙값.")
                notes.append("추정 시설 대기: 경로별 설비 위치·대수 미확인으로 환승 문 앞에 에스컬레이터 1대 처리율을 적용했습니다.")
                route = model.TransferRoute(1, door, "기준 문 앞 환승 통로", "미확인", 1, "없음", 0)
                output.append((*key, door, path_time, [route], notes, inferred))
    return output


def load_congestion(counts, services):
    """30분 관측값을 우선 사용하고 관측 범위 밖은 표시된 대체값으로 채운다."""
    full = {}
    branches = defaultdict(list)
    directions = {"상선": "상행", "하선": "하행", "내선": "내선", "외선": "외선"}
    for row in read_file("congestion-lines-1-8.csv"):
        if row["구분"] != "평일" or row["상하구분"] not in directions:
            continue
        station, line = canon(row["역명"]), row["호선"]
        direction = directions[row["상하구분"]]
        branch = line == "2호선" and int(row["역번호"]) not in range(201, 244)
        for hour in HOURS:
            for minute in ("00", "30"):
                value = row[f"{int(hour)}시{minute}분"]
                if value:
                    if branch:
                        if float(value) > 0:
                            branches[station, hour, minute].append(float(value))
                    else:
                        full[station, line, direction, hour, minute] = float(value)
    for row in read_file("congestion-line-9-weekday.csv"):
        hour, minute = row["시작 시각"].split(":")
        if hour in HOURS:
            full[canon(row["역명"]), "9호선", row["방향"], hour, minute] = float(row["혼잡도(%)"])
    medians = defaultdict(list)
    for (_, line, direction, hour, minute), value in full.items():
        if value > 0:
            medians[line, direction, hour, minute].append(value)
    northeast = set()
    for stops, *_ in services["1호선", "상행"]:
        if "청량리" in stops:
            northeast.update(stops[stops.index("청량리") + 1:])
    output = []
    for line, station, direction, hour in sorted(counts):
        first = full.get((station, line, direction, hour, "00"))
        second = full.get((station, line, direction, hour, "30"))
        if first is not None and second is not None and first + second > 0:
            note = "혼잡도: 서울시 9호선 평일 일반열차 2026년 7월 조사 30분값 평균." if line == "9호선" else (
                "혼잡도: 서울교통공사 2026-09-30 평일 30분값 평균. 자료는 일반·급행을 별도로 집계하지 않을 수 있습니다."
            )
        elif line == "2호선" and direction in {"상행", "하행"}:
            slots = []
            for minute in ("00", "30"):
                values = branches[station, hour, minute] or [
                    value for (_, band, half), group in branches.items()
                    if band == hour and half == minute for value in group
                ]
                slots.append(round(sum(values) / len(values), 2))
            first, second = slots
            note = "추정 혼잡도: 2호선 지선의 방향 표기 대응이 확인되지 않아 같은 역의 양수 관측값 평균을 사용했습니다. 해당 역 값이 없으면 지선 전체 평균입니다."
        elif line in {"1호선", "수인분당선"}:
            inbound = (direction != "상행") if line == "1호선" and station in northeast else (direction == "상행")
            first = second = CORAIL_BOUNDARY[line, inbound][HOURS.index(hour)]
            note = "추정 혼잡도: 2019년 3월 수도권↔서울 시도 경계 해당 방향·시간대 자료를 대체 사용했습니다."
        else:
            first, second = (
                round(median(medians[line, direction, hour, minute]), 2) for minute in ("00", "30")
            )
            note = "추정 혼잡도: 같은 노선·방향·시간대의 평일 관측 중앙값을 대체 사용했습니다."
        output.append((station, line, direction, hour, first, second, note))
    return output


def transfer_volumes(pairs, monthly, legacy):
    """환승 일평균을 노선쌍과 출퇴근 시간에 배분한다."""
    station_lines = defaultdict(set)
    for station, line, target in pairs:
        station_lines[station].update((line, target))
    measured = {canon(row["역명"]): float(row["평일(일평균)"].replace(",", ""))
                for row in read_file("seoul-transfer-volumes.csv", "cp949")}
    totals = {station: sum(monthly.get((line, station, "all"), 0) for line in lines)
              for station, lines in station_lines.items()}
    median_rate = median(measured[station] / (total / 31) for station, total in totals.items()
                         if station in measured and total > 0)
    output = []
    for station, line, target in sorted(pairs):
        total = totals[station]
        weights = {part: max(1, monthly.get((part, station, "all"), 0)) for part in station_lines[station]}
        denom = sum(weights[a] * weights[b] for a, b in combinations(weights, 2))
        weight = weights[line] * weights[target] / denom
        daily = measured.get(station, total / 31 * median_rate)
        for hour in HOURS:
            key = station, line, target, hour
            activity = sum(monthly.get((part, station, hour), 0) for part in station_lines[station])
            count = round(daily * weight * 0.5 * activity / total, 2) if total else 0
            if key in legacy.transfer_alighting:
                count = legacy.transfer_alighting[key]
                note = "환승 인원: 기존 검증 자료의 평일 환승 인원에 노선쌍·시간대 몫을 적용한 추정치."
            elif station in measured:
                note = "환승 인원 추정: 공개 역별 평일 환승 일평균을 개찰 통행량으로 노선쌍·시간대에 배분했습니다."
            else:
                note = "환승 인원 추정: 관측 역의 환승/개찰 통행량 비율 중앙값으로 해당 역 규모를 추정했습니다."
            output.append((*key, count, note))
    return output


def write_table(name, header, rows):
    """정규화 산출물을 Excel에서도 읽을 수 있는 UTF-8 CSV로 저장한다."""
    with (OUT / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def build():
    """시각표·승하차·혼잡도·환승 자료를 결합하고 원본과 분리해 저장한다."""
    OUT.mkdir(parents=True, exist_ok=True)
    legacy = model.load_data(DATA)
    services, codes, neighbours, terminals, counts = read_timetables(RAW, canon)
    stations = defaultdict(set)
    for (line, _), patterns in services.items():
        for stops, *_ in patterns:
            stations[line].update(stops)
    alighting, monthly = read_ridership(RAW, DATA, stations, canon)
    pairs, metro, national, distances = read_transfer_sources(stations, codes, neighbours, terminals)
    transfers = entrances_for(pairs, metro, national, distances, services, neighbours, legacy)
    congestion = load_congestion(counts, services)
    volume = transfer_volumes(pairs, monthly, legacy)
    line_rows = [(line, cars, 54, 12, 922 / 6 if line == "9호선" else 160) for line, cars in LINE_CARS.items()]
    train_rows = [(station, line, direction, hour, count)
                  for (line, station, direction, hour), count in sorted(counts.items())]
    alighting_rows = [(*key, *value) for key, value in sorted(alighting.items())]
    service_rows = [(*key, *pattern) for key, patterns in sorted(services.items()) for pattern in patterns]
    fields = ("역명", "타고 온 노선", "진행 방향", "갈아탈 노선", "갈아탈 방향")
    write_table("lines", ("노선", "편성 칸 수", "칸당 좌석 수", "칸당 노약자석 수", "칸당 정원"), line_rows)
    write_table("trains_per_hour", ("역명", "노선", "방향", "시작 시각", "일반 운행 횟수"), train_rows)
    write_table("alighting", ("노선", "역명", "시작 시각", "평일 하루 평균 하차 인원", "근거"), alighting_rows)
    write_table("congestion", ("역명", "노선", "방향", "시작 시각", "정각 혼잡도", "30분 혼잡도", "근거"), congestion)
    write_table("transfer_alighting", ("역명", "타고 온 노선", "갈아탈 노선", "시작 시각", "시간당 환승 하차", "근거"), volume)
    write_table("stations_by_service", ("노선", "방향", "운행패턴", "순번", "역명", "다음 구간 초", "도착시간대"), (
        (line, direction, pattern, index + 1, stop, durations[index] if index < len(durations) else "",
         ",".join(hour for index_hour, hour in enumerate(HOURS) if masks[index] & (1 << index_hour)))
        for pattern, (line, direction, stops, durations, masks, _) in enumerate(service_rows, 1)
        for index, stop in enumerate(stops)
    ))
    write_table("fast_doors", (*fields, "문 위치 번호", "추정", "근거"), (
        (*row[:6], row[9], row[8][0]) for row in transfers
    ))
    write_table("escalators", (*fields, "경로 번호", "문 위치 번호", "경로 종류", "설비 종류", "설비 대수", "2단계 설비 종류", "2단계 설비 대수"), (
        (*row[:5], *route) for row in transfers for route in row[7]
    ))
    write_table("transfer_distance", (*fields, "소요 시간(초)", "원본 거리(m)", "근거"), (
        (*row[:5], row[6], distances.get((row[0], row[1], row[3]), ("", ""))[1], " / ".join(row[8]))
        for row in transfers
    ))
    bundle = {
        "lines": {row[0]: row[1:] for row in line_rows},
        "services": service_rows, "trains": train_rows, "congestion": congestion,
        "alighting": alighting_rows, "volumes": volume, "transfers": transfers,
    }
    (OUT / "network.json").write_text(json.dumps(bundle, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(stations)}개 노선, {sum(map(len, stations.values()))}개 노선별 역, {len(pairs)}개 방향 있는 노선쌍, {len(transfers)}개 환승 방면 조합")


if __name__ == "__main__":
    build()
