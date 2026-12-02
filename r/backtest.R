# Recomputes the back-test summary tables of reports/ from reports/backtest_forecasts.csv,
# written again in R from the definitions of SPEC 24 and 25
# (scaled error, MASE, relative error, win rate, coverage, tables by year, sector and size).
# Writes reports/r_backtest_{overall,year,sector,size}.csv.
#   Rscript r/backtest.R
source(file.path(getwd(), "r", "common.R"))

MODELS <- c("last_year", "growth", "foster", "ridge", "trees")
BASELINE <- "last_year"
MIN_GROUP <- 30L

read_forecasts <- function(path) {
  classes <- c(origin = "character", cik = "integer", model = "character", sector = "character",
               size_group = "character", forecast = "numeric", lo80 = "numeric",
               hi80 = "numeric", width = "numeric", scale = "numeric", last_year = "numeric",
               actual = "numeric", fallbacks = "character")
  header <- names(read.csv(path, nrows = 1, check.names = FALSE))
  classes <- classes[names(classes) %in% header]
  d <- read.csv(path, colClasses = c(classes, setNames(rep("character", length(header) -
                                       length(classes)), setdiff(header, names(classes)))),
                na.strings = "", check.names = FALSE)[, header]
  d$year <- substr(d$origin, 1, 4)
  d
}

# Rows where all five models have a forecast and the outcome exists, with their errors.
common_sample <- function(records) {
  labelled <- records[!is.na(records$actual), ]
  key <- paste(labelled$origin, labelled$cik)
  complete <- tapply(labelled$model, key, function(m) setequal(m, MODELS))
  sample <- labelled[key %in% names(complete)[complete], ]
  sample$q <- abs(sample$actual - sample$forecast) / sample$scale
  sample$covered <- ifelse(is.na(sample$lo80), NA,
                           sample$lo80 <= sample$actual & sample$actual <= sample$hi80)
  sample[order(sample$origin, sample$cik), ]
}

metrics <- function(rows, base) {
  q <- rows$q
  positive <- rows$last_year > 0
  relative <- 100 * abs(rows$actual - rows$forecast)[positive] / rows$last_year[positive]
  inside <- !is.na(rows$covered)
  top <- max(1L, length(q) %/% 100L)
  win <- NA_real_
  if (rows$model[1] != BASELINE) {
    win <- mean(ifelse(q < base$q, 1, ifelse(q == base$q, 0.5, 0)))
  }
  data.frame(
    rows = length(q),
    companies = length(unique(rows$cik)),
    mase = mean(q),
    median_scaled_error = median(q),
    median_relative_error = if (length(relative)) median(relative) else NA_real_,
    relative_error_rows = length(relative),
    win_rate = win,
    intervals = sum(inside),
    coverage = if (any(inside)) mean(rows$covered[inside]) else NA_real_,
    mean_width = if (any(inside)) mean(rows$width[inside]) else NA_real_,
    fallback_rows = sum(!is.na(rows$fallbacks) & nzchar(rows$fallbacks)),
    worst_percent_share = sum(sort(q, decreasing = TRUE)[seq_len(top)]) / sum(q)
  )
}

overall_table <- function(sample) {
  parts <- list(all = sample, without_2020 = sample[sample$year != "2020", ])
  lines <- list()
  for (name in names(parts)) {
    part <- parts[[name]]
    base <- part[part$model == BASELINE, ]
    for (model in MODELS) {
      rows <- part[part$model == model, ]
      if (nrow(rows)) lines[[length(lines) + 1L]] <- cbind(sample = name, model = model,
                                                          metrics(rows, base))
    }
  }
  do.call(rbind, lines)
}

grouped_table <- function(sample, by) {
  lines <- list()
  values <- sort(unique(sample[[by]]), method = "radix")
  for (value in values) {
    for (model in MODELS) {
      rows <- sample[sample[[by]] == value & sample$model == model, ]
      if (!nrow(rows)) next
      inside <- !is.na(rows$covered)
      enough <- nrow(rows) >= MIN_GROUP
      scored <- sum(inside) >= MIN_GROUP
      line <- data.frame(
        value, model,
        rows = nrow(rows),
        companies = length(unique(rows$cik)),
        mase = if (enough) mean(rows$q) else NA_real_,
        median_scaled_error = if (enough) median(rows$q) else NA_real_,
        intervals = sum(inside),
        coverage = if (scored) mean(rows$covered[inside]) else NA_real_,
        mean_width = if (scored) mean(rows$width[!is.na(rows$width)]) else NA_real_
      )
      names(line)[1] <- by
      lines[[length(lines) + 1L]] <- line
    }
  }
  do.call(rbind, lines)
}

main <- function() {
  folder <- reports_dir()
  records <- read_forecasts(file.path(folder, "backtest_forecasts.csv"))
  sample <- common_sample(records)
  write_table(overall_table(sample), file.path(folder, "r_backtest_overall.csv"))
  write_table(grouped_table(sample, "year"), file.path(folder, "r_backtest_year.csv"))
  write_table(grouped_table(sample, "sector"), file.path(folder, "r_backtest_sector.csv"))
  write_table(grouped_table(sample, "size_group"), file.path(folder, "r_backtest_size.csv"))
  cat(sprintf("%d forecast rows, %d in the common sample\n", nrow(records), nrow(sample)))
}

if (sys.nframe() == 0L) main()
