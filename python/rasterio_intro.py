"""Raster properties.

Concepts: open a raster, metadata, CRS, geotransform, extent,
resolution, bands, data type, NoData, pixel values and maps.
"""
from pathlib import Path

import matplotlib.pyplot as plt
import rasterio

from rasterio_download_data import load_elevation

ROOT = Path(__file__).parent.parent
DATA_DIR = ROOT / "data"
# Madrid (Puerta del Sol): longitude (x) and latitude (y)
MADRID_XY = (-3.7038, 40.4168)


def main():
    elevation_path = load_elevation(DATA_DIR)

    # Open the file: only the metadata is read, not the pixel values.
    with rasterio.open(elevation_path) as src:
        print(src.profile)
        # breakpoint()

        # Spatial reference: CRS, geotransform, extent and resolution.
        crs = src.crs
        transform = src.transform
        bounds = src.bounds
        res = src.res
        # breakpoint()

        # Size of the matrix, bands, data type and NoData value.
        print(f"Rows: {src.height}, columns: {src.width}, bands: {src.count}")
        print(f"Data type: {src.dtypes[0]}, NoData: {src.nodata}")
        # breakpoint()

        # Read the first band (bands start at 1) as a NumPy array.
        elevation = src.read(1)
        # breakpoint()

        # From coordinates to row/column, and from row/column to coordinates.
        row, col = src.index(*MADRID_XY)
        x_center, y_center = src.xy(row, col)
        print(f"Madrid: row {row}, column {col}, "
              f"elevation {elevation[row, col]} m")
        # breakpoint()

    # The file is closed, but 'elevation' is still available.
    # Left: pixel positions. Right: coordinates computed from the extent.
    fig, axs = plt.subplots(1, 2, figsize=(12, 5))

    axs[0].imshow(elevation, cmap="terrain")
    axs[0].set_title("Matrix: columns (x) and rows (y)")

    extent = (bounds.left, bounds.right, bounds.bottom, bounds.top)
    img = axs[1].imshow(elevation, cmap="terrain", extent=extent)
    axs[1].set_title(f"Georeferenced: longitude and latitude ({crs})")
    fig.colorbar(img, ax=axs[1], label="Elevation (m)", shrink=0.7)

    fig.tight_layout()
    plt.show()


if __name__ == "__main__":
    main()
