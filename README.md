# 지하철 탑승 위치 추천

서울·수도권 1~9호선과 수인분당선의 평일 일반열차를 대상으로 환승 예상 시간과 착석 대기 시간을 비교해 탑승 문을 추천합니다. 노선과 지선, 환승역, 두 노선의 진행 방향을 고르고 혼잡도 시나리오를 적용할 수 있습니다.

## 실행

- 파이썬 추천은 `python subway_recommend.py`로 실행합니다.
- 세 역의 기존 검증 실험은 `python subway_recommend.py --simulate`로 실행합니다.
- 로컬 웹은 이 폴더에서 `python -m http.server 8123`를 실행하고 [localhost:8123](http://localhost:8123/)을 엽니다. 브라우저가 Pyodide 런타임을 처음 불러올 때 인터넷 연결이 필요합니다.
- 파이썬 코드 또는 가공 데이터를 수정한 후에는 `python site/build.py`로 웹 계산용 `network.zip`을 다시 생성합니다. GitHub Pages 배포 소스는 `main` 브랜치의 루트입니다.

데이터의 출처와 추정 기준은 [가공 데이터 안내](data/network/README.md)에 정리했습니다.
