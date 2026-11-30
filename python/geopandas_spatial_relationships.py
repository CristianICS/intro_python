"""Spatial relationships.

Concepts: CRS matching, clip, spatial join, buffer, distance,
nearest-neighbour join, maps and export.
"""
from pathlib import Path
import sys

import geopandas as gpd
import matplotlib.pyplot as plt

from geopandas_download_data import load_cities, load_provinces, load_rivers

ROOT = Path(__file__).parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "python" / "outputs"
CRS_UTM30 = "EPSG:25830"

print(f"Variable __name__ from the module: {__name__}")


def main():
    OUT_DIR.mkdir(exist_ok=True)

    # Get required provinces and transform the data to the required format.
    esp_provinces = (
        load_provinces(DATA_DIR)[["name", "region", "geometry"]]
        .rename(columns={"name": "provincia", "region": "ccaa"})
        .cx[-10:5, 35:44]
        .to_crs(CRS_UTM30)
    )
    # breakpoint()

    # Points and lines, reprojected to the SAME CRS of the above data.
    cities = load_cities(DATA_DIR)[["name", "pop_max", "geometry"]]
    cities = cities.to_crs(esp_provinces.crs)

    rivers = load_rivers(DATA_DIR)[["name", "geometry"]]
    rivers = rivers.rename(columns={"name": "rio"}).to_crs(esp_provinces.crs)
    # breakpoint()

    # Clip rivers to the outline of Spain.
    spain_outline = esp_provinces.union_all()
    rivers_es = gpd.clip(rivers, spain_outline)
    # breakpoint()

    # Show the clipped layer before and after.
    fig, axs = plt.subplots(1, 2)
    esp_limits = esp_provinces.dissolve()

    def create_subplot(ax, df, limits):
        """Helper to produce both plots without duplicating code."""
        df.plot(ax=ax)
        limits.boundary.plot(ax=ax, color="black")
        # Hide ticks and axes labels
        ax.set_xticks([])
        ax.set_yticks([])

    create_subplot(axs[0], rivers, esp_limits)
    create_subplot(axs[1], rivers_es, esp_limits)
    # plt.show()
    # sys.exit()

    # Spatial join (point in polygon): province of each city.
    cities = gpd.sjoin(cities, esp_provinces, how="inner", predicate="within")
    cities = cities.drop(columns="index_right")

    summary = (
        cities.groupby("ccaa")
        .agg(n_ciudades=("name", "count"), pob_total=("pop_max", "sum"))
        .sort_values("pob_total", ascending=False)
    )
    print(summary)
    # breakpoint()

    # Buffer: cities within 10 km of the Ebro (metres, UTM)
    ebro = rivers_es[rivers_es["rio"].str.contains("Ebro", na=False)]
    ebro_buffer = ebro.buffer(10_000).union_all()
    cities_ebro = cities[cities.intersects(ebro_buffer)]
    print(cities_ebro[["name", "provincia", "pop_max"]])
    # breakpoint()

    # Distance from every city to Madrid
    madrid = cities.loc[cities["name"] == "Madrid", "geometry"].iloc[0]
    cities["dist_madrid_km"] = (cities.distance(madrid) / 1000).round(1)
    print(cities.sort_values("dist_madrid_km", ascending=False).head())
    # breakpoint()

    # Nearest-neighbour join: closest river to each city.
    cities = gpd.sjoin_nearest(cities, rivers_es, how="left",
                               distance_col="dist_rio_m")
    cities = cities.drop(columns="index_right")
    # Ties can duplicate a city, so keep the first match.
    cities = cities[~cities.index.duplicated(keep="first")]
    print(cities[["name", "rio", "dist_rio_m"]].head(10))
    # breakpoint()

    # Static map showing the closest cities from the Ebro river.
    fig, ax = plt.subplots(figsize=(10, 8))
    # Include province limits as the basemap
    esp_provinces.plot(ax=ax, facecolor="none", edgecolor="grey", linewidth=.5)
    # Transform the Ebro's buffer to the proper object to add it into the map
    buffer_gs = gpd.GeoSeries([ebro_buffer], crs=esp_provinces.crs)
    buffer_gs.plot(ax=ax, color="lightblue", alpha=0.6)
    # Include the rest of the layers
    rivers_es.plot(ax=ax, color="steelblue", linewidth=0.8)
    cities.plot(ax=ax, color="grey", markersize=8)
    cities_ebro.plot(ax=ax, color="red", markersize=25)
    # Modify the appeareance of the plot
    ax.set_title("Cities within 10 km of the Ebro river (red)")
    ax.set_axis_off()
    plt.show()

    # Export the new layers to the DB created in 'geopandas_dissolve.py'.
    out_fp = OUT_DIR / "spain_gis.gpkg"
    rivers_es.to_file(out_fp, layer="rivers")
    cities.to_file(out_fp, layer="cities")
    print(f"\nSaved layers to {out_fp}")


if __name__ == "__main__":
    main()
