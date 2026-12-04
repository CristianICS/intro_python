"""Raster operations: clip, reproject and point extraction.

Concepts: search images in a STAC catalogue, clip a raster with a
polygon, compute the NDVI, reproject to a common grid, save a GeoTIFF
and extract pixel values under points.

Example: monthly NDVI during 2026 inside the Riglos fire perimeter
and in a control area around it (Sentinel-2 L2A, Earth Search).
"""
import json
from pathlib import Path
from urllib.request import urlopen

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject
from shapely.geometry import box, shape

ROOT = Path(__file__).parent.parent
DATA_DIR = ROOT / "data"
NDVI_DIR = DATA_DIR / "ndvi_riglos"
OUT_DIR = ROOT / "python" / "outputs"

STAC_URL = "https://earth-search.aws.element84.com/v1/search"
COLLECTION = "sentinel-2-c1-l2a"
YEAR = 2026
MONTHS = range(1, 12)  # January to November

CRS_UTM30 = "EPSG:25830"
BUFFER = 1500  # width of the control area around the fire (m)
RESOLUTION = 10  # pixel size of the output rasters (m)
SPACING = 250  # distance between sample points (m)


def search_scene(area, month):
    """Least cloudy Sentinel-2 scene of the month covering the area.

    Returns the scene (a dictionary) or None if no scene covers it.
    """
    area_lonlat = area.to_crs("EPSG:4326").iloc[0]
    xmin, ymin, xmax, ymax = area_lonlat.bounds
    # The parameters of the request are written in the URL itself
    url = (
        f"{STAC_URL}?collections={COLLECTION}"
        f"&bbox={xmin},{ymin},{xmax},{ymax}"
        f"&datetime={YEAR}-{month:02d}-01T00:00:00Z/"
        f"{YEAR}-{month + 1:02d}-01T00:00:00Z"
        "&sortby=properties.eo:cloud_cover"  # least cloudy first
        "&limit=50"
    )
    with urlopen(url) as response:
        scenes = json.load(response)["features"]

    for scene in scenes:
        # The scene geometry only includes the pixels with data
        if shape(scene["geometry"]).contains(area_lonlat):
            return scene
    return None


def clip_ndvi(scene, area):
    """Clip the red and near-infrared bands and compute the NDVI."""
    bands = {}
    for name in ["red", "nir"]:
        # The image is read from the web: only the clipped part is downloaded
        with rasterio.open(scene["assets"][name]["href"]) as src:
            # The vector is reprojected to the CRS of the raster
            area_src = area.to_crs(src.crs)
            clipped, clipped_transform = mask(src, area_src, crop=True)
            clipped_crs = src.crs

        # Band 1 of the clip, as decimal numbers
        values = clipped[0].astype("float32")
        values[values == 0] = np.nan  # 0 is the NoData value
        # Digital numbers to reflectance (scale and offset of Sentinel-2)
        bands[name] = values * 0.0001 - 0.1

    ndvi = (bands["nir"] - bands["red"]) / (bands["nir"] + bands["red"])
    return ndvi, clipped_transform, clipped_crs


