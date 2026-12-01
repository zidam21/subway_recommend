"""로컬 파이썬 모듈과 정규화 자료를 동일한 웹 실행 묶음에 넣는다."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "network.zip"
FILES = (
    "subway_recommend.py", "subway_network.py", "web_bridge.py", "data/network/network.json",
)


def build():
    """브라우저에 필요한 코드와 가공 데이터만 배포 압축에 포함한다."""
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(DEST, "w", ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.writestr(ZipInfo(name), (ROOT / name).read_bytes(), compress_type=ZIP_DEFLATED)
    print(f"{DEST} ({DEST.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
