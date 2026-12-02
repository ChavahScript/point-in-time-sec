# Shared helpers of the R reproduction. Every script is run from the project folder:
#   R_LIBS_USER="$PWD/r/library" Rscript r/<script>.R
# The tables written here go to reports/ with the prefix r_ and are compared by r/compare.R.

project_root <- function() {
  root <- normalizePath(getwd(), mustWork = TRUE)
  if (!file.exists(file.path(root, "pyproject.toml")) || !dir.exists(file.path(root, "reports"))) {
    stop("run this script from the project folder (the one with pyproject.toml and reports/)")
  }
  root
}

# Reports folder; REPORTS_DIR lets a test point the scripts at a copy.
reports_dir <- function() {
  dir <- Sys.getenv("REPORTS_DIR")
  if (nzchar(dir)) dir else file.path(project_root(), "reports")
}

# Writes a table with 17 significant digits for doubles, so that a double survives the file;
# missing values are empty cells, like the tables written by the Python side.
write_table <- function(x, path) {
  out <- as.data.frame(lapply(x, function(column) {
    if (is.double(column)) {
      text <- sprintf("%.17g", column)
      text[is.na(column)] <- ""
      text
    } else {
      column
    }
  }), stringsAsFactors = FALSE)
  write.csv(out, path, row.names = FALSE, na = "", quote = FALSE)
  invisible(path)
}
