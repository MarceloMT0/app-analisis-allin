from allin_imports import PILOT_SOURCE_FILENAMES, PREVENTIVOS_SOURCE_SPECS


def test_preventivos_uses_seven_xlsx_files_and_ten_logical_sources() -> None:
    assert len(PILOT_SOURCE_FILENAMES) == 7
    assert len(PREVENTIVOS_SOURCE_SPECS) == 10
    assert all(name.endswith(".xlsx") for name in PILOT_SOURCE_FILENAMES)
    assert len({source.table_name for source in PREVENTIVOS_SOURCE_SPECS}) == 10
