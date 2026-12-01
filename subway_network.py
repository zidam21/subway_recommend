"""확장 노선 자료를 기존 승차 위치 추천 계산기에 연결한다."""

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import subway_recommend as model


NETWORK_FILE = Path(__file__).resolve().parent / "data" / "network" / "network.json"
LINE_COLORS = dict(zip(
    [f"{number}호선" for number in range(1, 10)] + ["수인분당선"],
    ("#0052a4", "#00a84d", "#ef7c1c", "#00a5de", "#996cac",
     "#cd7c2f", "#747f00", "#e6186c", "#b69b4d", "#d6a000"),
))
DEFAULT = {
    "line": "4호선", "direction": "상행", "origin": "선바위",
    "destination": "충무로", "next_line": "3호선", "next_direction": "상행",
    "hour": "08", "preference": 50,
}


@lru_cache(maxsize=1)
def load_network(path=NETWORK_FILE):
    """정규화한 데이터에서 시간표 경로, 환승 및 시각별 수요를 색인한다."""
    source = json.loads(path.read_text(encoding="utf-8"))
    services = defaultdict(list)
    for line, direction, stops, durations, masks, count in source["services"]:
        services[line, direction].append((stops, durations, masks, count))
    rides = defaultdict(lambda: defaultdict(set))
    for (line, direction), patterns in services.items():
        for stops, _, masks, _ in patterns:
            previous = set()
            for station, mask in zip(stops, masks):
                for index, hour in enumerate(model.HOURS):
                    if mask & (1 << index):
                        for origin in previous - {station}:
                            rides[line, direction, hour][origin].add(station)
                previous.add(station)

    routes, fast, times, route_quality = {}, {}, {}, {}
    for station, line, direction, onward, onward_direction, door, seconds, paths, notes, inferred in source["transfers"]:
        key = station, line, direction, onward, onward_direction
        routes[key] = [model.TransferRoute(*path) for path in paths]
        fast[key], times[key], route_quality[key] = door, seconds, (notes, inferred)
    alighting, alighting_source = {}, {}
    for line, station, hour, value, note in source["alighting"]:
        alighting[line, station, hour] = value
        alighting_source[line, station, hour] = note
    volumes, volume_source = {}, {}
    for station, line, onward, hour, value, note in source["volumes"]:
        volumes[station, line, onward, hour] = value
        volume_source[station, line, onward, hour] = note
    congestion, congestion_source = {}, {}
    for station, line, direction, hour, first, second, note in source["congestion"]:
        congestion[station, line, direction, hour + ":00"] = first
        congestion[station, line, direction, hour + ":30"] = second
        congestion_source[station, line, direction, hour] = note
    counts = {(station, line, direction, hour): count for station, line, direction, hour, count in source["trains"]}
    lines = {name: model.Line(*values) for name, values in source["lines"].items()}
    data = model.Data(lines, {}, alighting, volumes, counts, congestion, fast, routes, times)
    route_index = defaultdict(list)
    for key in routes:
        station, line, direction, onward, onward_direction = key
        route_index[station, line, direction].append((onward, onward_direction))
    return data, services, rides, route_index, route_quality, alighting_source, volume_source, congestion_source


def catalogue():
    """웹 선택 목록에 필요한 노선, 출퇴근 시간 및 기본 사례를 제공한다."""
    data, *_ = load_network()
    return {
        "hours": list(model.HOURS),
        "lines": [{"id": line, "color": LINE_COLORS[line]} for line in LINE_COLORS if line in data.lines],
        "default": DEFAULT,
    }


def options(query):
    """해당 시각에 같은 일반열차로 갈 수 있는 역과 환승 방향을 제공한다."""
    _, _, rides, route_index, *_ = load_network()
    line = query.get("line", "")
    hour = query.get("hour", "08")
    direction = query.get("direction", "")
    origin = query.get("origin", "")
    destination = query.get("destination", "")
    onward = query.get("next_line", "")
    directions = sorted({
        route_dir for _, route_line, route_dir in route_index if route_line == line
        and rides.get((line, route_dir, hour))
    })
    all_rides = rides.get((line, direction, hour), {})
    transfer_stations = {station for station, route_line, route_dir in route_index
                         if (route_line, route_dir) == (line, direction)}
    origins = sorted(station for station, targets in all_rides.items() if targets & transfer_stations)
    destinations = sorted(all_rides.get(origin, set()) & transfer_stations)
    targets = route_index.get((destination, line, direction), []) if destination in destinations else []
    return {
        "directions": directions,
        "origins": origins,
        "destinations": destinations,
        "next_lines": sorted({target for target, _ in targets}, key=list(LINE_COLORS).index),
        "next_directions": sorted({target_dir for target, target_dir in targets if target == onward}),
    }


