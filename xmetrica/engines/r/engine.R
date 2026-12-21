# Xmetrica R engine.  Usage: Rscript --vanilla engine.R job.json
# Reads the job (analysis, data file, options), computes raw numbers, writes result JSON.
# Copyright (C) 2026 Tihomir Veselinovic - GPL-3.0-or-later

args <- commandArgs(trailingOnly = TRUE)
job <- jsonlite::fromJSON(args[1], simplifyVector = FALSE)

write_out <- function(x) {
  jsonlite::write_json(x, job$output, auto_unbox = TRUE, digits = NA, na = "null", null = "null")
}

num_or_na <- function(x) if (is.null(x) || length(x) == 0 || is.nan(x) || !is.finite(x)) NA else x

# ---------------------------------------------------------------- analyses
analysis_descriptives <- function(data, options, roles) {
  qtype <- if (identical(options$percentile_method, "linear")) 7 else 6
  out <- lapply(unlist(roles$variables), function(v) {
    col <- data[[v]]
    x <- col[!is.na(col)]
    n <- length(x)
    item <- list(name = v, n = n, missing = length(col) - n)
    if (n > 0) {
      m <- mean(x)
      s <- if (n > 1) sd(x) else NA
      d <- x - m
      m2 <- mean(d^2); m3 <- mean(d^3); m4 <- mean(d^4)
      skew <- if (n > 2 && m2 > 0) sqrt(n * (n - 1)) / (n - 2) * (m3 / m2^1.5) else NA
      kurt <- if (n > 3 && m2 > 0) ((n + 1) * (m4 / m2^2 - 3) + 6) * (n - 1) / ((n - 2) * (n - 3)) else NA
      se_skew <- if (n > 2) sqrt(6 * n * (n - 1) / ((n - 2) * (n + 1) * (n + 3))) else NA
      se_kurt <- if (n > 3) 2 * se_skew * sqrt((n^2 - 1) / ((n - 3) * (n + 5))) else NA
      q <- quantile(x, c(0.25, 0.5, 0.75), type = qtype, names = FALSE)
      item <- c(item, list(mean = m, se_mean = s / sqrt(n), median = q[2], sd = s, variance = s^2,
                           min = min(x), max = max(x), range = max(x) - min(x), sum = sum(x),
                           p25 = q[1], p75 = q[3], skewness = num_or_na(skew), se_skewness = se_skew,
                           kurtosis = num_or_na(kurt), se_kurtosis = se_kurt))
    }
    item
  })
  list(variables = out)
}

# ---------------------------------------------------------------- run
result <- tryCatch({
  # the data file is written by Xmetrica: numbers only, missing values as NA
  data <- utils::read.csv(job$data, check.names = FALSE, colClasses = "numeric",
                          na.strings = "NA", encoding = "UTF-8")
  fn <- get(paste0("analysis_", job$analysis))
  raw <- fn(data, job$options, job$roles)
  raw$`_engine` <- list(r_version = R.version.string)
  raw
}, error = function(e) list(error = conditionMessage(e)))
write_out(result)