def reproject_ndvi(ndvi, src_transform, src_crs, area):
    """Reproject the NDVI to a common grid in CRS_UTM30."""
    xmin, ymin, xmax, ymax = area.total_bounds
    dst_transform = from_origin(xmin, ymax, RESOLUTION, RESOLUTION)
    width = int((xmax - xmin) / RESOLUTION)
    height = int((ymax - ymin) / RESOLUTION)

    # Empty matrix (filled with NaN) that receives the new values
    dst_ndvi = np.full((height, width), np.nan, dtype="float32")
    reproject(
        source=ndvi,
        destination=dst_ndvi,
        src_transform=src_transform,
        src_crs=src_crs,
        src_nodata=np.nan,
        dst_transform=dst_transform,
        dst_crs=CRS_UTM30,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    return dst_ndvi, dst_transform


def save_raster(path, values, transform):
    """Save a single-band float32 matrix as GeoTIFF in CRS_UTM30."""
    with rasterio.open(
        path, "w",
        driver="GTiff",
        height=values.shape[0],
        width=values.shape[1],
        count=1,
        dtype="float32",
        crs=CRS_UTM30,
        transform=transform,
        nodata=np.nan,
    ) as dst:
        dst.write(values, 1)


def main():
    NDVI_DIR.mkdir(exist_ok=True)
    OUT_DIR.mkdir(exist_ok=True)

    # Fire perimeter and study area: rectangle around the fire + BUFFER.
    fire = gpd.read_file(DATA_DIR / "fire_perimeter.geojson")
    fire = fire.to_crs(CRS_UTM30)
    fire_shape = fire.union_all()
    xmin, ymin, xmax, ymax = fire.buffer(BUFFER).total_bounds.round(-1)
    area = gpd.GeoSeries([box(xmin, ymin, xmax, ymax)], crs=CRS_UTM30)
    # breakpoint()

    # Monthly NDVI: search, clip, reproject and save (first run only).
    ndvi_paths = {}
    for month in MONTHS:
        ndvi_path = NDVI_DIR / f"ndvi_{YEAR}_{month:02d}.tif"
        if not ndvi_path.exists():
            scene = search_scene(area, month)
            if scene is None:
                print(f"Month {month}: no scene covers the study area")
                continue
            cloud = scene["properties"]["eo:cloud_cover"]
            print(f"Month {month}: {scene['id']} ({cloud:.1f} % clouds)")
            # breakpoint()

            ndvi, ndvi_transform, ndvi_crs = clip_ndvi(scene, area)
            # breakpoint()

            ndvi_utm, utm_transform = reproject_ndvi(
                ndvi, ndvi_transform, ndvi_crs, area
            )
            save_raster(ndvi_path, ndvi_utm, utm_transform)
            # breakpoint()

        ndvi_paths[f"{YEAR}-{month:02d}"] = ndvi_path

    # Regular grid of points, labelled as "fire" or "control".
    xs = []
    ys = []
    for x in range(int(xmin) + SPACING // 2, int(xmax), SPACING):
        for y in range(int(ymin) + SPACING // 2, int(ymax), SPACING):
            xs.append(x)
            ys.append(y)
    points = gpd.GeoDataFrame(
        geometry=gpd.points_from_xy(xs, ys), crs=CRS_UTM30
    )
    points["zone"] = "control"
    points.loc[points.within(fire_shape), "zone"] = "fire"
    print(points["zone"].value_counts())
    # breakpoint()

    # Point extraction: NDVI of each month under every point.
    coords = list(zip(points.geometry.x, points.geometry.y))
    for date, ndvi_path in ndvi_paths.items():
        with rasterio.open(ndvi_path) as src:
            points[date] = [value[0] for value in src.sample(coords)]
    # breakpoint()

    # NDVI series: mean of each month in each zone.
    series = points.groupby("zone")[list(ndvi_paths)].mean()
    # breakpoint()

    # Maps of the first and last month, and NDVI series.
    fig, axs = plt.subplots(1, 3, figsize=(16, 5))
    dates = list(ndvi_paths)
    for ax, date in zip(axs[:2], [dates[0], dates[-1]]):
        with rasterio.open(ndvi_paths[date]) as src:
            ndvi = src.read(1)
            bounds = src.bounds
        extent = (bounds.left, bounds.right, bounds.bottom, bounds.top)
        img = ax.imshow(ndvi, cmap="RdYlGn", vmin=-0.2, vmax=0.8,
                        extent=extent)
        fire.boundary.plot(ax=ax, color="black", linewidth=1)
        ax.set_title(f"NDVI {date}")
        ax.set_axis_off()
    fig.colorbar(img, ax=axs[:2], label="NDVI", shrink=0.7)

    points[points["zone"] == "fire"].plot(ax=axs[0], color="red",
                                          markersize=2)
    points[points["zone"] == "control"].plot(ax=axs[0], color="blue",
                                             markersize=2)

    # Transpose (.T): months as rows, so each zone becomes a line
    series.T.plot(ax=axs[2], marker="o", color=["blue", "red"])
    axs[2].set_xlabel("Month")
    axs[2].set_ylabel("Mean NDVI")
    axs[2].set_title("NDVI series")
    plt.show()

    # Export the points and their NDVI values.
    out_fp = OUT_DIR / "ndvi_riglos.gpkg"
    points.to_file(out_fp, layer="points")
    print(f"\nSaved points to {out_fp}")


if __name__ == "__main__":
    main()
