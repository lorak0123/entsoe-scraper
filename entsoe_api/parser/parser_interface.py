"""Module defining the ParserInterface for parsing XML data into pandas DataFrames."""

from abc import ABC, abstractmethod
from calendar import monthrange
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from defusedxml import ElementTree

from entsoe_api.utils import LOGGER


@dataclass
class TimeSeriesData:
    """Data class to hold information about a time series."""

    name: str
    metadata: dict
    data: list[tuple[datetime, float]]


class ParserInterface(ABC):
    """Abstract base class for parsers that convert XML data into pandas DataFrames."""

    POINT_VALUE_TAG = "quantity"

    @classmethod
    @abstractmethod
    def _get_time_series_name(cls, time_series_element, namespace) -> str:
        """Extract the name of the time series from the XML element."""
        ...

    @classmethod
    @abstractmethod
    def _parse_metadata(cls, time_series_element, namespace) -> dict:
        """Extract metadata from the time series XML element."""
        ...

    @classmethod
    def _get_namespace(cls, xml_data: bytes) -> dict:
        """Extract the XML namespace from the data.

        Args:
            xml_data (bytes): The raw XML data.

        Returns:
            dict: Namespace for the XML parsing.

        """
        namespace = {"ns": xml_data.decode("utf-8").split('xmlns="')[1].split('"')[0]}
        return namespace

    @classmethod
    def _get_resolution_interval(cls, period_element, namespace, start: datetime) -> Callable[[int], datetime]:
        """Return a timestamp function for zero-based offsets from the period start."""
        resolution = period_element.find("ns:resolution", namespace).text
        if resolution.startswith("P") and resolution.endswith("Y"):
            years = int(resolution[1:-1])

            def anniversary(offset: int) -> datetime:
                # Anchor to the original day so a clamped Feb 28 returns to Feb 29 in leap years.
                year = start.year + years * offset
                day = min(start.day, monthrange(year, start.month)[1])
                return start.replace(year=year, day=day)

            return anniversary

        if resolution.startswith("PT") and resolution.endswith("H"):
            interval = timedelta(hours=int(resolution[2:-1]))
        elif resolution.startswith("PT") and resolution.endswith("M"):
            interval = timedelta(minutes=int(resolution[2:-1]))
        elif resolution.startswith("P") and resolution.endswith("D"):
            interval = timedelta(days=int(resolution[1:-1]))
        elif resolution.startswith("P") and resolution.endswith("W"):
            interval = timedelta(weeks=int(resolution[1:-1]))
        else:
            raise ValueError(f"Unsupported resolution format: {resolution}")

        return lambda offset: start + interval * offset

    @classmethod
    def parse(cls, xml_data: bytes) -> list[TimeSeriesData]:
        """Parse the XML data and extract time series information.

        Args:
            xml_data: The raw XML data to be parsed.

        Returns: A list of TimeSeriesData objects containing the name, metadata,
            and data points for each time series found in the XML.

        """
        result = []

        namespace = cls._get_namespace(xml_data)
        root = ElementTree.fromstring(xml_data)

        time_series_elements = root.findall(".//ns:TimeSeries", namespace)

        for time_series in time_series_elements:
            tmp = TimeSeriesData(
                name=cls._get_time_series_name(time_series, namespace),
                metadata=cls._parse_metadata(time_series, namespace),
                data=[],
            )
            for period in time_series.findall(".//ns:Period", namespace):
                tmp.data.extend(cls._parse_single_period(period, namespace))

            result.append(tmp)

        return result

    @classmethod
    def _parse_single_period(cls, period_element, namespace) -> list:
        """Parse a single Period element and return a list of data rows."""
        data_rows = []

        start_date = datetime.strptime(
            period_element.find("ns:timeInterval/ns:start", namespace).text, "%Y-%m-%dT%H:%MZ"
        )
        end_date = datetime.strptime(period_element.find("ns:timeInterval/ns:end", namespace).text, "%Y-%m-%dT%H:%MZ")

        timestamp = cls._get_resolution_interval(period_element, namespace, start_date)

        for point in period_element.findall("ns:Point", namespace):
            position = int(point.find("ns:position", namespace).text)
            quantity = float(point.find(f"ns:{cls.POINT_VALUE_TAG}", namespace).text)

            data_rows.append(
                (
                    timestamp(position - 1),
                    quantity,
                )
            )

        if data_rows[-1][0] >= end_date:
            LOGGER.warning(
                f"Data point timestamp {data_rows[-1][0]} exceeds the end date {end_date}."
                "\nThis may indicate an issue with the data or the resolution interval."
            )

        return data_rows
