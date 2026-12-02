# Recomputes the leak table (reports/leak.csv, reports/leak_items.csv) from the stored versions of
# every number: the versions of core.fact_version, the filing dates of core.filing_clock and the
# clocks of ref.item are read from the store (PostgreSQL on port 5433) and everything after that is
# R: which fact each shortcut shows on each month end, and how it differs from what had been filed.
# Writes reports/r_leak.csv, reports/r_leak_items.csv and reports/r_leak_inputs.csv.
#   Rscript r/leak.R [--d0 2012-01-31] [--d1 2026-09-30] [--with-api]
#
# Scope. The committed table was measured on the quarterly files alone, before the API filings
# were loaded (README), so only filings of batches with source 'fsds' are read here. With
# --with-api the filings of the API loader are read too and the files are named r_leak_with_api*;
# that table has no committed counterpart and is not compared.
suppressPackageStartupMessages({
  library(DBI)
  library(data.table)
})
source(file.path(getwd(), "r", "common.R"))
setDTthreads(1L)

CLOCKS <- c("period_end", "plus_45_90", "latest_value", "both")
GROUPS <- list(
  income = c("revenue", "cost_of_revenue", "operating_income", "net_income"),
  cash_flow = c("operating_cash_flow", "capex"),
  balance_sheet = c("total_assets", "liabilities_and_equity", "stockholders_equity", "cash",
                    "receivables", "inventory")
)

connect <- function() {
  dbConnect(RPostgres::Postgres(), host = Sys.getenv("ASFILED_PGHOST", "/tmp"),
            port = as.integer(Sys.getenv("ASFILED_PGPORT", "5433")),
            dbname = "asfiled", user = "asfiled")
}

# ---- reading the store ---------------------------------------------------------------------

