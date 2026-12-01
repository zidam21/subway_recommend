"""평일 혼잡 시간대의 지하철 승차 문과 착석 대기 위치를 추천한다."""

import argparse
import csv
import random
from collections import deque
from dataclasses import dataclass, replace
from math import isfinite
from pathlib import Path
from typing import Callable, NamedTuple


# ===== 설정값 =====

DATA_DIR = Path(__file__).resolve().parent / "data"
HOURS = ("07", "08", "18", "19")
DOORS_PER_CAR = 4
ADJACENT_CAR_SHARE = 0.15
CAPACITY_PER_CAR = 160
FULL_SEAT_CONGESTION = 34
DOOR_OPEN_SECONDS = 5.0
EXIT_SECONDS_PER_PERSON = 0.536
WALK_SPEED = 1.2
DOOR_GAP = 5.0
SEED = 20261201
SCENARIOS = (50, 100, 150, 200)
CHUNGMURO_UP_TRANSFER = ("충무로", "4호선", "상행", "3호선")


@dataclass(frozen=True)
class Settings:
    """명세서의 기본값과 민감도 실험에서 바꾸는 값을 모은다."""

    escalator_per_minute: float = 100
    stairs_per_minute: float = 60
    fast_door_share: float = 0.3
    direction_share: float = 0.5
    escalator_seconds: float = 20
    detour_metres: float = 30
    seat_interest: float = 0.3
    seat_information: float = 1.0
    seed: int = SEED
    adjacent_car_share: float = ADJACENT_CAR_SHARE


def default_transfer_settings(query):
    """충무로 4호선 상행에서 3호선으로 갈아탈 때 별도 쏠림 가정을 적용한다."""
    if query.transfer_key[:4] == CHUNGMURO_UP_TRANSFER:
        return Settings(fast_door_share=0.44, adjacent_car_share=0.03)
    return Settings()


@dataclass(frozen=True)
class Query:
    """탑승·환승 조건과 빠른 하차 가중치를 담는다."""

    origin: str
    destination: str
    line: str
    direction: str
    next_line: str
    next_direction: str
    hour: str
    alpha: float

    @property
    def transfer_key(self):
        """빠른 환승 문과 경로의 조회 키를 만든다."""
        return self.destination, self.line, self.direction, self.next_line, self.next_direction

    @property
    def line_hour_key(self):
        """한 시간 동안의 열차 방문 횟수 및 혼잡도 조회 키를 만든다."""
        return self.destination, self.line, self.direction, self.hour


# ===== 가상 데이터 생성 =====


class Seat(NamedTuple):
    """한 좌석의 번호, 호차, 열차 앞 기준 문 위치를 담는다."""

    number: int
    car: int
    door: int


def door_index(car, local_door):
    """호차와 칸 안의 문 번호를 열차 앞 기준 위치로 바꾼다."""
    return DOORS_PER_CAR * (car - 1) + local_door


def door_label(door):
    """열차 앞 기준 문 위치를 호차-문 표기로 바꾼다."""
    car, local_door = divmod(door - 1, DOORS_PER_CAR)
    return f"{car + 1}-{local_door + 1}"


def rounded_count(value):
    """음수가 아닌 인원수 또는 초를 가장 가까운 정수로 반올림한다."""
    return int(value + 0.5)