def select_trip(services, query):
    """시간표에서 탑승·하차역을 모두 정차하는 일반열차의 역 순서를 찾는다."""
    hour_bit = 1 << model.HOURS.index(query.hour)
    candidates = []
    for stops, durations, masks, count in services.get((query.line, query.direction), []):
        if query.origin not in stops:
            continue
        for start, station in enumerate(stops):
            if station != query.origin:
                continue
            for end in range(start + 1, len(stops)):
                if stops[end] == query.destination and masks[end] & hour_bit:
                    candidates.append((count, len(stops) - start, end - start, stops, durations, start, end))
    if not candidates:
        raise ValueError("해당 시간에 두 역을 모두 정차하는 일반열차 경로가 없습니다.")
    _, _, _, stops, durations, start, end = min(
        candidates, key=lambda item: (-item[0], -item[1], item[2], item[3])
    )
    # 응암·성수처럼 한 번 더 나오는 역은 승차 이후 처음 도착하는 지점이 우선이다.
    section = stops[start:]
    cumulative = [0]
    for seconds in durations[start:]:
        cumulative.append(cumulative[-1] + seconds)
    positions = {}
    for index, station in enumerate(section):
        positions.setdefault(station, index)
    positions[query.destination] = end - start
    return model.Profile(section, positions, cumulative), stops


def formation_for(line, main, stops):
    """별도 편성의 광명 셔틀과 2호선 두 지선을 구분한다."""
    if line == "1호선" and "광명" in stops:
        return main._replace(cars=4)
    if line == "2호선":
        if "신설동" in stops:
            return main._replace(cars=4)
        if "까치산" in stops or "도림천" in stops:
            return main._replace(cars=6)
    return main


def recommend(request):
    """확장 노선의 실제 운행 순서를 이용해 같은 하차·착석 모델을 실행한다."""
    data, services, _, _, route_sources, alighting_sources, volume_sources, congestion_sources = load_network()
    preference = float(request.get("preference", 50))
    if not 0 <= preference <= 100:
        raise ValueError("빠른 환승 선호도를 0~100% 사이에서 선택해 주세요.")
    hour = request.get("hour")
    if hour not in model.HOURS:
        raise ValueError("평일 07·08·18·19시 중에서 선택해 주세요.")
    q = model.Query(
        request.get("origin"), request.get("destination"), request.get("line"), request.get("direction"),
        request.get("next_line"), request.get("next_direction"), hour, preference / 100,
    )
    if q.transfer_key not in data.routes or not data.trains.get(q.line_hour_key):
        raise ValueError("선택한 시간·방향에 계산할 수 있는 환승 자료가 없습니다.")
    profile, stops = select_trip(services, q)
    line = formation_for(q.line, data.lines[q.line], stops)
    door_count = line.cars * model.DOORS_PER_CAR
    notes, inferred = route_sources[q.transfer_key]
    notes = list(notes)
    fast_door = data.fast_doors[q.transfer_key]
    routes = data.routes[q.transfer_key]
    if fast_door > door_count or any(route.door > door_count for route in routes):
        fast_door = door_count // 2
        routes = [model.TransferRoute(1, fast_door, "편성 기준 중앙 위치 추정", "미확인", 1, "없음", 0)]
        inferred = True
        notes.append("공개 문 번호와 지선 편성 길이가 달라 해당 편성의 중앙 문을 적용했습니다.")
    case = data._replace(
        lines={q.line: line}, routes={q.transfer_key: routes}, fast_doors={q.transfer_key: fast_door}
    )
    observed = model.observed_congestion(case, q)
    raw_scenario = request.get("scenario")
    scenario = None if raw_scenario is None or raw_scenario == "" else float(raw_scenario)
    if scenario is not None and scenario not in model.SCENARIOS:
        raise ValueError("혼잡도는 관측 기준 또는 50·100·150·200% 중에서 선택해 주세요.")
    congestion = observed if scenario is None else scenario
    crowding_settings = model.default_transfer_settings(q)
    exit_times, selected = model.alighting_times(case, q, scenario, crowding_settings)
    seat_times = None
    if preference < 100:
        seated_rows, waiting_rows = model.generate_passenger_rows(case, q, profile, congestion, model.Settings())
        passengers = model.Passengers(
            {number: profile.positions[station] for number, _, _, station in seated_rows},
            [profile.positions[station] for _, station, choice in waiting_rows if choice == "예"],
        )
        seat_times = model.seating_times(case, q, profile, passengers)
    applied = model.applied_transfer_preference(q.alpha, seat_times)
    best = model.recommend_door(applied, exit_times, seat_times)
    ride_seconds = profile.times[profile.positions[q.destination]]
    details = []
    for door, seconds in exit_times.items():
        seat_seconds, seat = seat_times[door] if seat_times is not None else (None, None)
        details.append({
            "door": door, "car": (door - 1) // 4 + 1, "local": (door - 1) % 4 + 1,
            "label": model.door_label(door), "exit_seconds": round(seconds, 2),
            "seat_seconds": seat_seconds if seat else None, "ride_seconds": ride_seconds,
            "seat_number": seat.number if seat else None, "route": model.route_label(routes, selected[door]),
        })
    notes.extend((
        congestion_sources[q.line_hour_key],
        alighting_sources[q.line, q.destination, q.hour],
        volume_sources[q.destination, q.line, q.next_line, q.hour],
        "역간 시간과 열차 횟수는 공개 평일 일반열차 시간표를 사용했습니다.",
        "착석 대기는 칸당 일반석 42석 가정과 고정 시드 가상 승객을 사용한 추정입니다.",
        f"환승객 중 {crowding_settings.fast_door_share:.0%}를 빠른 문 주변에 배정했습니다. 이 쏠림분 중 앞뒤 인접 칸에 각각 {crowding_settings.adjacent_car_share:.0%}를 배정했습니다.",
    ))
    return {
        "line": q.line, "direction": q.direction, "origin": q.origin, "destination": q.destination,
        "next_line": q.next_line, "next_direction": q.next_direction, "hour": q.hour,
        "preference": preference, "congestion": congestion, "observed_congestion": observed,
        "effective_preference": round(100 * applied, 10), "seating_fallback": applied > q.alpha,
        "congestion_is_estimate": congestion_sources[q.line_hour_key].startswith("추정"),
        "trains": data.trains[q.line_hour_key], "quality": notes,
        "best": best, "fast": fast_door, "fast_is_estimate": inferred, "doors": details,
    }


