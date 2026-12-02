# Compares each table written by the Python side (reports/<name>.csv) with its recomputation in R
# (reports/r_<name>.csv) cell by cell, and writes
#   reports/r_check.csv              one row per table: rows, cells compared, cells that differ
#   reports/r_check_differences.csv  every cell that differs (header only when none does)
# Tolerance: two numbers are equal when |a - b| <= TOLERANCE * max(1, |a|, |b|), TOLERANCE = 1e-9.
# Counts are integers, so any difference of one in a count is a difference. Text cells must be
# identical; an empty cell equals only an empty cell. A row that exists on one side only counts
# every one of its cells as different.
#   Rscript r/compare.R [table ...]      (default: every table with an r_ file)
source(file.path(getwd(), "r", "common.R"))

TOLERANCE <- 1e-9

# name of the table -> columns that identify a row
TABLES <- list(
  backtest_overall = c("sample", "model"),
  backtest_year = c("year", "model"),
  backtest_sector = c("sector", "model"),
  backtest_size = c("size_group", "model"),
  leak = "clock",
  leak_items = c("items", "clock")
)

read_cells <- function(path) {
  read.csv(path, colClasses = "character", na.strings = character(0), check.names = FALSE)
}

same_cell <- function(a, b) {
  if (a == "" || b == "") return(a == b)
  x <- suppressWarnings(as.numeric(a))
  y <- suppressWarnings(as.numeric(b))
  if (is.na(x) || is.na(y)) return(a == b)
  abs(x - y) <= TOLERANCE * max(1, abs(x), abs(y))
}

compare_table <- function(name, keys, folder) {
  py <- read_cells(file.path(folder, paste0(name, ".csv")))
  r <- read_cells(file.path(folder, paste0("r_", name, ".csv")))
  if (!setequal(names(py), names(r))) {
    stop(sprintf("%s: the columns differ: %s against %s", name,
                 paste(names(py), collapse = " "), paste(names(r), collapse = " ")))
  }
  value_columns <- setdiff(names(py), keys)
  key_of <- function(d) do.call(paste, c(d[keys], sep = " | "))
  py$.key <- key_of(py)
  r$.key <- key_of(r)
  stopifnot(!anyDuplicated(py$.key), !anyDuplicated(r$.key))
  all_keys <- sort(union(py$.key, r$.key), method = "radix")
  differences <- list()
  compared <- 0L
  worst_abs <- 0
  worst_rel <- 0
  for (key in all_keys) {
    i <- match(key, py$.key)
    j <- match(key, r$.key)
    for (column in value_columns) {
      a <- if (is.na(i)) NA_character_ else py[[column]][i]
      b <- if (is.na(j)) NA_character_ else r[[column]][j]
      compared <- compared + 1L
      if (is.na(a) || is.na(b)) {
        equal <- FALSE
      } else {
        equal <- same_cell(a, b)
        x <- suppressWarnings(as.numeric(a))
        y <- suppressWarnings(as.numeric(b))
        if (a != "" && b != "" && !is.na(x) && !is.na(y)) {
          worst_abs <- max(worst_abs, abs(x - y))
          worst_rel <- max(worst_rel, abs(x - y) / max(1, abs(x), abs(y)))
        }
      }
      if (!equal) {
        differences[[length(differences) + 1L]] <- data.frame(
          table = name, row = key, column = column,
          python = if (is.na(a)) "(no row)" else a,
          r = if (is.na(b)) "(no row)" else b)
      }
    }
  }
  summary <- data.frame(
    table = name, rows_python = nrow(py), rows_r = nrow(r), cells_compared = compared,
    cells_differ = length(differences), max_abs_difference = worst_abs,
    max_relative_difference = worst_rel, tolerance = as.character(TOLERANCE))
  list(summary = summary, differences = if (length(differences)) do.call(rbind, differences) else NULL)
}

main <- function() {
  folder <- reports_dir()
  wanted <- commandArgs(trailingOnly = TRUE)
  if (!length(wanted)) {
    wanted <- names(TABLES)[file.exists(file.path(folder, paste0("r_", names(TABLES), ".csv")))]
  }
  unknown <- setdiff(wanted, names(TABLES))
  if (length(unknown)) stop("unknown table: ", paste(unknown, collapse = ", "))
  if (!length(wanted)) stop("no r_*.csv file in ", folder, "; run r/backtest.R and r/leak.R first")
  results <- lapply(wanted, function(name) compare_table(name, TABLES[[name]], folder))
  summary <- do.call(rbind, lapply(results, `[[`, "summary"))
  found <- do.call(rbind, lapply(results, `[[`, "differences"))
  if (is.null(found)) {
    found <- data.frame(table = character(), row = character(), column = character(),
                        python = character(), r = character())
  }
  write_table(summary, file.path(folder, "r_check.csv"))
  write.csv(found, file.path(folder, "r_check_differences.csv"), row.names = FALSE, quote = TRUE)
  cat(sprintf("%-18s %6s %6s %9s %7s %12s\n", "table", "rows_py", "rows_r", "cells", "differ",
              "max_rel"))
  for (k in seq_len(nrow(summary))) {
    s <- summary[k, ]
    cat(sprintf("%-18s %6d %6d %9d %7d %12.3g\n", s$table, s$rows_python, s$rows_r,
                s$cells_compared, s$cells_differ, s$max_relative_difference))
  }
  cat(sprintf("cells compared: %d, cells that differ: %d, tolerance %g (relative, floor 1)\n",
              sum(summary$cells_compared), sum(summary$cells_differ), TOLERANCE))
  invisible(sum(summary$cells_differ))
}

if (sys.nframe() == 0L) main()
