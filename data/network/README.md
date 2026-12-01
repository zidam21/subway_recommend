# 1~9호선과 수인분당선 추천 데이터

확인일은 2026년 12월 1일입니다. `data/raw/`에는 다운로드하거나 기존에 확보했던 공개 원본을 모았고, `data/network/`에는 코드가 사용하는 가공 CSV와 같은 내용을 묶은 `network.json`을 저장했습니다.

## 적용 기준

- 노선 간 환승을 대상으로 합니다. 지선과 응암순환을 포함하며, 선택한 시간대에 실제로 탑승역과 환승역에 순서대로 정차한 평일 일반열차를 사용합니다. 시간대는 환승역 도착 기준입니다. 기존 세 역 검증은 `--simulate`로 재현됩니다.
- 차량은 1~4호선 일반 본선 10량, 5~7호선 8량, 8~9호선과 수인분당선 6량입니다. 광명셔틀과 성수지선은 4량, 신정지선은 6량입니다. 칸당 좌석은 기존 설계의 54석과 노약자석 12석을 가정합니다. 9호선은 혼잡도 원본의 편성 정원 922명을, 다른 노선은 기존 모형의 칸당 160명을 사용합니다. [서울시 지하철 현황](https://news.seoul.go.kr/traffic/archives/1551), [코레일 전동열차 편성 FAQ](https://info.korail.com/info/selectBbsNttList.do?bbsNo=205&key=817&pageIndex=3), [9호선 혼잡도 기준](https://www.data.go.kr/data/15112492/fileData.do)
- 확장 범위에서는 일반열차 정차 횟수와 연결 구간의 시각표 중앙값을 사용합니다. 공개 시각표의 시행일과 혼잡도 조사일에는 차이가 있습니다. 혼잡도, 승하차 및 시설 자료가 부족한 곳은 각 결과의 근거에 대체 방법을 표시합니다.
- 환승역 전에 앉을 수 있는 문이 하나도 없으면 환승 우선 100%로 추천합니다. 빠른 환승 문 쏠림분의 15%씩은 앞뒤 한 칸의 네 문에 균등 배분합니다. 열차 끝에서 인접 칸이 없는 방향의 몫은 빠른 환승 문에 배정합니다.
- 충무로 4호선 상행에서 3호선으로 갈아탈 때는 쏠림 비율을 44%로 두고, 앞뒤 인접 칸 각각에 그 쏠림분의 3%를 배정합니다. 문별 직결·우회 비교를 위한 모형 가정입니다.

## 공개 원본과 적용 방법

| 분야 | 사용한 원본과 방법 |
|---|---|
| 1~9호선 운행 | 서울교통공사 2026-09-01 시각표의 평일 일반열차. [공공데이터포털](https://www.data.go.kr/data/15098251/fileData.do) |
| 수인분당선 운행 | 코레일 2026-08-22 적용 XLSX의 평일 시각표. 두 방향의 급행 22편은 일반열차 계산에서 제외했습니다. [코레일 시간표 원본](https://www.korail.com/file/cubedata/COMMON/jfile/202608/21/202608211a02345f4b6660.xlsx) |
| 시간당 하차 | 2026-10 월합계와 평일·주말 비율을 적용합니다. 서울·코레일·남양주·인천 원본을 사용하고, 같은 역의 비율이 없으면 노선·시간대 또는 전체 시간대 중앙값을 적용합니다. 월합계 결측은 노선·시간대 중앙값이며 근거 열에 표시됩니다. [서울 월합계](https://data.seoul.go.kr/dataList/OA-12252/S/1/datasetView.do), [서울 일별](https://www.data.go.kr/data/15048032/fileData.do), [코레일 월합계](https://www.data.go.kr/data/15154382/fileData.do), [남양주 진접선 자료실](https://www.ncuc.or.kr/jj_line/1734), [인천 월합계](https://www.ictr.or.kr/main/bbs/bbsMsgDetail.do?bcd=opendata&cate1=918&msg_seq=4105), [인천 일별](https://www.data.go.kr/data/15159353/fileData.do) |
| 혼잡도 | 1~8호선은 서울교통공사 2026-09-30 평일 표, 9호선은 2026년 7월 평일 일반열차 조사입니다. 2호선 지선은 방향 명칭의 대응이 확인되지 않아 공개된 양수 값의 평균을 사용합니다. 1호선 코레일 구간과 수인분당선 결측은 2019년 서울 경계 통과 방향별 구간 자료로 대체합니다. 나머지 결측은 노선·방향·시간별 중앙값을 적용합니다. [1~8호선 혼잡도](https://www.data.go.kr/data/15071311/fileData.do), [9호선 혼잡도](https://data.seoul.go.kr/dataList/OA-22197/F/1/datasetView.do), [광역교통 조사 표 4-47](https://www.codil.or.kr/filebank/original/RK/OTKCRK240571/OTKCRK240571.pdf#page=134) |
| 코레일 혼잡도 보조 | 2018년·2021년 공개본의 첨두 최고 구간 수치를 확인했습니다. 날짜·범위가 다른 역별 관측값과 섞지 않았습니다. [2018년 CSV](https://www.data.go.kr/data/15088856/fileData.do), [2021년 첨두 구간 자료](https://www.data.go.kr/data/15119451/fileData.do) |
| 환승 문과 거리 | 서울교통공사 2026-09-01 방향별 환승 정보, 국토교통부 2026-11-13 빠른 환승 문을 함께 사용합니다. 방향별 통로 시간이 없으면 동일 노선쌍 값 또는 공개값 중앙값을 씁니다. 초지 4호선↔수인분당선은 공용 운행 구간과 실제 정차 기록으로 연결을 확인하고 해당 공용 구간의 환승시간을 적용합니다. [방향별 환승](https://www.data.go.kr/data/15098252/fileData.do), [빠른 환승](https://www.data.go.kr/data/15151816/fileData.do), [노선쌍 거리](https://www.data.go.kr/data/15044419/fileData.do), [안산선 공용 운행](https://www.ansan.go.kr/ansanline/introduction/what-is-ansan-line) |
| 시설 대기 | 기존 세 역의 검증한 경로 상세는 그대로 사용합니다. 다른 역은 공개 문을 경로 입구로 사용하며 설비 종류·대수가 확인되지 않으면 에스컬레이터 1대 처리율을 가정합니다. 방향별 문 번호를 확인하지 못한 경우 편성 중앙을 추정 기준 문으로 표시합니다. [서울교통공사 설치현황](https://data.seoul.go.kr/dataList/OA-22486/L/1/datasetView.do), [전국철도 환승 절차](https://www.data.go.kr/data/15130556/fileData.do) |
| 환승 수요 | 서울교통공사 역별 평일 환승 일평균을 기준으로 개찰 승하차 비중을 적용합니다. 역별 환승 일평균 결측은 관측 역 환승량/개찰량 비율의 중앙값을 적용합니다. 결과 열에는 이 값을 추정치로 표시합니다. [역별 환승 인원](https://data.seoul.go.kr/dataList/OA-12033/S/1/datasetView.do) |

가공 절차는 `python research/build_network.py`로 실행합니다. `python site/build.py`가 가공 데이터를 브라우저 실행용 Python 코드와 함께 묶습니다. 로컬 웹은 `python -m http.server 8123 --directory site/dist`를 실행하고 브라우저에서 `http://localhost:8123/`를 열면 사용할 수 있습니다. 웹은 Pyodide 런타임을 처음 로드할 때 인터넷 연결이 필요합니다. [Pyodide CDN 배포 문서](https://pyodide.org/en/0.29.4/usage/working-with-bundlers.html)
