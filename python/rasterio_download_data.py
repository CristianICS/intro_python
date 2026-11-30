"""Download and cache the IGN elevation model for Spain.

The IGN Web Coverage Service (WCS) returns a GeoTIFF already clipped
to the bounding box of Spain. A copy is stored, so later runs work
offline.
"""
from pathlib import Path
from urllib.request import urlretrieve

WCS_URL = "https://servicios.idee.es/wcs-inspire/mdt"
SPAIN_BBOX = (-19.0, 27.0, 5.0, 44.5)  # lon/lat, includes the Canaries


def _download_elevation(download_path):
    """Request the elevation over SPAIN_BBOX and save it as GeoTIFF."""
    xmin, ymin, xmax, ymax = SPAIN_BBOX
    # The parameters of the request are written in the URL itself
    url = (
        f"{WCS_URL}?service=WCS&version=2.0.1&request=GetCoverage"
        "&coverageId=Elevacion4326_1000"  # EPSG:4326, ~1 km pixels
        "&format=image/tiff"
        f"&subset=Long({xmin},{xmax})&subset=Lat({ymin},{ymax})"
    )
    # The answer is already a GeoTIFF file: it is saved as it arrives
    urlretrieve(url, download_path)


def load_elevation(download_folder):
    """IGN digital elevation model of Spain (m), EPSG:4326.

    Returns the path of the cached GeoTIFF, to open it with rasterio.
    """
    download_folder = Path(download_folder)
    download_path = download_folder / "elevacion.tif"
    if not download_path.exists():
        print("Downloading 'elevacion' (first run only)...")
        download_folder.mkdir(parents=True, exist_ok=True)
        _download_elevation(download_path)

    return download_path
