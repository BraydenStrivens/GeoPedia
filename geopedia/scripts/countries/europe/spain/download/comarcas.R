# Download Spain's geographic and statistical comarca boundaries.
#
# Uses the mapSpain package to retrieve IGN and INE comarca
# classifications and export them as WGS84 GeoJSON files.
#
# Outputs:
#   data/raw/countries/spain/mapspain/comarcas-ign.geojson
#   data/raw/countries/spain/mapspain/comarcas-ine.geojson
#
# Usage (from project root):
#   Rscript scripts/countries/europe/spain/download/comarcas.R

library(mapSpain)
library(sf)

OUTPUT_DIR <- "data/raw/countries/spain/mapspain"

dir.create(
  OUTPUT_DIR,
  recursive = TRUE,
  showWarnings = FALSE
)

download_comarcas <- function(classification) {
  cat("\nDownloading", classification, "comarcas...\n")

  comarcas <- esp_get_comarca(
    type = classification,
    epsg = 4326,
    moveCAN = FALSE
  )

  output_path <- file.path(
    OUTPUT_DIR,
    paste0(
      "comarcas-",
      tolower(classification),
      ".geojson"
    )
  )

  cat("\nFeature count:", nrow(comarcas), "\n")

  cat("\nProperties:\n")
  print(names(comarcas))

  cat("\nGeometry types:\n")
  print(table(st_geometry_type(comarcas)))

  cat("\nCoordinate reference system:\n")
  print(st_crs(comarcas)$input)

  cat("\nSample properties:\n")
  print(head(st_drop_geometry(comarcas), 5))

  st_write(
    comarcas,
    output_path,
    driver = "GeoJSON",
    delete_dsn = TRUE
  )

  cat("\nSaved:", output_path, "\n")

  cat(
    "File size:",
    round(file.info(output_path)$size / 1000000, 2),
    "MB\n"
  )
}

download_comarcas("INE")

cat("\nDownload complete.\n")