read_store <- function(con, sources) {
  ciks <- dbGetQuery(con, "select distinct cik from report.cohort_member order by cik")$cik
  list_text <- paste0("{", paste(ciks, collapse = ","), "}")
  filings <- as.data.table(dbGetQuery(con, "
    select c.filing_id, c.cik, c.form, c.period, c.known_date
      from core.filing_clock c
      join raw.filing f on f.filing_id = c.filing_id
      join raw.batch b on b.batch_id = f.batch_id
     where b.source = any($2::text[]) and c.cik = any($1::int[])", list(list_text, sources)))
  versions <- as.data.table(dbGetQuery(con, "
    select v.cik, v.item, v.ddate, v.qtrs::int as qtrs, v.value::float8 as value, v.filing_id,
           v.known_date, v.accepted, v.adsh
      from core.fact_version v
      join raw.filing f on f.filing_id = v.filing_id
      join raw.batch b on b.batch_id = f.batch_id
     where b.source = any($2::text[]) and v.cik = any($1::int[])", list(list_text, sources)))
  items <- as.data.table(dbGetQuery(con, "select item, clock from ref.item"))
  # A double holds 15 significant digits for sure: how many stored values need more?
  risky <- dbGetQuery(con, "
    select count(*)::int as n
      from core.fact_version v
      join raw.filing f on f.filing_id = v.filing_id
      join raw.batch b on b.batch_id = f.batch_id
     where b.source = any($2::text[]) and v.cik = any($1::int[])
       and (abs(v.value) >= 1e15 or (abs(v.value) >= 1e11 and v.value <> trunc(v.value)))",
                      list(list_text, sources))$n
  list(ciks = ciks, filings = filings, versions = versions, items = items, risky = risky)
}

# ---- leak facts: one row per (company, item, period) ---------------------------------------

leak_facts <- function(filings, versions, items) {
  v <- copy(versions)
  v[, `:=`(ddate = as.integer(as.Date(ddate)), known_date = as.integer(as.Date(known_date)),
           accepted = as.numeric(accepted))]
  setorder(v, cik, item, ddate, qtrs, known_date, accepted, adsh)
  key <- c("cik", "item", "ddate", "qtrs")
  v[, changed := is.na(shift(value)) | value != shift(value), by = key]
  per_key <- v[, .(first_value = value[1L], first_known = known_date[1L], last_value = value[.N],
                   last_since = max(known_date[changed])), by = key]

  f <- filings[, .(filing_id, form, period = as.integer(as.Date(period)))]
  p <- merge(v[, .(cik, item, ddate, qtrs, filing_id, known_date, accepted, adsh)], f,
             by.x = c("filing_id", "ddate"), by.y = c("filing_id", "period"))
  p <- merge(p, items, by = "item")
  p[, is_annual := startsWith(form, "10-K")]
  p[, longest := max(qtrs), by = .(filing_id, item)]
  p[, target := fcase(clock == "I", 0L,
                      clock == "Q" & is_annual, 4L,
                      clock == "Q", 1L,
                      clock == "Y" & longest > 0L, longest)]
  p <- p[!is.na(target) & qtrs == target]
  setorder(p, cik, item, ddate, known_date, accepted, adsh)
  p <- p[, .SD[1L], by = .(cik, item, ddate), .SDcols = c("qtrs", "is_annual")]
  merge(p, per_key, by = key)
}

# ---- days early, by shortcut ---------------------------------------------------------------

fact_lines <- function(facts) {
  by_period <- facts$first_known - facts$ddate
  by_deadline <- by_period - ifelse(facts$is_annual, 90L, 45L)
  changed <- ifelse(facts$last_value != facts$first_value, facts$last_since - facts$first_known,
                    NA_integer_)
  days <- list(period_end = ifelse(by_period > 0, by_period, NA),
               plus_45_90 = ifelse(by_deadline > 0, by_deadline, NA),
               latest_value = changed,
               both = ifelse(by_period > 0, by_period, NA))
  rbindlist(lapply(CLOCKS, function(clock) {
    d <- days[[clock]][!is.na(days[[clock]])]
    q <- if (length(d)) quantile(d, c(0.5, 0.9), type = 7, names = FALSE) else c(NA_real_, NA_real_)
    data.table(clock = clock, facts = nrow(facts), early_facts = length(d),
               median_days_early = q[1L], p90_days_early = q[2L])
  }))
}

# ---- the month-end grid --------------------------------------------------------------------

month_index <- function(days) {
  d <- as.IDate(days, origin = "1970-01-01")
  year(d) * 12L + month(d) - 1L
}

rev_next_min <- function(x) {
  # for each position the minimum of the values after it (NA at the last position)
  n <- length(x)
  if (n == 0L) return(integer())
  after <- rev(cummin(rev(x)))
  c(after[-1L], NA_integer_)
}

leak_cells <- function(facts, filings, versions, d0, d1) {
  d0 <- as.integer(d0)
  d1 <- as.integer(d1)
  f <- copy(facts)
  f[, deadline := ddate + ifelse(is_annual, 90L, 45L)]
  setorder(f, cik, item, ddate)
  long <- rbindlist(list(
    f[, .(cik, item, ddate, qtrs, first_value, last_value, rule = "known", visible = first_known)],
    f[, .(cik, item, ddate, qtrs, first_value, last_value, rule = "period", visible = ddate)],
    f[, .(cik, item, ddate, qtrs, first_value, last_value, rule = "deadline", visible = deadline)]))
  setorder(long, cik, item, rule, ddate)
  long[, replaced := rev_next_min(visible), by = .(cik, item, rule)]

  spans <- filings[, .(first_day = min(as.integer(as.Date(known_date))),
                       last_day = max(as.integer(as.Date(known_date))) + 92L), by = cik]
  long <- merge(long, spans, by = "cik")
  long[, start := pmax(visible, first_day, d0)]
  long[, stop := pmin(replaced - 1L, last_day, d1, na.rm = TRUE)]
  long[, first_m := month_index(start)]
  # the last month end that is not after `stop`
  stop_date <- as.IDate(long$stop, origin = "1970-01-01")
  long[, last_m := month_index(stop) - ifelse(mday(stop_date + 1L) == 1L, 0L, 1L)]
  long[, n := last_m - first_m + 1L]
  if (d0 > d1) long[, n := 0L]
  long <- long[n > 0L]

  m0 <- min(long$first_m)
  m1 <- max(long$last_m)
  month_end <- vapply(m0:m1, function(m) {
    first_of_next <- as.Date(sprintf("%04d-%02d-01", (m + 1L) %/% 12L, (m + 1L) %% 12L + 1L))
    as.integer(first_of_next - 1L)
  }, 0L)
  rows <- long[rep(seq_len(.N), n)]
  rows[, t := month_end[first_m + sequence(long$n) - 1L - m0 + 1L]]

  v <- versions[, .(cik, item, ddate = as.integer(as.Date(ddate)), qtrs,
                    known_date = as.integer(as.Date(known_date)), value,
                    accepted = as.numeric(accepted), adsh)]
  setorder(v, cik, item, ddate, qtrs, known_date, accepted, adsh)
  v[, order_in_day := seq_len(.N), by = .(cik, item, ddate, qtrs, known_date)]
  latest <- v[, .SD[.N], by = .(cik, item, ddate, qtrs, known_date), .SDcols = "value"]
  setkey(latest, cik, item, ddate, qtrs, known_date)
  rows[, now := latest[rows, value, on = .(cik, item, ddate, qtrs, known_date = t),
                       roll = TRUE, mult = "last"]]
  rows[, value := fifelse(is.na(now), first_value, now)]

  one <- function(r) {
    rows[rule == r, .(ddate = max(ddate), value = max(value), last = max(last_value)),
         by = .(cik, item, t)]
  }
  k <- one("known"); setnames(k, c("ddate", "value", "last"), c("known_ddate", "known_value", "known_last"))
  p <- one("period"); setnames(p, c("ddate", "value", "last"), c("period_ddate", "period_value", "period_last"))
  d <- one("deadline"); setnames(d, c("ddate", "value", "last"), c("deadline_ddate", "deadline_value", "deadline_last"))
  grid <- merge(merge(k, p, by = c("cik", "item", "t"), all = TRUE), d,
                by = c("cik", "item", "t"), all = TRUE)

  distinct <- function(a, b) (is.na(a) != is.na(b)) | (!is.na(a) & !is.na(b) & a != b)
  shortcuts <- list(
    period_end = c("period_ddate", "period_value"),
    plus_45_90 = c("deadline_ddate", "deadline_value"),
    latest_value = c("known_ddate", "known_last"),
    both = c("period_ddate", "period_last"))
  rbindlist(lapply(CLOCKS, function(clock) {
    cd <- grid[[shortcuts[[clock]][1L]]]
    cv <- grid[[shortcuts[[clock]][2L]]]
    kd <- grid$known_ddate
    kv <- grid$known_value
    use <- !is.na(kd) | !is.na(cd)
    data.table(
      clock = clock,
      cells = sum(use),
      differ = sum(use & (distinct(cd, kd) | distinct(cv, kv))),
      early_period = sum(use & (is.na(kd) | (!is.na(cd) & cd > kd))),
      late_period = sum(use & (is.na(cd) | (!is.na(kd) & cd < kd))),
      other_value = sum(use & !is.na(cd) & !is.na(kd) & cd == kd & !is.na(cv) & !is.na(kv) &
                          cv != kv))
  }))
}

# ---- main ----------------------------------------------------------------------------------

arguments <- function() {
  args <- commandArgs(trailingOnly = TRUE)
  value <- function(flag, default) {
    at <- match(flag, args)
    if (is.na(at)) default else args[at + 1L]
  }
  list(d0 = as.Date(value("--d0", "2012-01-31")), d1 = as.Date(value("--d1", "2026-09-30")),
       with_api = "--with-api" %in% args)
}

main <- function() {
  a <- arguments()
  folder <- reports_dir()
  con <- connect()
  on.exit(dbDisconnect(con))
  sources <- if (a$with_api) "{fsds,companyfacts}" else "{fsds}"
  store <- read_store(con, sources)
  stem <- if (a$with_api) "r_leak_with_api" else "r_leak"
  facts <- leak_facts(store$filings, store$versions, store$items)
  cells <- leak_cells(facts, store$filings, store$versions, a$d0, a$d1)
  lines <- fact_lines(facts)
  main_table <- merge(cells, lines, by = "clock")
  main_table <- main_table[match(CLOCKS, clock), .(clock, cells, differ, early_period, late_period,
                                                  other_value, facts, early_facts,
                                                  median_days_early, p90_days_early)]
  groups <- rbindlist(lapply(names(GROUPS), function(g) {
    part <- fact_lines(facts[item %in% GROUPS[[g]]])
    part[, .(items = g, clock, facts, early_facts, median_days_early, p90_days_early)]
  }))
  write_table(main_table, file.path(folder, paste0(stem, ".csv")))
  write_table(groups, file.path(folder, paste0(stem, "_items.csv")))
  inputs <- data.frame(
    what = c("companies", "filings read", "versions read", "leak facts", "d0", "d1",
             "values needing more than 15 digits"),
    value = c(length(store$ciks), nrow(store$filings), nrow(store$versions), nrow(facts),
              format(a$d0), format(a$d1), store$risky))
  write.csv(inputs, file.path(folder, paste0(stem, "_inputs.csv")), row.names = FALSE, quote = FALSE)
  print(main_table)
}

if (sys.nframe() == 0L) main()
