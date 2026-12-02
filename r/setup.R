# Installs the R packages of this folder into r/library (git-ignored) and writes their versions
# to r/versions.txt. Run from the project folder:
#   PKG_CONFIG_PATH="$(brew --prefix postgresql@16)/lib/pkgconfig" \
#   R_LIBS_USER="$PWD/r/library" Rscript r/setup.R
# Needs R (brew install r). DBI and RPostgres are for the store (port 5433), data.table for the
# month-end grid of the leak table. Packages are built from source (Homebrew R has no CRAN binaries); RPostgres finds libpq
# through PKG_CONFIG_PATH.
library_path <- Sys.getenv("R_LIBS_USER")
if (!nzchar(library_path)) {
  stop("R_LIBS_USER is not set; run: R_LIBS_USER=\"$PWD/r/library\" Rscript r/setup.R")
}
dir.create(library_path, recursive = TRUE, showWarnings = FALSE)
wanted <- c("DBI", "RPostgres", "data.table")
missing <- setdiff(wanted, rownames(installed.packages(lib.loc = library_path)))
if (length(missing) > 0) {
  install.packages(missing, lib = library_path, type = "source",
                   repos = c(CRAN = "https://cloud.r-project.org"))
}
versions <- vapply(wanted, function(p) as.character(packageVersion(p, lib.loc = library_path)), "")
lines <- c(R.version.string, paste(names(versions), versions))
writeLines(lines, file.path("r", "versions.txt"))
cat(lines, sep = "\n")
