# 입력 자료 작성 결과

확인일: 2026-12-01. 데이터 행 수는 헤더를 제외한다. 미확인값은 빈칸이며 실제 0으로 대체하지 않았다.

## 범위

- 사당·동대문역사문화공원: 2↔4호선 환승(경로 하나인 경우)
- 충무로: 3↔4호선 환승(경로를 고르는 경우, 다익스트라 시연)
- 평일 출근 07~09시, 퇴근 18~20시

## 2026-12-01 정정·추가 요약

- **2호선 내선/외선 정정**: 사당에서 내선=낙성대 방면, 외선=방배 방면. 혼잡도를 뺀 파일의 라벨을 바로잡았다.
- **3호선·충무로 추가**: `stations_3_상행/하행`, `alighting_3`과 충무로 운행 횟수·혼잡도·빠른 환승 문·경로·환승거리·환승 하차를 넣었다.
- **경로 표 확장**: `escalators.csv`에 `경로 종류`, `설비 종류`, `설비 대수`, `2단계 설비 종류`, `2단계 설비 대수` 열을 추가했다. 충무로 4호선 상행→3호선은 경로 5개(직결 계단 + 에스컬레이터 우회 4곳)다.
- **환승 하차 추정**: `transfer_alighting.csv`(24행). 하차역이 환승역이면 코드에서 H에 더한다.
- **충무로 개찰구 분할**: 원본이 4호선 행에만 집계되어 3·4호선에 반씩 나눴다. 기존 `alighting_4`의 충무로 값도 반으로 바뀌었다.
- **빈칸 보완**: 빠른 환승 진행 방향, 역간 시간, 코레일 구간 하차(4호선 22역·일산선 10역은 같은 노선 k 중앙값).

근거와 식은 [assumptions.md](assumptions.md) 맨 앞의 두 절에 있다.

## 파일 목록

| 파일 | 구분 | 행 수 | 빈 셀 수 |
|---|---|---:|---:|
| [alighting_2.csv](alighting_2.csv) | 요청 CSV | 172 | 0 |
| [alighting_3.csv](alighting_3.csv) | 요청 CSV | 176 | 0 |
| [alighting_4.csv](alighting_4.csv) | 요청 CSV | 204 | 0 |
| [alighting_factors.csv](alighting_factors.csv) | 검증·주석 보조 CSV | 552 | 1192 |
| [congestion.csv](congestion.csv) | 요청 CSV | 96 | 0 |
| [escalator_facilities_evidence.csv](escalator_facilities_evidence.csv) | 검증·주석 보조 CSV | 17 | 0 |
| [escalators.csv](escalators.csv) | 요청 CSV | 36 | 0 |
| [fast_doors.csv](fast_doors.csv) | 요청 CSV | 24 | 0 |
| [fast_doors_evidence.csv](fast_doors_evidence.csv) | 검증·주석 보조 CSV | 24 | 8 |
| [lines.csv](lines.csv) | 요청 CSV | 3 | 0 |
| [missing_values.csv](missing_values.csv) | 검증·주석 보조 CSV | 4 | 0 |
| [route_notes.csv](route_notes.csv) | 검증·주석 보조 CSV | 42 | 12 |
| [stations_2_내선.csv](stations_2_내선.csv) | 요청 CSV | 43 | 0 |
| [stations_2_외선.csv](stations_2_외선.csv) | 요청 CSV | 43 | 0 |
| [stations_3_상행.csv](stations_3_상행.csv) | 요청 CSV | 44 | 1 |
| [stations_3_하행.csv](stations_3_하행.csv) | 요청 CSV | 44 | 1 |
| [stations_4_상행.csv](stations_4_상행.csv) | 요청 CSV | 51 | 1 |
| [stations_4_하행.csv](stations_4_하행.csv) | 요청 CSV | 51 | 1 |
| [timetable_evidence.csv](timetable_evidence.csv) | 검증·주석 보조 CSV | 272 | 12 |
| [timetable_hourly_evidence.csv](timetable_hourly_evidence.csv) | 검증·주석 보조 CSV | 791 | 65 |
| [timetable_station_inventory.csv](timetable_station_inventory.csv) | 검증·주석 보조 CSV | 138 | 0 |
| [trains_per_hour.csv](trains_per_hour.csv) | 요청 CSV | 48 | 0 |
| [transfer_alighting.csv](transfer_alighting.csv) | 추가 CSV(환승 하차 추정) | 24 | 0 |
| [transfer_distance.csv](transfer_distance.csv) | 요청 CSV | 6 | 0 |
| [file_manifest.csv](file_manifest.csv) | 검증·주석 보조 CSV | 25 | 0 |

## 남은 빈칸

요청 CSV에 남은 빈칸은 4개다. 모두 노선 종점(3호선 대화·오금, 4호선 진접·오이도)의 '다음 역까지 운행 시간'으로 구조적 비해당값이다. 위치는 [missing_values.csv](missing_values.csv)에 있다.

## 가정으로 채운 값

- 칸당 좌석 54석·노약자석 12석(2·3·4호선). 편성 10칸.
- 사당·동대문역사문화공원의 처리 지점 위치: 빠른 환승 문으로 대체.
- 충무로 직결 계단 위치: 빠른 환승 문으로 대체(공식 시설 자료에 없음).
- 코레일 구간 하차의 k: 같은 노선 k 중앙값.
- 충무로 개찰구 하차의 3·4호선 반반 분할.
- 환승 하차: 노선쌍 몫(동대문역사문화공원)·방향 몫 0.5·시간대 비중.

## 검증

열 수, 노선별 역 수(2호선 43, 3호선 44, 4호선 51), 방향별 역 순서(사당 외선 다음 방배, 내선 다음 낙성대, 충무로 3호선 상행 다음 을지로3가, 4호선 상행 다음 동대문역사문화공원), 혼잡도 라벨과 운행 횟수 방향, 섬식 승강장 41−n 대칭(사당·동대문역사문화공원 4호선, 충무로 3호선 시설), 충무로 에스컬레이터 대수(4호선 상행 B3→B2 5대, 3호선 B4→B2 3대, B2→B4 1대, 4호선 하행 B2→B3 2대), 하차·환승 추정 수식을 확인했다. seated.csv와 waiting.csv는 코드가 생성한다.