def seat_catalog(line):
    """칸당 일반석을 네 문에 7·14·14·7석 비율로 배정한다."""
    general = line.seats - line.priority_seats
    limits = [0, general // 6, 3 * general // 6, 5 * general // 6, general]
    seats = {}
    for car in range(1, line.cars + 1):
        for local_door in range(1, DOORS_PER_CAR + 1):
            for _ in range(limits[local_door - 1], limits[local_door]):
                number = len(seats) + 1
                seats[number] = Seat(number, car, door_index(car, local_door))
    return seats


def generate_passenger_rows(data, query, profile, congestion, settings):
    """시드를 고정해 하차 분포에 따라 착석·입석 승객 행을 만든다."""
    random.seed(settings.seed)
    line = data.lines[query.line]
    seats = seat_catalog(line)
    occupancy = rounded_count(line.capacity * line.cars * congestion / 100)
    general_occupied = len(seats)
    if congestion < FULL_SEAT_CONGESTION:
        general_occupied = min(general_occupied, occupancy)
    standing = max(0, occupancy - line.seats * line.cars)
    candidates = list(dict.fromkeys(station for station in profile.stations[1:] if station != query.origin))
    weights = [data.alighting[query.line, station, query.hour] for station in candidates]
    destinations = random.choices(
        candidates, weights=weights if any(weights) else None, k=general_occupied + standing
    )
    occupied = sorted(random.sample(list(seats), general_occupied))
    registration_order = list(range(standing))
    random.shuffle(registration_order)
    interested = dict.fromkeys(registration_order[:rounded_count(standing * settings.seat_interest)])
    seated_rows = [(*seats[number], destination) for number, destination in zip(occupied, destinations)]
    waiting_rows = [
        (index + 1, destination, "예" if index in interested else "아니오")
        for index, destination in enumerate(destinations[general_occupied:])
    ]
    return seated_rows, waiting_rows


def generate_passenger_files(directory, data, query, profile, congestion, settings):
    """착석·입석 승객을 UTF-8 CSV 두 개로 저장한다."""
    seated_rows, waiting_rows = generate_passenger_rows(data, query, profile, congestion, settings)
    directory.mkdir(parents=True, exist_ok=True)
    write_csv(directory / "seated.csv", ("좌석 번호", "호차", "문 위치 번호", "하차역"), seated_rows)
    write_csv(directory / "waiting.csv", ("등록 순번", "하차역", "착석 희망 여부"), waiting_rows)


def write_csv(path, header, rows):
    """UTF-8 CSV에 헤더와 가상 승객을 기록한다."""
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


# ===== 자료 읽기 =====


class Line(NamedTuple):
    """노선 편성과 칸당 좌석 수를 담는다."""

    cars: int
    seats: int
    priority_seats: int
    capacity: float = CAPACITY_PER_CAR


class TransferRoute(NamedTuple):
    """경로 번호, 진입 위치, 두 단계의 설비 정보를 담는다."""

    number: int
    door: int
    kind: str
    first_type: str
    first_count: int
    second_type: str
    second_count: int


class Data(NamedTuple):
    """CSV에서 읽은 표를 노선 또는 환승 조건별로 조회한다."""

    lines: dict
    stations: dict
    alighting: dict
    transfer_alighting: dict
    trains: dict
    congestion: dict
    fast_doors: dict
    routes: dict
    transfer_seconds: dict


class Profile(NamedTuple):
    """탑승역을 0으로 둔 역 순서와 누적 운행 시간을 담는다."""

    stations: list[str]
    positions: dict[str, int]
    times: list[int]


class Passengers(NamedTuple):
    """착석 좌석의 하차역 순번과 대기 등록자 순서를 담는다."""

    seated: dict[int, int]
    waiting: list[int]


def read_csv(path):
    """UTF-8 CSV의 각 행을 열 이름이 붙은 딕셔너리로 읽는다."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def csv_transfer_key(row):
    """방향 두 개를 포함해 특정 환승을 식별한다."""
    columns = ("역명", "타고 온 노선", "진행 방향", "갈아탈 노선", "갈아탈 방향")
    return tuple(row[column] for column in columns)


def load_data(directory):
    """원본 CSV에서 운행, 하차, 혼잡도, 환승 설비 자료를 읽는다."""
    lines = {
        row["노선"]: Line(int(row["편성 칸 수"]), int(row["칸당 좌석 수"]), int(row["칸당 노약자석 수"]))
        for row in read_csv(directory / "lines.csv")
    }
    stations = {}
    alighting = {}
    for line in lines:
        line_number = line.removesuffix("호선")
        prefix = f"stations_{line_number}_"
        station_files = sorted(directory.glob(f"{prefix}*.csv"))
        if not station_files:
            raise ValueError(f"{line}의 역 순서 CSV가 없습니다.")
        for path in station_files:
            direction = path.stem.removeprefix(prefix)
            rows = sorted(read_csv(path), key=lambda row: int(row["순번"]))
            stations[line, direction] = [
                (row["역명"], int(row["다음 역까지 운행 시간(초)"] or 0)) for row in rows
            ]
        for row in read_csv(directory / f"alighting_{line_number}.csv"):
            alighting[line, row["역명"], row["시작 시각"]] = float(row["평일 하루 평균 하차 인원"])

    transfer_alighting = {
        (row["역명"], row["타고 온 노선"], row["갈아탈 노선"], row["시작 시각"]):
        float(row["평일 시간당 환승 하차 인원(추정)"])
        for row in read_csv(directory / "transfer_alighting.csv")
    }
    trains = {
        (row["역명"], row["노선"], row["방향"], row["시작 시각"]): int(row["운행 횟수"])
        for row in read_csv(directory / "trains_per_hour.csv")
    }
    congestion = {
        (row["역명"], row["노선"], row["방향"], row["시작 시각"]): float(row["혼잡도(%)"])
        for row in read_csv(directory / "congestion.csv")
    }
    fast_doors = {
        csv_transfer_key(row): door_index(int(row["호차"]), int(row["문 번호"]))
        for row in read_csv(directory / "fast_doors.csv")
    }
    routes = {}
    for row in read_csv(directory / "escalators.csv"):
        route = TransferRoute(
            int(row["경로 번호"]), door_index(int(row["에스컬레이터 앞 호차"]), int(row["문 번호"])),
            row["경로 종류"], row["설비 종류"], int(row["설비 대수"]),
            row["2단계 설비 종류"], int(row["2단계 설비 대수"]),
        )
        routes.setdefault(csv_transfer_key(row), []).append(route)
    for choices in routes.values():
        choices.sort(key=lambda route: route.number)
    transfer_seconds = {
        (row["역명"], row["타고 온 노선"], row["갈아탈 노선"]): float(row["환승소요시간(초)"])
        for row in read_csv(directory / "transfer_distance.csv")
        if row["경로 번호"] == "공통"
    }
    return Data(lines, stations, alighting, transfer_alighting, trains, congestion, fast_doors, routes, transfer_seconds)


def build_profile(data, query):
    """노선 진행 방향에 맞춰 탑승역부터의 역 순서와 시간을 계산한다."""
    rows = data.stations[query.line, query.direction]
    order = {station: index for index, (station, _) in enumerate(rows)}
    if query.origin not in order:
        raise ValueError("선택한 노선의 탑승역 이름을 입력해 주세요.")
    start = order[query.origin]
    section = rows[start:]
    if query.line == "2호선":
        section += rows[:start]
    stations = [station for station, _ in section]
    times = [0]
    for station, seconds in section[:-1]:
        if seconds <= 0:
            raise ValueError(f"{station}의 다음 역까지 운행 시간이 비어 있거나 0입니다.")
        times.append(times[-1] + seconds)
    return Profile(stations, {station: index for index, station in enumerate(stations)}, times)


def observed_congestion(data, query):
    """해당 역·노선·방향의 두 30분 관측값을 한 시간 평균으로 바꾼다."""
    station, line, direction, hour = query.line_hour_key
    first = data.congestion[station, line, direction, hour + ":00"]
    second = data.congestion[station, line, direction, hour + ":30"]
    return (first + second) / 2


def load_passengers(directory, seats, profile):
    """등록 CSV를 읽어 착석자와 희망 등록자의 하차역을 역 순번으로 바꾼다."""
    # CSV는 탑승역에서 먼저 하차할 승객까지 기록할 수 있다. 이 좌석은 0초에 빈다.
    seated = {}
    for row in read_csv(directory / "seated.csv"):
        number = int(row["좌석 번호"])
        seat = Seat(number, int(row["호차"]), int(row["문 위치 번호"]))
        if seats.get(number) != seat or number in seated:
            raise ValueError(f"seated.csv의 좌석 번호, 호차 또는 문 위치를 확인해 주세요({number}번 좌석).")
        destination = row["하차역"]
        if destination not in profile.positions:
            raise ValueError(f"seated.csv의 하차역이 탑승 방향에 없습니다({destination}).")
        seated[number] = profile.positions[destination]

    waiting = []
    registrations = sorted(read_csv(directory / "waiting.csv"), key=lambda row: int(row["등록 순번"]))
    for row in registrations:
        if row["착석 희망 여부"] == "예":
            destination = row["하차역"]
            if destination not in profile.positions:
                raise ValueError(f"waiting.csv의 하차역이 탑승 방향에 없습니다({destination}).")
            waiting.append(profile.positions[destination])
    return Passengers(seated, waiting)


# ===== 자료구조 =====


@dataclass
class TreeNode:
    """좌석 해제 시점과 좌석 정보, 왼쪽·오른쪽 자식을 담는다."""

    key: tuple[int, int]
    value: Seat
    left: "TreeNode | None" = None
    right: "TreeNode | None" = None


class BinarySearchTree:
    """(좌석이 비는 역 순번, 좌석 번호)를 키로 저장한다."""

    def __init__(self):
        """빈 트리를 만든다."""
        self.root = None

    def insert(self, key, value):
        """키 순서에 따라 좌석을 삽입한다."""
        if self.root is None:
            self.root = TreeNode(key, value)
            return
        node = self.root
        while key != node.key:
            branch = "left" if key < node.key else "right"
            child = getattr(node, branch)
            if child is None:
                setattr(node, branch, TreeNode(key, value))
                return
            node = child
        node.value = value

    def delete(self, key):
        """좌석을 제거하고 두 자식이 있으면 오른쪽 최솟값을 당겨 온다."""
        parent, node = None, self.root
        while node is not None and node.key != key:
            parent, node = node, node.left if key < node.key else node.right
        if node is None:
            return
        if node.left is not None and node.right is not None:
            parent, successor = node, node.right
            while successor.left is not None:
                parent, successor = successor, successor.left
            node.key, node.value = successor.key, successor.value
            node = successor
        child = node.left if node.left is not None else node.right
        if parent is None:
            self.root = child
        elif parent.left is node:
            parent.left = child
        else:
            parent.right = child

    def find_min(self):
        """가장 먼저 비는 좌석과 키를 찾는다."""
        node = self.root
        if node is None:
            return None
        while node.left is not None:
            node = node.left
        return node.key, node.value

    def find_first(self, limit, condition: Callable[[Seat], bool]):
        """하차역 전에 비고 조건을 만족하는 가장 이른 좌석을 찾는다."""
        stack = []
        node = self.root
        while stack or node is not None:
            while node is not None:
                stack.append(node)
                node = node.left
            node = stack.pop()
            if node.key[0] >= limit:
                return None
            if condition(node.value):
                return node.key, node.value
            node = node.right
        return None


# 문 앞, 1·2단계 설비 앞, 착석 등록 순서는 모두 deque의 FIFO로 처리한다.


# ===== 예상 하차 소요시간 계산 =====


class Arrival(NamedTuple):
    """설비 도착 시각과 동시 도착의 순서를 매기는 문·하차 순번을 담는다."""

    time: float
    door: int
    rank: int
    transfer: bool
    user: bool = False


def dijkstra(graph, start, goal):
    """인접 딕셔너리를 순차 탐색해 최단 시간과 경로를 구한다."""
    distances = {start: 0.0}
    previous = {}
    pending = dict.fromkeys(graph)
    while pending:
        node = min(pending, key=lambda key: distances.get(key, float("inf")))
        if node not in distances:
            break
        if node == goal:
            path = [goal]
            while path[-1] != start:
                path.append(previous[path[-1]])
            return distances[goal], path[::-1]
        del pending[node]
        for neighbour, weight in graph[node].items():
            candidate = distances[node] + weight
            if neighbour in pending and candidate < distances.get(neighbour, float("inf")):
                distances[neighbour] = candidate
                previous[neighbour] = node
    raise ValueError("갈아탈 승강장까지 연결된 환승 경로가 없습니다.")


def door_exit_time(rank):
    """문이 열린 뒤 순번에 따라 하차 시각을 계산한다."""
    return DOOR_OPEN_SECONDS + EXIT_SECONDS_PER_PERSON * rank


def walk_seconds(first_door, second_door):
    """두 문 위치 사이를 걷는 시간을 초로 바꾼다."""
    return abs(first_door - second_door) * DOOR_GAP / WALK_SPEED


def service_spacing(kind, count, settings):
    """분당 시설 처리량을 승객 간 최소 출발 간격으로 바꾼다."""
    rate = settings.stairs_per_minute if kind == "계단" else settings.escalator_per_minute
    return 60 / (rate * count)


def serve_arrivals(arrivals, spacing):
    """도착 순서대로 큐를 처리하고 각 승객의 설비 출발 시각을 반환한다."""
    queue = deque(sorted(arrivals))
    departures = []
    available = float("-inf")
    while queue:
        event = queue.popleft()
        departure = max(event.time, available)
        departures.append((departure, event))
        available = departure + spacing
    return departures


def detour_delay(route, direct, settings):
    """첫 설비를 통과한 뒤 두 번째 설비에 닿기까지의 이동 시간을 계산한다."""
    return settings.escalator_seconds + walk_seconds(route.door, direct.door) + settings.detour_metres / WALK_SPEED


def second_arrivals(departures, delay):
    """출구 승객을 제외하고 환승객의 2단계 도착 시각을 구한다."""
    return [
        Arrival(departure + delay, event.door, event.rank, True, event.user)
        for departure, event in departures if event.transfer
    ]


def user_wait(departures):
    """사용자의 시설 출발 시각에서 도착 시각을 빼서 대기 시간을 얻는다."""
    return next(departure - event.time for departure, event in departures if event.user)


def nearest_route(door, routes):
    """가까운 시설을 찾고 거리가 같으면 작은 경로 번호를 택한다."""
    return min(routes, key=lambda route: (abs(door - route.door), route.number))


def door_transfer_weights(door_count, fast_door, fast_share, adjacent_car_share=ADJACENT_CAR_SHARE):
    """빠른 문 쏠림분을 해당 문과 앞뒤 인접 칸의 문에 배분한다."""
    weights = [(1 - fast_share) / door_count] * door_count
    fast_index = fast_door - 1
    car_start = fast_index // DOORS_PER_CAR * DOORS_PER_CAR
    adjacent_share = fast_share * adjacent_car_share
    weights[fast_index] += fast_share
    for start in (car_start - DOORS_PER_CAR, car_start + DOORS_PER_CAR):
        end = start + DOORS_PER_CAR
        if 0 <= start and end <= door_count:
            weights[fast_index] -= adjacent_share
            for index in range(start, end):
                weights[index] += adjacent_share / DOORS_PER_CAR
    return weights


def make_door_queues(door_count, fast_door, routes, exits, transfers, settings):
    """문별 하차 인원을 정수화하고 문 앞 대기열에서 두 승객 유형을 고르게 섞는다."""
    detours = [route for route in routes if route.kind.startswith("우회")]
    demand = {}
    background = {}
    weights = door_transfer_weights(door_count, fast_door, settings.fast_door_share, settings.adjacent_car_share)
    for door, weight in enumerate(weights, start=1):
        transfer_mean = transfers * weight
        mean = transfer_mean + exits / door_count
        count = rounded_count(mean)
        transfer_count = rounded_count(count * transfer_mean / mean) if count else 0
        transfer_route = nearest_route(door, routes)
        exit_route = nearest_route(door, detours) if detours else None
        queue = deque()
        for rank in range(1, count + 1):
            transfer = rounded_count(rank * transfer_count / count) > rounded_count((rank - 1) * transfer_count / count)
            queue.append((transfer_route if transfer else exit_route, transfer))

        demand[door] = count
        events = []
        for rank in range(1, count + 1):
            route, transfer = queue.popleft()
            if route is not None:
                event = Arrival(door_exit_time(rank) + walk_seconds(door, route.door), door, rank, transfer)
                events.append((route.number, event))
        background[door] = events
    return demand, background


def facility_events(background, routes, door, rank):
    """사용자를 끼워 넣어 같은 문에서 뒤따라 내리는 승객을 한 순번씩 늦춘다."""
    events = {route.number: [] for route in routes}
    for positions in background.values():
        for number, event in positions:
            if event.door == door and event.rank >= rank:
                event = Arrival(event.time + EXIT_SECONDS_PER_PERSON, door, event.rank + 1, event.transfer)
            events[number].append(event)
    return events


def best_transfer(door, rank, routes, background, common_seconds, settings, share_second_stage):
    """후보별 설비 대기 시간을 계산한 뒤 최소 환승 시간과 경로 번호를 반환한다."""
    events = facility_events(background, routes, door, rank)
    first_spacing = {route.number: service_spacing(route.first_type, route.first_count, settings) for route in routes}
    congestion_groups = {}
    second_keys = {}
    for route in routes:
        if route.second_count:
            key = ("공유", 0) if share_second_stage else ("경로", route.number)
            second_keys[route.number] = key
            congestion_groups.setdefault(key, []).append(route)

    delays = {
        route.number: detour_delay(route, routes[0], settings) for route in routes if route.second_count
    }
    shared_arrivals = {}
    for group in congestion_groups.values():
        if len(group) > 1:
            for route in group:
                departures = serve_arrivals(events[route.number], first_spacing[route.number])
                shared_arrivals[route.number] = second_arrivals(departures, delays[route.number])

    door_node, platform = ("문", door), ("승강장", 0)
    graph = {door_node: {}, platform: {}} if len(routes) > 1 else None
    for route in routes:
        platform_walk = walk_seconds(door, route.door)
        user = Arrival(door_exit_time(rank) + platform_walk, door, rank, True, True)
        departures = serve_arrivals(events[route.number] + [user], first_spacing[route.number])
        time_to_first = platform_walk + user_wait(departures)
        if graph is None:
            return time_to_first + common_seconds, route.number

        first_stage = ("1단계", route.number)
        graph[door_node][first_stage] = time_to_first
        if not route.second_count:
            graph[first_stage] = {platform: common_seconds}
            continue

        arrivals = second_arrivals(departures, delays[route.number])
        second_key = second_keys[route.number]
        for other in congestion_groups[second_key]:
            if other.number != route.number:
                arrivals.extend(shared_arrivals[other.number])
        finished = serve_arrivals(arrivals, service_spacing(route.second_type, route.second_count, settings))
        second_stage = ("2단계", second_key)
        graph[first_stage] = {second_stage: delays[route.number] + user_wait(finished)}
        graph[second_stage] = {platform: common_seconds}

    seconds, path = dijkstra(graph, door_node, platform)
    return seconds, path[1][1]


def alighting_times(data, query, congestion=None, settings=None):
    """모든 문에서 내린 뒤 갈아탈 승강장까지 가는 시간과 경로를 구한다."""
    if settings is None:
        settings = default_transfer_settings(query)
    door_count = data.lines[query.line].cars * DOORS_PER_CAR
    fast_door = data.fast_doors[query.transfer_key]
    routes = data.routes[query.transfer_key]
    transfer_key = query.destination, query.line, query.next_line
    common_seconds = data.transfer_seconds.get(query.transfer_key)
    if common_seconds is None:
        common_seconds = data.transfer_seconds[transfer_key]
    ratio = 1.0 if congestion is None else congestion / observed_congestion(data, query)
    scale = settings.direction_share / data.trains[query.line_hour_key] * ratio
    exits = data.alighting[query.line, query.destination, query.hour] * scale
    transfers = data.transfer_alighting[(*transfer_key, query.hour)] * scale
    demand, background = make_door_queues(door_count, fast_door, routes, exits, transfers, settings)
    times, chosen_routes = {}, {}
    # 충무로 4호선 상행 우회 네 곳은 같은 B2→B4 에스컬레이터를 쓴다.
    share_second_stage = query.transfer_key[:4] == CHUNGMURO_UP_TRANSFER
    for door, count in demand.items():
        middle = (count + 2) // 2
        transfer_time, chosen_routes[door] = best_transfer(
            door, middle, routes, background, common_seconds, settings, share_second_stage
        )
        times[door] = door_exit_time(middle) + transfer_time
    return times, chosen_routes


# ===== 예상 착석 대기 시간 계산 =====


def assign_waiting(tree, queue, times):
    """등록 순서대로 좌석을 배정하고 착석 성공 수와 총 대기 시간을 센다."""
    seated_count, wait_total = 0, 0
    while queue:
        destination = queue.popleft()
        found = tree.find_first(destination, lambda seat: True)
        if found is not None:
            key, seat = found
            seated_count += 1
            wait_total += times[key[0]]
            tree.delete(key)
            tree.insert((destination, key[1]), seat)
    return seated_count, wait_total


def seating_times(data, query, profile, passengers, settings=Settings()):
    """선착순 배정 이후 각 문의 착석 대기 시간과 좌석을 조회한다."""
    seats = seat_catalog(data.lines[query.line])
    known_count = rounded_count(len(passengers.seated) * settings.seat_information)
    known_numbers = list(passengers.seated)
    if known_count < len(known_numbers):
        random.seed(settings.seed + 1)
        random.shuffle(known_numbers)
    known = dict.fromkeys(known_numbers[:known_count])
    tree = BinarySearchTree()
    for number, seat in seats.items():
        if number not in passengers.seated:
            tree.insert((0, number), seat)
        elif number in known:
            tree.insert((passengers.seated[number], number), seat)
    assign_waiting(tree, deque(passengers.waiting), profile.times)

    last = profile.positions[query.destination]
    results = {}
    for door in range(1, data.lines[query.line].cars * DOORS_PER_CAR + 1):
        found = tree.find_first(last, lambda seat: seat.door == door)
        results[door] = (profile.times[found[0][0]], found[1]) if found else (profile.times[last], None)
    return results


# ===== 최종 추천 =====


def validate_query(data, query):
    """시간대, 선호도, 환승 조합 및 진행 방향이 유효한지 확인한다."""
    if query.hour not in HOURS:
        raise ValueError("평일 07시, 08시, 18시, 19시 중에서 골라 주세요.")
    if not isfinite(query.alpha) or not 0 <= query.alpha <= 1:
        raise ValueError("빠른 하차 선호도는 0부터 100까지의 숫자로 입력해 주세요.")
    if query.transfer_key not in data.routes:
        supported = "·".join(sorted(dict.fromkeys(key[0] for key in data.routes)))
        raise ValueError(f"{supported}에서 자료가 있는 환승 조합을 골라 주세요.")
    profile = build_profile(data, query)
    if profile.positions.get(query.destination, 0) == 0:
        raise ValueError("선택한 방향에서 탑승역 다음에 하차역이 오도록 입력해 주세요.")
    return profile


def applied_transfer_preference(alpha, seats):
    """앉을 수 있는 문이 하나도 없으면 환승 우선 100%를 적용한다."""
    if alpha < 1 and seats is not None and all(seat is None for _, seat in seats.values()):
        return 1.0
    return alpha


def recommend_door(alpha, exit_times, seats):
    """하차 시간과 착석 시간을 각각 정규화한 뒤 가중합이 최소인 문을 고른다."""
    alpha = applied_transfer_preference(alpha, seats)
    if alpha == 1:
        return min(exit_times, key=lambda door: (exit_times[door], door))
    exit_max = max(exit_times.values())
    seat_max = max(seconds for seconds, _ in seats.values()) or 1
    scores = {
        door: alpha * seconds / exit_max + (1 - alpha) * seats[door][0] / seat_max
        for door, seconds in exit_times.items()
    }
    return min(scores, key=lambda door: (scores[door], door))


def route_label(routes, route_number):
    """경로 번호를 입구 위치와 설비 종류가 보이는 설명으로 바꾼다."""
    route = next(route for route in routes if route.number == route_number)
    return f"{route.number}번 경로({door_label(route.door)} {route.kind})"


def duration(seconds):
    """초를 분·초 표기로 바꾼다."""
    minutes, remainder = divmod(rounded_count(seconds), 60)
    return f"{minutes}분 {remainder}초" if minutes else f"{remainder}초"


def seating_label(result):
    """실제 착석 대기와 하차역까지 서서 가는 경우를 서로 다르게 표시한다."""
    seconds, seat = result
    return f"착석 대기 {seconds}초" if seat else f"하차 전 미착석(하차역까지 {seconds}초)"


def print_recommendation(data, query, congestion, exit_times, routes, seats):
    """추천 문·착석 위치·환승 시간과 빠른 환승 문의 결과를 출력한다."""
    door = recommend_door(query.alpha, exit_times, seats)
    fast = data.fast_doors[query.transfer_key]
    choices = data.routes[query.transfer_key]
    print(f"\n{query.destination} {query.hour}시 / 관측 혼잡도 평균 {congestion:.2f}%")
    print(f"추천 승차 문 {door_label(door)}")
    if query.alpha < 1 and applied_transfer_preference(query.alpha, seats) == 1:
        print("하차 전 착석 가능한 문이 없어 환승 우선 100%를 적용했습니다.")
    if query.alpha == 1:
        print(f"대기 위치 {door_label(door)} 문 바로 앞")
    else:
        seconds, seat = seats[door]
        if seat:
            local_door = (seat.door - 1) % DOORS_PER_CAR + 1
            print(f"착석 대기 위치 {seat.car}호차 {local_door}번 문 옆 {seat.number}번 좌석 앞")
            print(f"예상 착석 대기 {duration(seconds)}")
        else:
            print(f"착석 가능 좌석 없음 / 하차역까지 {duration(seconds)}")
    print(f"예상 하차 소요시간 {duration(exit_times[door])} / {route_label(choices, routes[door])}")
    fast_summary = f"빠른 환승 문 {door_label(fast)} / 예상 하차 {duration(exit_times[fast])}"
    if query.alpha != 1:
        seconds, seat = seats[fast]
        fast_summary += f" / 예상 착석 대기 {duration(seconds)}" if seat else " / 착석 가능 좌석 없음"
    print(fast_summary)


# ===== 검증 실험 =====


DEMO_QUERIES = (
    Query("선바위", "사당", "4호선", "상행", "2호선", "내선", "08", 0.5),
    Query("선바위", "동대문역사문화공원", "4호선", "상행", "2호선", "내선", "08", 0.5),
    Query("선바위", "충무로", "4호선", "상행", "3호선", "상행", "08", 0.5),
)


class Scenario(NamedTuple):
    """특정 혼잡도에서 문별 시간, 경로, 가상 승객을 함께 보관한다."""

    exit_times: dict
    routes: dict
    seat_times: dict
    passengers: Passengers


def crossover_ranges(data, query, cases, fast):
    """0~200%를 1%p씩 확인해 공식 빠른 환승 문보다 빠른 문이 있는 구간을 찾는다."""
    faster = []
    for congestion in range(SCENARIOS[-1] + 1):
        if congestion in cases:
            times = cases[congestion].exit_times
        else:
            times, _ = alighting_times(data, query, congestion)
        if min(times.values()) < times[fast] - 1e-9:
            faster.append(congestion)
    return consecutive_ranges(faster)


def consecutive_ranges(numbers):
    """오름차순 정수를 연속된 구간으로 묶는다."""
    spans = []
    for number in numbers:
        if spans and spans[-1][1] == number - 1:
            spans[-1][1] = number
        else:
            spans.append([number, number])
    return spans


def format_door_ranges(doors):
    """연속된 문 위치를 호차-문 범위로 묶는다."""
    return ", ".join(
        door_label(first) if first == last else f"{door_label(first)}~{door_label(last)}"
        for first, last in consecutive_ranges(doors)
    )


def experiment_routes(data, simulations):
    """충무로의 선택 경로를 문별로 묶고 경로가 한 개인 역과 나란히 출력한다."""
    ddp, chungmuro = DEMO_QUERIES[1:]
    choices = data.routes[chungmuro.transfer_key]
    print("\n[경로 선택] 충무로 다익스트라와 동대문역사문화공원 단일 경로 비교")
    for congestion in SCENARIOS:
        chungmuro_routes = simulations[chungmuro.destination][congestion].routes
        ddp_routes = simulations[ddp.destination][congestion].routes
        print(f"  {congestion}% / 동대문역사문화공원 {len(ddp_routes)}개 문 모두 1번 경로")
        for route in choices:
            doors = [door for door, number in chungmuro_routes.items() if number == route.number]
            if doors:
                print(f"    충무로 {route_label(choices, route.number)} / {len(doors)}개 문 / {format_door_ranges(doors)}")
    print("  충무로 추가 비교 / 혼잡도 150%, 빠른 환승 문 쏠림 비율 p 0.6")
    settings = replace(default_transfer_settings(chungmuro), fast_door_share=0.6)
    times, routes = alighting_times(data, chungmuro, 150, settings)
    for number in dict.fromkeys(routes.values()):
        doors = [door for door in routes if routes[door] == number]
        print(f"    {route_label(choices, number)} / {len(doors)}개 문 / {format_door_ranges(doors)}")
    fast = data.fast_doors[chungmuro.transfer_key]
    print(f"    공식 빠른 환승 문 {door_label(fast)} {times[fast]:.2f}초 / {route_label(choices, routes[fast])}")


def experiment_sensitivity(data, query, profile, cases):
    """다른 설정값은 고정하고 하나씩 바꿔 추천·빠른 문·경로 변화를 확인한다."""
    congestion = 150
    original = cases[congestion]
    baseline = default_transfer_settings(query)
    fast = data.fast_doors[query.transfer_key]
    choices = data.routes[query.transfer_key]
    variants = (
        ("에스컬레이터(명/분)", "escalator_per_minute", (60, 80, 100)),
        ("계단(명/분)", "stairs_per_minute", (40, 60, 80)),
        ("빠른 문 쏠림 p", "fast_door_share", sorted({0, 0.15, 0.3, baseline.fast_door_share, 0.45, 0.6})),
        ("추가 이동거리(m)", "detour_metres", (0, 15, 30, 45, 60)),
        ("착석 희망 a", "seat_interest", (0, 0.15, 0.3, 0.45, 0.6)),
    )
    print("\n[민감도] 혼잡도 150%, 빠른 하차 가중치 0.5")
    print("  차이는 빠른 환승 문의 하차 시간 − 하차 최적 문의 시간")
    for label, field, values in variants:
        for value in values:
            settings = replace(baseline, **{field: value})
            estimated, routes, seating = original.exit_times, original.routes, original.seat_times
            if value != getattr(baseline, field):
                if field == "seat_interest":
                    _, waiting_rows = generate_passenger_rows(data, query, profile, congestion, settings)
                    waiting = [profile.positions[station] for _, station, choice in waiting_rows if choice == "예"]
                    passengers = Passengers(original.passengers.seated, waiting)
                    seating = seating_times(data, query, profile, passengers)
                else:
                    estimated, routes = alighting_times(data, query, congestion, settings)
            door = recommend_door(query.alpha, estimated, seating)
            fastest = recommend_door(1, estimated, None)
            print(
                f"  {label} {value:g} / 추천 {door_label(door)} / "
                f"추천 문 하차 {estimated[door]:.2f}초·{seating_label(seating[door])} / "
                f"하차 최적 {door_label(fastest)} / 차이 {estimated[fast] - estimated[fastest]:.2f}초 / "
                f"{route_label(choices, routes[door])}"
            )


def experiment_information(data, query, profile, cases):
    """착석자 정보 비율에 따른 예상 대기 시간과 완전 정보 기준 대기 시간을 비교한다."""
    print("\n[착석자 정보 비율] 빠른 하차 가중치 0.5")
    for congestion in (50, 150):
        case = cases[congestion]
        full_door = recommend_door(query.alpha, case.exit_times, case.seat_times)
        full_seconds = case.seat_times[full_door][0]
        print(f"  혼잡도 {congestion}%")
        for share in (0.3, 0.6, 1.0):
            settings = replace(Settings(), seat_information=share)
            estimated = seating_times(data, query, profile, case.passengers, settings)
            door = recommend_door(query.alpha, case.exit_times, estimated)
            actual = case.seat_times[door]
            print(
                f"    q {share:.0%} / 추천 {door_label(door)} / 예상 {seating_label(estimated[door])} / "
                f"완전 정보 기준 {seating_label(actual)} / "
                f"q 100% 추천 문과 대기 지표 차이 {actual[0] - full_seconds:+d}초"
            )


def optimal_small_case(releases, deadlines, times):
    """최다 착석, 이어 최소 총 대기 순으로 모든 소규모 배정을 비교한다."""
    if len(releases) > 4 or len(deadlines) > 6:
        raise ValueError("완전 탐색은 좌석 4개, 등록자 6명까지 실행할 수 있습니다.")
    if not releases or not deadlines:
        return 0, 0
    release = min(releases)
    index = releases.index(release)
    other_seats = releases[:index] + releases[index + 1:]
    best = optimal_small_case(other_seats, deadlines, times)
    for index, deadline in enumerate(deadlines):
        if release < deadline:
            remaining = deadlines[:index] + deadlines[index + 1:]
            count, seconds = optimal_small_case((*other_seats, deadline), remaining, times)
            candidate = count + 1, seconds + times[release]
            if (candidate[0], -candidate[1]) > (best[0], -best[1]):
                best = candidate
    return best


def experiment_fairness():
    """선착순과 가능한 모든 배정에서의 착석 인원 및 총 대기를 비교한다."""
    print("\n[선착순 배정] 총 대기 시간은 착석에 성공한 사람만 합산")
    times = (0, 120, 240, 360, 480, 600, 720)
    examples = (
        ((0,), (3, 1)),
        ((0, 1), (2, 3, 4)),
        ((0, 1, 1, 2), (6, 5, 2, 1, 3, 4)),
    )
    for releases, deadlines in examples:
        tree = BinarySearchTree()
        for index, release in enumerate(releases, 1):
            tree.insert((release, index), Seat(index, 1, 1))
        fcfs_count, fcfs_seconds = assign_waiting(tree, deque(deadlines), times)
        best_count, best_seconds = optimal_small_case(releases, deadlines, times)
        print(
            f"  좌석 해제 역 순번 {releases}, 등록자 하차 역 순번 {deadlines} / "
            f"선착순 {fcfs_count}명·{fcfs_seconds}초 / 완전 탐색 {best_count}명·{best_seconds}초"
        )


def simulate(data, directory):
    """세 환승역의 혼잡도별 CSV를 만들고 명세서의 검증 실험을 실행한다."""
    print("지하철 승차 위치 추천 시뮬레이션")
    print(f"평일 08시 / 선바위 출발 / 4호선 상행 / 난수 시드 {SEED}")
    print("관측 혼잡도는 08:00·08:30 평균이며, 두 하차 인원에 시나리오/관측 평균을 곱한다.")
    chungmuro_settings = default_transfer_settings(DEMO_QUERIES[2])
    print(f"일반 기본값은 인접 칸 각각에 빠른 문 쏠림분의 {ADJACENT_CAR_SHARE:.0%}를 배정한다.")
    print(f"충무로 4호선 상행→3호선의 기본 쏠림분은 {chungmuro_settings.fast_door_share:.0%}, 앞뒤 인접 칸의 배분은 각각 쏠림분의 {chungmuro_settings.adjacent_car_share:.0%}다.")
    print("하차 전 앉을 수 있는 문이 하나도 없으면 환승 우선 100%를 적용한다.")
    print("혼잡도별 seated.csv와 waiting.csv는 data/simulation/<환승역>/<혼잡도>/에 저장한다.")
    print("같은 역에서 문별 최적 시간이 같으면 앞쪽 문, 설비 거리가 같으면 작은 경로 번호를 우선한다.")
    print("충무로 4호선 상행 우회 경로 네 곳은 B2→B4 설비의 대기열을 공유한다.")
    print("하차 시간은 정차부터 갈아탈 승강장 도착까지의 추정치다. 착석 시간은 가상 승객 자료로 계산했다.")

    simulations = {}
    for query in DEMO_QUERIES:
        profile = validate_query(data, query)
        cases = {}
        simulations[query.destination] = cases
        observed = observed_congestion(data, query)
        fast = data.fast_doors[query.transfer_key]
        seats = seat_catalog(data.lines[query.line])
        print(f"\n[{query.destination}] 4호선 상행 → {query.next_line} {query.next_direction}")
        print(f"  관측 평균 {observed:.2f}% / 빠른 환승 문 {door_label(fast)} / 경로 {len(data.routes[query.transfer_key])}개")
        reference_times, _ = alighting_times(data, query)
        reference_best = recommend_door(1, reference_times, None)
        print(
            f"  관측 혼잡도 기준 추정 / 하차 최적 {door_label(reference_best)} {reference_times[reference_best]:.2f}초 / "
            f"빠른 환승 문 {reference_times[fast]:.2f}초"
        )
        for congestion in SCENARIOS:
            folder = directory / query.destination / str(congestion)
            generate_passenger_files(folder, data, query, profile, congestion, Settings())
            passengers = load_passengers(folder, seats, profile)
            estimates, routes = alighting_times(data, query, congestion)
            seating = seating_times(data, query, profile, passengers)
            cases[congestion] = Scenario(estimates, routes, seating, passengers)
            fastest = recommend_door(1, estimates, None)
            print(
                f"  {congestion:>3}% / 하차 최적 {door_label(fastest)} {estimates[fastest]:.2f}초 / "
                f"빠른 환승 문 {estimates[fast]:.2f}초 / 차이 {estimates[fast] - estimates[fastest]:.2f}초"
            )
        intervals = crossover_ranges(data, query, cases, fast)
        if intervals:
            ranges = ", ".join(f"{first}%" if first == last else f"{first}~{last}%" for first, last in intervals)
            print(f"  다른 문이 더 빠른 혼잡도(0~200%, 1%p 간격) {ranges}")
        else:
            print("  정수 혼잡도 0~200%에서 빠른 환승 문보다 더 빠른 문은 없었다.")
        for congestion in (50, 150):
            print(f"  선호도 비교(혼잡도 {congestion}%)")
            case = cases[congestion]
            for alpha in (0.0, 0.5, 1.0):
                door = recommend_door(alpha, case.exit_times, case.seat_times)
                waiting = f" / {seating_label(case.seat_times[door])}" if alpha < 1 else ""
                applied = applied_transfer_preference(alpha, case.seat_times)
                override = " / 환승 우선 100% 적용" if applied > alpha else ""
                print(f"    α {alpha:g} / 추천 {door_label(door)} / 하차 {case.exit_times[door]:.2f}초{waiting}{override}")
        experiment_sensitivity(data, query, profile, cases)
        experiment_information(data, query, profile, cases)

    experiment_routes(data, simulations)
    experiment_fairness()


# ===== 실행부 =====


def prompt_for(message, parse):
    """입력을 검증하고 올바른 값이 들어올 때까지 다시 묻는다."""
    while True:
        try:
            return parse(input(message).strip())
        except ValueError as error:
            print(error)


def pick_option(message, choices, aliases=None):
    """허용된 값 중 하나를 선택하게 한다."""
    def parse(value):
        """선택값과 노선 번호 또는 시각의 짧은 표기를 확인한다."""
        if aliases:
            value = aliases.get(value, value)
        if value not in choices:
            raise ValueError("표시된 목록에서 골라 주세요.")
        return value

    return prompt_for(f"{message} ({' / '.join(choices)}) > ", parse)


def parse_preference(value):
    """백분율로 입력된 빠른 하차 선호도를 0~1 가중치로 바꾼다."""
    try:
        percent = float(value.removesuffix("%"))
    except ValueError:
        percent = float("nan")
    if not isfinite(percent) or not 0 <= percent <= 100:
        raise ValueError("빠른 하차 선호도는 0부터 100까지의 숫자로 입력해 주세요.")
    return percent / 100


def read_query(data):
    """실제 입력 자료로 가능한 노선·역·방향·시간만 선택하게 한다."""
    routes = [key for key in data.routes if key[1:3] in data.stations]
    if not routes:
        raise ValueError("운행 자료와 환승 자료가 모두 있는 노선이 없습니다.")
    line_aliases = {line.removesuffix("호선"): line for line in data.lines}
    line = pick_option("탑승 노선", sorted(dict.fromkeys(key[1] for key in routes)), line_aliases)
    line_directions = sorted(dict.fromkeys(key[2] for key in routes if key[1] == line))
    direction = pick_option("진행 방향", line_directions)
    destinations = dict.fromkeys(key[0] for key in data.routes if key[1:3] == (line, direction))
    available = {}

    def parse_origin(origin):
        """탑승역 이후에 이용할 수 있는 환승역만 골라 둔다."""
        profile = build_profile(data, Query(origin, "", line, direction, "", "", "", 0))
        reachable = [station for station in destinations if profile.positions.get(station, 0) > 0]
        if not reachable:
            raise ValueError("이 탑승역 다음에 지원하는 환승역이 없습니다. 탑승역을 다시 입력해 주세요.")
        available[origin] = reachable
        return origin

    origin = prompt_for("탑승역 > ", parse_origin)
    destination = pick_option("하차역", available[origin])
    transfers = [key for key in data.routes if key[:3] == (destination, line, direction)]
    next_line = pick_option("갈아탈 노선", sorted(dict.fromkeys(key[3] for key in transfers)), line_aliases)
    next_directions = sorted(dict.fromkeys(key[4] for key in transfers if key[3] == next_line))
    next_direction = pick_option("갈아탈 방향", next_directions)
    hour_aliases = {form: hour for hour in HOURS for form in (str(int(hour)), hour + "시", str(int(hour)) + "시")}
    hour = pick_option("평일 시간대", HOURS, hour_aliases)
    alpha = prompt_for("빠른 하차 선호도 (0~100%) > ", parse_preference)
    return Query(origin, destination, line, direction, next_line, next_direction, hour, alpha)


def main():
    """대화형 추천 또는 검증 시뮬레이션을 실행한다."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--simulate", action="store_true", help="세 환승역의 검증 실험 실행")
    mode.add_argument("--legacy", action="store_true", help="기존 세 환승역의 대화형 추천 실행")
    mode.add_argument(
        "--existing-passengers", action="store_true",
        help="가상 승객 생성 대신 data/seated.csv와 data/waiting.csv에서 등록자 읽기",
    )
    options = parser.parse_args()
    try:
        if not (options.simulate or options.legacy or options.existing_passengers):
            from subway_network import NETWORK_FILE, run_cli

            if NETWORK_FILE.is_file():
                run_cli()
                return 0
        data = load_data(DATA_DIR)
        if options.simulate:
            simulate(data, DATA_DIR / "simulation")
            return 0
        query = read_query(data)
        profile = validate_query(data, query)
        congestion = observed_congestion(data, query)
        exit_times, routes = alighting_times(data, query)
        seats = None
        if query.alpha < 1:
            folder = DATA_DIR
            if not options.existing_passengers:
                folder = DATA_DIR / "simulation" / "interactive"
                generate_passenger_files(folder, data, query, profile, congestion, Settings())
            passengers = load_passengers(folder, seat_catalog(data.lines[query.line]), profile)
            seats = seating_times(data, query, profile, passengers)
        print_recommendation(data, query, congestion, exit_times, routes, seats)
    except (EOFError, KeyboardInterrupt):
        print("\n입력을 종료했습니다.")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"자료를 처리하지 못했습니다. {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
