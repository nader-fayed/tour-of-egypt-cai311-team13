import json
from pathlib import Path

import pytest

from app.data_loader import load_governorates_from_csv, parse_governorates_csv_bytes

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
CSV_PATH = DATA_DIR / "egypt_governorates.csv"
GEOJSON_PATH = DATA_DIR / "egypt_governorates.geojson"


def test_loads_all_27_egyptian_governorates():
    govs = load_governorates_from_csv(CSV_PATH)
    assert len(govs) == 27
    names = {g.governorate for g in govs}
    assert {
        "Cairo",
        "Alexandria",
        "Aswan",
        "North Sinai",
        "New Valley",
        "Matrouh",
    }.issubset(names)
    cairo = next(g for g in govs if g.governorate == "Cairo")
    assert cairo.id == "cairo"
    assert cairo.capital == "Cairo"
    assert cairo.region == "Greater Cairo"
    assert 29.9 <= cairo.latitude <= 30.2
    assert 31.1 <= cairo.longitude <= 31.4


def test_no_hardcoded_data_loads_arbitrary_external_csv(tmp_path: Path):
    custom_csv = tmp_path / "custom_cities.csv"
    custom_csv.write_text(
        "id,governorate,capital,region,latitude,longitude\n"
        "alpha,Alpha,Alpha City,North,10.0,20.0\n"
        "beta,Beta,Beta City,South,11.0,21.0\n"
        "gamma,Gamma,Gamma City,East,12.0,22.0\n",
        encoding="utf-8",
    )
    govs = load_governorates_from_csv(custom_csv)
    assert [g.id for g in govs] == ["alpha", "beta", "gamma"]
    assert all(g.governorate != "Cairo" for g in govs)


def test_parse_custom_uploaded_csv_bytes_with_minimal_columns():
    payload = (
        b"governorate,capital,latitude,longitude\n"
        b"City One,Cap One,30.1,31.2\n"
        b"City Two,Cap Two,29.5,30.8\n"
        b"City Three,Cap Three,28.0,32.1\n"
    )
    govs = parse_governorates_csv_bytes(payload)
    assert len(govs) == 3
    assert [g.id for g in govs] == ["city_one", "city_two", "city_three"]
    assert govs[0].region == "Custom"


def test_rejects_malformed_csv_missing_columns():
    bad_csv = b"governorate,capital\nCairo,Cairo\n"
    with pytest.raises(ValueError, match="Missing required columns"):
        parse_governorates_csv_bytes(bad_csv)


def test_rejects_fewer_than_three_governorates():
    small_csv = (
        b"id,governorate,capital,region,latitude,longitude\n"
        b"cairo,Cairo,Cairo,Greater Cairo,30.0444,31.2357\n"
        b"giza,Giza,Giza,Greater Cairo,30.0131,31.2089\n"
    )
    with pytest.raises(ValueError, match="at least 3"):
        parse_governorates_csv_bytes(small_csv)


@pytest.mark.parametrize(
    "bad_row",
    [
        "c1,C1,Cap1,R,not_a_number,31.0",
        "c1,C1,Cap1,R,30.0,bad_lon",
        "c1,C1,Cap1,R,95.0,31.0",
        "c1,C1,Cap1,R,-91.0,31.0",
        "c1,C1,Cap1,R,30.0,181.0",
        "c1,C1,Cap1,R,30.0,-181.0",
    ],
)
def test_rejects_non_numeric_or_out_of_range_coordinates(bad_row: str):
    csv_bytes = (
        "id,governorate,capital,region,latitude,longitude\n"
        f"{bad_row}\n"
        "c2,C2,Cap2,R,30.1,31.1\n"
        "c3,C3,Cap3,R,30.2,31.2\n"
    ).encode()
    with pytest.raises(ValueError):
        parse_governorates_csv_bytes(csv_bytes)


def test_rejects_duplicate_ids():
    dup_csv = (
        b"id,governorate,capital,region,latitude,longitude\n"
        b"cairo,Cairo,Cairo,Greater Cairo,30.0444,31.2357\n"
        b"cairo,Cairo Dup,Cairo Dup,Greater Cairo,30.1000,31.3000\n"
        b"giza,Giza,Giza,Greater Cairo,30.0131,31.2089\n"
    )
    with pytest.raises(ValueError, match="[Dd]uplicate"):
        parse_governorates_csv_bytes(dup_csv)


def test_egypt_governorates_geojson_has_27_adm1_features():
    assert GEOJSON_PATH.exists(), "data/egypt_governorates.geojson must exist"
    geojson = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    assert geojson.get("type") == "FeatureCollection"
    features = geojson.get("features", [])
    assert len(features) == 27