def run_cli():
    """확장 노선과 방향을 선택해 대화형 추천을 출력한다."""
    hour_aliases = {form: hour for hour in model.HOURS
                    for form in (str(int(hour)), hour + "시", str(int(hour)) + "시")}
    line_aliases = {line.removesuffix("호선"): line for line in LINE_COLORS}
    station_aliases = {"이수": "총신대입구", "당고개": "불암산"}
    aliases_by_field = {"next_line": line_aliases, "origin": station_aliases, "destination": station_aliases}
    hour = model.pick_option("평일 시간대", model.HOURS, hour_aliases)
    line = model.pick_option("탑승 노선", [item["id"] for item in catalogue()["lines"]], line_aliases)
    request = {"hour": hour, "line": line}
    for field, key, label in (
        ("direction", "directions", "진행 방향"), ("origin", "origins", "탑승역"),
        ("destination", "destinations", "하차역"), ("next_line", "next_lines", "갈아탈 노선"),
        ("next_direction", "next_directions", "갈아탈 방향"),
    ):
        choices = options(request)[key]
        if not choices:
            raise ValueError(f"{label}을 선택할 수 있는 평일 일반열차 자료가 없습니다.")
        request[field] = model.pick_option(label, choices, aliases_by_field.get(field))
    request["preference"] = 100 * model.prompt_for("빠른 하차 선호도 (0~100%) > ", model.parse_preference)
    result = recommend(request)
    best, fast = (result["doors"][result[key] - 1] for key in ("best", "fast"))
    print(f"\n추천 승차 문 {best['label']} / 예상 환승 {model.duration(best['exit_seconds'])}")
    print(best["route"])
    if result["seating_fallback"]:
        print("하차 전 착석 가능한 문이 없어 환승 우선 100%를 적용했습니다.")
    if best["seat_number"]:
        print(f"{best['car']}호차 {best['local']}번 문 근처 {best['seat_number']}번 좌석 / 착석 대기 {model.duration(best['seat_seconds'])}")
    elif result["preference"] < 100:
        print(f"하차 전 예상 착석 없음 / 하차역까지 {model.duration(best['ride_seconds'])}")
    label = "추정 기준 문" if result["fast_is_estimate"] else "공식 빠른 환승 문"
    print(f"{label} {fast['label']} / 예상 환승 {model.duration(fast['exit_seconds'])}")
    for detail in result["quality"]:
        print(f"• {detail}")
