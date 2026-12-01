"""Convert the Korail timetable in force from 2026-08-22 to weekday calls.

Source: https://www.korail.com/file/cubedata/COMMON/jfile/202608/21/202608211a02345f4b6660.xlsx
The public line station numbers are used for 역사코드. The workbook cell range
in 고유번호 locates the original arrival and departure cells. Hours >=24 are
the following calendar day's hours within the same railway service day.
"""

import csv
import re
from collections import Counter
from datetime import time
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data' / 'raw'

# National Railway August 2026 content uses these abbreviated names in column A.
ALIASES = {
    '신인천': '인천',
    '남동인': '남동인더스파크',
    '인천논': '인천논현',
    '소래포': '소래포구',
    '신길온': '신길온천',
    '신수원': '수원',
    '수원시': '수원시청',
    '매탄권': '매탄권선',
    '대모산': '대모산입구',
    '구룡역': '구룡',
    '강남구': '강남구청',
    '로데오': '압구정로데오',
}

# Public line numbers in Cheongnyangni to Incheon order, skipping unused K268.
# https://subway.bebop81.com/서울/수인분당선/
STATIONS = (
    '청량리 왕십리 서울숲 압구정로데오 강남구청 선정릉 선릉 한티 도곡 구룡 개포동 대모산입구 '
    '수서 복정 가천대 태평 모란 야탑 이매 서현 수내 정자 미금 오리 죽전 보정 구성 신갈 '
    '기흥 상갈 청명 영통 망포 매탄권선 수원시청 매교 수원 고색 오목천 어천 야목 사리 '
    '한대앞 중앙 고잔 초지 안산 신길온천 정왕 오이도 달월 월곶 소래포구 인천논현 '
    '호구포 남동인더스파크 원인재 연수 송도 인하대 숭의 신포 인천'
).split()
CODES = dict(zip(STATIONS, [f'K{code}' for code in range(209, 273) if code != 268], strict=True))


def station_name(value):
    name = value.strip()
    return ALIASES.get(name, name)


def service_time(cell, previous):
    if cell.value is None or isinstance(cell.value, str) and not cell.value.strip():
        return '', previous
    if not isinstance(cell.value, time):
        raise ValueError(f'Unexpected timetable value at {cell.coordinate}: {cell.value!r}')

    clock = cell.value
    hour = clock.hour
    if previous is not None and previous[0] >= 23 and hour <= 1:
        hour += 24
    current = hour, clock.minute, clock.second
    if previous is not None and current < previous:
        raise ValueError(f'Time goes backward at {cell.coordinate}')
    return f'{hour:02}:{clock.minute:02}:{clock.second:02}', current


def extract_sheet(sheet, direction):
    station_rows = range(5, 130, 2)
    names = [station_name(sheet.cell(row, 1).value) for row in station_rows]
    expected_order = STATIONS[::-1] if direction == 'UP' else STATIONS
    if names != expected_order:
        raise ValueError(f'Unexpected station order in {sheet.title}')

    output = []
    passes = 0
    for column in sheet.iter_cols(min_col=2):
        train = column[3].value
        if train is None and not any(isinstance(cell.value, time) for cell in column):
            continue
        if not re.fullmatch(r'K\d+', str(train)):
            raise ValueError(f'Unexpected train code at {column[3].coordinate}: {train!r}')

        origin = station_name(column[1].value)
        destination = station_name(column[2].value)
        previous = None
        row_calls = []
        train_passes = 0
        for station, row in zip(names, station_rows, strict=True):
            arrival_cell, departure_cell = column[row - 1:row + 1]
            arrival, previous = service_time(arrival_cell, previous)
            departure, previous = service_time(departure_cell, previous)
            if not arrival and not departure:
                continue

            # K63xx trains publish departure-row times at intermediate stations
            # they pass through, with a blank arrival row. The origin also has
            # just a departure time, and the destination has only an arrival.
            if station != origin and not arrival and departure:
                train_passes += 1
                continue
            if (bool(arrival), bool(departure)) != (station != origin, station != destination):
                raise ValueError(f'Incomplete stop for {train} at {arrival_cell.coordinate}')

            row_calls.append((
                f'{sheet.title}!{arrival_cell.coordinate}:{departure_cell.coordinate}',
                '수인분당선', CODES[station], station, 'DAY', direction,
                '1' if train.startswith('K63') else '0', train, arrival, departure,
                origin, destination,
            ))
        if not row_calls or (row_calls[0][3], row_calls[-1][3]) != (origin, destination):
            raise ValueError(f'Scheduled endpoints do not match header for {train}')
        if bool(train_passes) != train.startswith('K63'):
            raise ValueError(f'Unexpected pass-through pattern for {train}')
        passes += train_passes
        output.extend(row_calls)
    return output, passes


def main():
    workbook = load_workbook(RAW / 'suin-bundang-timetable.xlsx', data_only=True)
    with (ROOT / 'research' / 'timetable-source.csv').open(encoding='cp949', newline='') as source:
        columns = next(csv.reader(source))

    rows = []
    for tab, direction in [('평일상행', 'UP'), ('평일하행', 'DOWN')]:
        calls, passes = extract_sheet(workbook[tab], direction)
        counts = Counter((row[6], row[7]) for row in calls)
        print(f'{direction}: {len(calls)} stops, {len(counts)} trains, '
              f'{sum(express == "1" for express, _ in counts)} express trains, '
              f'{passes} pass-through times')
        rows.extend(calls)
    if len({row[0] for row in rows}) != len(rows):
        raise ValueError('Duplicate workbook references')

    with (RAW / 'suin-bundang-timetable.csv').open('w', encoding='utf-8-sig', newline='') as target:
        writer = csv.writer(target)
        writer.writerow(columns)
        writer.writerows(rows)


if __name__ == '__main__':
    main()
