"""Extract weekday ordinary passenger services from the source timetables."""

import csv
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path
from statistics import median
from typing import Callable, NamedTuple


DIRECTIONS = {'IN': '외선', 'OUT': '내선', 'UP': '상행', 'DOWN': '하행'}
HOUR_BITS = {7: 1, 8: 2, 18: 4, 19: 8}


class Call(NamedTuple):
    station: str
    arrival: int | None
    departure: int | None

    @property
    def time(self) -> int:
        if self.arrival is not None:
            return self.arrival
        if self.departure is not None:
            return self.departure
        raise ValueError(f'Missing both arrival and departure at {self.station}')


def clock_seconds(value: str) -> int | None:
    if not value:
        return None
    # Hours 24 and 25 belong to the previous calendar day's service.
    hour, minute, second = map(int, value.split(':'))
    return hour * 3600 + minute * 60 + second


def timetable_rows(raw: Path):
    for filename, encoding in (
        ('seoul-metro-timetable.csv', 'cp949'),
        ('suin-bundang-timetable.csv', 'utf-8-sig'),
    ):
        with (raw / filename).open(encoding=encoding, newline='') as source:
            for row in csv.DictReader(source):
                if row['주중주말'] == 'DAY' and row['급행여부'] == '0':
                    yield row


def read_timetables(raw: Path, canon: Callable[[str], str]) -> tuple[dict, dict, dict, dict, dict]:
    """Return observed patterns, station codes, two direction indexes, and counts.

    Each pattern contains the stops, arrival-to-arrival seconds, per-stop hour
    bitsets, and the number of trains sharing the ordered stops. Count keys use
    two-digit hours and are present where the schedule contains a station call.
    """
    station_name = cache(canon)
    calls_by_train = defaultdict(set)
    endpoints = {}
    codes = {}

    for row in timetable_rows(raw):
        source_line = row['호선']
        line = f'{source_line}호선' if source_line.isdecimal() else source_line
        direction = DIRECTIONS[row['방향']]
        train = (line, direction, row['열차코드'])
        station = station_name(row['역사명'])
        edge_stations = station_name(row['출발역']), station_name(row['도착역'])
        if endpoints.setdefault(train, edge_stations) != edge_stations:
            raise ValueError(f'Conflicting timetable terminals for {train}')

        code = row['역사코드']
        if codes.setdefault(code, (line, station)) != (line, station):
            raise ValueError(f'Conflicting timetable station code {code}')
        calls_by_train[train].add(Call(
            station,
            clock_seconds(row['열차도착시간']),
            clock_seconds(row['열차출발시간']),
        ))

    pattern_counts = Counter()
    masks_by_pattern = {}
    travel_times = defaultdict(list)
    next_directions = defaultdict(set)
    terminal_directions = defaultdict(set)
    counts = Counter()

    for train, distinct_calls in sorted(calls_by_train.items()):
        line, direction, _ = train
        origin, terminal = endpoints[train]
        calls = sorted(distinct_calls, key=lambda call: call.time)
        if (calls[0].station, calls[-1].station) != (origin, terminal):
            raise ValueError(f'Timetable calls do not match the terminals for {train}')

        stops = tuple(call.station for call in calls)
        pattern = (line, direction, stops)
        pattern_counts[pattern] += 1
        hour_masks = masks_by_pattern.setdefault(pattern, [0] * len(stops))
        for index, call in enumerate(calls):
            terminal_directions[line, call.station, terminal].add(direction)
            hour = call.time // 3600
            if hour in HOUR_BITS:
                hour_masks[index] |= HOUR_BITS[hour]
                counts[line, call.station, direction, f'{hour:02}'] += 1

        for before, after in zip(calls, calls[1:]):
            elapsed = after.time - before.time
            if elapsed <= 0 or (before.departure is not None and before.departure >= after.time):
                raise ValueError(f'Overlapping timetable calls for {train}: {before} then {after}')
            travel_times[line, before.station, after.station].append(elapsed)
            next_directions[line, before.station, after.station].add(direction)

    median_times = {edge: int(median(values) + 0.5) for edge, values in travel_times.items()}
    services = defaultdict(list)
    for pattern, trip_count in sorted(pattern_counts.items()):
        line, direction, stops = pattern
        durations = [median_times[line, before, after] for before, after in zip(stops, stops[1:])]
        services[line, direction].append([list(stops), durations, masks_by_pattern[pattern], trip_count])

    return dict(services), codes, dict(next_directions), dict(terminal_directions), dict(counts)
