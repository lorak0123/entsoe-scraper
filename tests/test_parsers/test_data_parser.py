import pytest

from entsoe_api.enums import DocumentType
from entsoe_api.parser.data_parser import DataParser


def test_data_parser_to_dataframe(resource_xml_data: bytes | None, resource_params_document_type: DocumentType | None):
    """Test that the DataParser can convert parsed data to a DataFrame."""
    if resource_xml_data is not None and resource_params_document_type is not None:
        res = DataParser.parse_to_dataframe(resource_xml_data, resource_params_document_type)
        assert res is not None, "Parsed DataFrame should not be None."
        assert not res.empty, "Parsed DataFrame should not be empty."
    else:
        pytest.skip("No XML data or document type provided for this resource.")


def test_data_parser_to_dataframe_set(
    resource_xml_data: bytes | None, resource_params_document_type: DocumentType | None
):
    """Test that the DataParser can convert parsed data to a set of DataFrames."""
    if resource_xml_data is not None and resource_params_document_type is not None:
        res = DataParser.parse_data_to_dataframe_set(resource_xml_data, resource_params_document_type)
        assert res is not None, "Parsed DataFrame set should not be None."
        assert isinstance(res, dict), "Parsed data should be a dictionary of DataFrames."
        assert len(res) > 0, "Parsed DataFrame set should contain at least one DataFrame."
    else:
        pytest.skip("No XML data or document type provided for this resource.")


@pytest.mark.parametrize(
    ("start", "resolution", "expected"),
    [
        ("2024-01-01", "P1Y", ["2024-01-01", "2025-01-01", "2028-01-01"]),
        ("2024-02-29", "P1Y", ["2024-02-29", "2025-02-28", "2028-02-29"]),
        ("2023-03-01", "P2Y", ["2023-03-01", "2025-03-01", "2031-03-01"]),
        ("2024-01-01", "P365D", ["2024-01-01", "2024-12-31", "2027-12-31"]),
    ],
)
def test_yearly_positions_follow_calendar(start: str, resolution: str, expected: list[str]):
    """Compute each position from the original start, even with missing intermediate points."""
    xml = f"""<Document xmlns="urn:test"><TimeSeries>
        <quantity_Measure_Unit.name>MW</quantity_Measure_Unit.name>
        <Period>
            <timeInterval><start>{start}T12:30Z</start><end>2032-01-01T00:00Z</end></timeInterval>
            <resolution>{resolution}</resolution>
            <Point><position>1</position><quantity>10</quantity></Point>
            <Point><position>2</position><quantity>20</quantity></Point>
            <Point><position>5</position><quantity>50</quantity></Point>
        </Period>
    </TimeSeries></Document>""".encode()

    frame = DataParser.parse_to_dataframe(xml, DocumentType.SYSTEM_TOTAL_LOAD)
    assert frame.index.strftime("%Y-%m-%dT%H:%M").tolist() == [f"{day}T12:30" for day in expected]
    assert frame["TOTAL_LOAD"].tolist() == [10, 20, 50]
