# 출처와 기준일

확인일: **2026-12-01, Asia/Seoul**. 최신성은 이 날짜에 공식 사이트에서 실제 제공된 자료를 기준으로 한다. 월이 끝났더라도 아직 공개되지 않은 자료를 추정하지 않았다. 최종 CSV는 모두 UTF-8이다. CP949/EUC-KR 원본은 디코딩 후 UTF-8로 변환했다. 원본과 조회 응답은 작업 폴더의 `research/`에 보존했다.

| 적용 파일 | 공식 자료·URL | 자료 기준일 / 사용 기간 | 확보 결과 |
|---|---|---|---|
| stations_2_내선·외선, stations_4_상행·하행, trains_per_hour, timetable_* | [서울교통공사_서울 도시철도 열차운행시각표](https://www.data.go.kr/data/15098251/fileData.do) | 2026-09-01, 포털 수정 2026-09-14 | 423,107행 CP949 CSV. 첨부 FILE_000000007671122. 평일 DAY만 선택. 코레일 구간도 포함 |
| alighting_2, alighting_4의 불암산~남태령, alighting_factors | [서울시 지하철 호선별 역별 시간대별 승하차 인원 정보 OA-12252](https://data.seoul.go.kr/dataList/OA-12252/S/1/datasetView.do) | **2026-10** 월합계, 원본 작업일자 2026-11-03 | 최신월 내림차순 조회와 공식 CSV 다운로드로 확인. 2026-11은 미공개. 622개 역·호선행. 화면 JSON의 수치 대신 CSV 수치 사용 |
| 위 서울교통공사 구간의 k, alighting_factors | [서울교통공사_역별 일별 시간대별 승하차인원 정보](https://www.data.go.kr/data/15048032/fileData.do) | 최신 연간 파일 2025-12-31, 2025-01~12 수록. **k 사용월 2025-10** | CP949 CSV 199,424행. 첨부 FILE_000000007752626. 같은 역·시간의 주말/평일 비율 계산 |
| alighting_4의 진접·오남·별내별가람, alighting_factors | [남양주도시공사 진접선 자료실](https://www.ncuc.or.kr/jj_line/1734), [2026-10 일간 XLSX](https://www.ncuc.or.kr/File/632a617f6fff652fd95f1dd46ca883d1) | **2026-10** | 지정 서울교통공사 원본에 없는 3역을 해당 운영기관 자료로 보완. 31일 하차행의 월합계와 동일월 k 계산 |
| alighting_4의 선바위~오이도, alighting_factors | [한국철도공사_광역철도 수송인원 및 승하차인원](https://www.data.go.kr/data/15154382/fileData.do), [2026년 공식 수송실적 게시물](https://info.korail.com/info/selectBbsNttView.do?bbsNo=425&key=867&nttNo=26267&pageIndex=1&searchCnd=all), [첨부 XLSX](https://info.korail.com/info/downloadBbsFile.do?atchmnflNo=29066) | **2026-10** | 포털의 공식 외부연계 경로를 따라 최신월 원본 확보. 월합계는 보존했으나 k 원자료가 없어 최종 평일평균 88개는 공란 |
| 평일·공휴일 달력 | [한국천문연구원 2025 달력자료](https://astro.kasi.re.kr/kor/life/post/calendarData?year=2025), [2026 달력자료](https://astro.kasi.re.kr/kor/life/post/calendarData?year=2026) | 2025-10, 2026-10 | 토일·공휴일 합집합으로 휴일수를 계산. 2026-10 평일20일/휴일11일 |
| fast_doors, fast_doors_evidence, 동대문역사문화공원 escalators 대체값 | [국토교통부_철도역 빠른 환승 정보](https://www.data.go.kr/data/15151816/fileData.do) | **2026-11-13** | CP949 CSV, 첨부 FILE_000000007764170. 대상 원본16행을 보존하고 요청 열 투영 후 동일한 행만 합쳐10행 |
| transfer_distance, route_notes | [서울교통공사_환승역거리 소요시간 정보](https://www.data.go.kr/data/15044419/fileData.do) | 포털 표시 **2026-08-31** | CP949 CSV, 첨부 FILE_000000003619893. 첨부 원래 파일명은 `..._20251231.csv`로 포털 기준일과 불일치. 최신 게시 첨부를 사용했고 내부 측정일은 재확인하지 못함 |
| congestion | [서울교통공사_지하철혼잡도정보](https://www.data.go.kr/data/15071311/fileData.do), [열린데이터광장 목록](https://data.seoul.go.kr/dataList/OA-12928/S/1/datasetView.do) | **2026-09-30** | 공공데이터포털 최신 CP949 CSV 첨부 FILE_000000007748080. 평일·두 역·2/4호선만 추출 |
| 사당 escalator_facilities_evidence, escalators 결측 검토 | [서울교통공사_에스컬레이터 설치현황 OA-22486](https://data.seoul.go.kr/dataList/OA-22486/L/1/datasetView.do), [빠른하차정보 OA-22749](https://data.seoul.go.kr/dataList/OA-22749/A/1/datasetView.do), [사당역 공식 안내도](https://www.seoulmetro.co.kr/common/resources/cyber/fileView.jsp?fileName=station_0226.jpg) | 설치현황 **2026-02-11**, API 개별행 **2024-12-31**, 안내도 기준일 미표기 | 설비 위치는 확인. 환승경로별 연결은 미확인이라 최종 경로값에 대입하지 않음 |
| lines 편성 칸 수 | [서울시 도시철도과 지하철 현황](https://news.seoul.go.kr/traffic/archives/1551), [서울교통공사 운행현황](https://www.seoulmetro.co.kr/kr/page.do?menuIdx=513), [코레일 전동열차 FAQ](https://info.korail.com/info/selectBbsNttList.do?bbsNo=205&key=817&pageIndex=3) | 서울시 표 **2025-01-31**, 나머지 페이지 개별 기준일 미표기·2026-12-01 조회 | 본선2호선10칸, 4호선 및 코레일 안산·과천선10칸 확인. 좌석·노약자석은 assumptions.md의 허용 가정 |
| 칸·문 번호 앞쪽 기준 보조 검토 | [서울시 공식 자전거 휴대승차 안내](https://mediahub.seoul.go.kr/archives/2000159) | 2021년 안내, 조회 2026-12-01 | 7호선에서 맨 앞1-1·맨 뒤8-4를 명시. 대상 빠른환승 파일 자체에는 번호 기산방향 정의가 없어 별도 확인 미완료로 기록 |
| transfer_alighting(일평균 환승 인원) | [서울교통공사_환승역_환승인원정보](https://www.data.go.kr/data/15062858/fileData.do), [열린데이터광장 OA-12033](https://data.seoul.go.kr/dataList/OA-12033/S/1/datasetView.do) | 내려받은 게시본(research/transfer73_source.csv). 게시 목록 최신 파일 2026-09-30 | 사당 평일 일평균 160,880, 동대문역사문화공원 226,341 |
| transfer_alighting(시간대 비중·노선쌍 몫) | [서울시 지하철 호선별 역별 시간대별 승하차 인원 정보 OA-12252](https://data.seoul.go.kr/dataList/OA-12252/S/1/datasetView.do) | **2026-10** | research/alighting-monthly-202610.csv의 두 역 전 노선 승하차 |
| stations_4 진접선 3구간 | [서울시 미디어허브 - 4호선 진접선 승차기](https://mediahub.seoul.go.kr/archives/2004163) | 2022-04-15 | 당고개~별내별가람 5분, 별내별가람~오남 6분30초, 오남~진접 2분30초 |
| 2호선 내선/외선 정정 근거 | [사당역(IT위키)](https://itwiki.kr/w/%EC%82%AC%EB%8B%B9%EC%97%AD), 위 congestion 원본 | 조회 2026-12-01 | 방배 방면=외선순환, 낙성대 방면=내선순환. 혼잡도 원본 라벨과 일치 |
| stations_3, trains_per_hour 충무로, timetable_* 3호선 | [서울교통공사_서울 도시철도 열차운행시각표](https://www.data.go.kr/data/15098251/fileData.do) | 2026-09-01 | 3호선 평일 열차 3068K·3051, 충무로 3·4호선 시간당 횟수 |
| alighting_3, alighting_factors 3호선, alighting_4 충무로 | [OA-12252](https://data.seoul.go.kr/dataList/OA-12252/S/1/datasetView.do), [서울교통공사_역별 일별 시간대별 승하차인원](https://www.data.go.kr/data/15048032/fileData.do) | 월합계 **2026-10**, k **2025-10** | 일산선 10역은 OA-12252 `일산선` 행, k는 3호선 중앙값 |
| fast_doors·escalators 충무로 | [국토교통부_철도역 빠른 환승 정보](https://www.data.go.kr/data/15151816/fileData.do), [서울교통공사_에스컬레이터 설치현황 OA-22486](https://data.seoul.go.kr/dataList/OA-22486/L/1/datasetView.do) | 2026-11-13, 설치현황 2026-02-11 | 빠른 환승 8행, 충무로 에스컬레이터 위치·대수 |
| 충무로 승강장 구조 | [충무로역(IT위키)](https://itwiki.kr/w/%EC%B6%A9%EB%AC%B4%EB%A1%9C%EC%97%AD) | 조회 2026-12-01 | 3호선 섬식 B4, 4호선 상대식 B3, 직결 계단과 우회 통로 |
| transfer_distance 충무로, transfer_alighting 충무로, congestion 충무로 | 위 환승거리·환승인원·혼잡도 원본과 같음 | 각 원본 기준일 | 17m/14초, 일평균 141,817명, 3·4호선 혼잡도 |

## 수집·해석 유의사항

- 포털 파일은 `selectFileDataDownload.do` → `check-limit.json` → `fileDownload.do`의 공개 다운로드 절차로 확보했다. 대상 다운로드는 `needCaptcha:false`였다. 원본 URL은 위의 공식 카탈로그에서 재조회할 수 있다.
- 월별 하차 원본은 공개 Sheet의 공식 CSV 내려받기를 사용해 인증키 없이 확보했다. 웹 화면 JSON에는 일부 수치 끝자리 0 누락이 관찰되어 계산에 쓰지 않았다.
- 보조 빠른하차 API는 샘플1~5행 조회 성공, 6행 이후는 `ERROR-335`로 실패했다. 전체 조회용 인증키를 요청했고, 사용자가 **인증키 없이 공개 파일 범위로 진행**하도록 지시하여 추가 인증 조회는 중단했다. 공개 설치현황 파일은 별도로 확보했다.
- `fast_doors.csv` 원본의 종착역명 공란 3개는 섬식 승강장 대칭 검증으로 하행을 확정해 채웠다(2026-12-01, assumptions.md 참조). `fast_doors_evidence.csv`에서 각 값의 원본행·갈아탈 방면을 확인한다.
- 하차값은 게이트 하차통계에서 환산한 추정치이며 차량 안에서 내리는 환승객을 직접 센 값은 아니다. 환승객은 transfer_alighting.csv에 따로 추정했다. 혼잡도는 원본의 정원 대비 백분율이며 좌석 점유율이 아니다.

수집·계산의 상세 기록은 `research/timetable_notes.md`, `research/alighting_notes.md`, `research/facilities_notes.md`, `research/lines_notes.md`에도 보존했다. 최종 사용에 필요한 설명은 이 문서와 assumptions.md, report.md에 포함했다.
