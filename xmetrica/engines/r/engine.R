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

# ---------------------------------------------------------------- t-tests
shapiro_or_na <- function(x) {
  if (length(x) >= 3 && length(x) <= 5000 && diff(range(x)) > 0) {
    r <- stats::shapiro.test(x); list(w = unname(r$statistic), p = r$p.value)
  } else list(w = NA, p = NA)
}

t_p_ci <- function(t, df, est, se, alt, level) {
  if (identical(alt, "two-sided")) {
    q <- qt(1 - (1 - level) / 2, df)
    return(list(p = 2 * pt(-abs(t), df), low = est - q * se, high = est + q * se))
  }
  q <- qt(level, df)
  if (identical(alt, "greater")) return(list(p = pt(t, df, lower.tail = FALSE), low = est - q * se, high = NA))
  list(p = pt(t, df), low = NA, high = est + q * se)
}

# Noncentral t distribution function. R's pt() is accurate for |ncp| <= 37.62 only; beyond that
# the probability is integrated directly: P(T <= t) = E[ pnorm(t * sqrt(V / df) - ncp) ], V ~ chi2(df).
pt_nc <- function(t, df, ncp) {
  if (abs(ncp) <= 37.62) return(pt(t, df, ncp))
  f <- function(v) pnorm(t * sqrt(v / df) - ncp) * dchisq(v, df)
  m <- df; s <- sqrt(2 * df)
  integrate(f, max(0, m - 40 * s), m + 40 * s, rel.tol = 1e-13, abs.tol = 0, subdivisions = 2000L)$value
}

d_ci <- function(t, df, k, level) {
  a <- (1 - level) / 2
  ncp <- function(p) {
    lo <- t - 10; hi <- t + 10
    while (pt_nc(t, df, lo) < p) lo <- lo - 10
    while (pt_nc(t, df, hi) > p) hi <- hi + 10
    uniroot(function(nc) pt_nc(t, df, nc) - p, c(lo, hi), tol = 1e-14, maxiter = 1000)$root
  }
  j <- exp(lgamma(df / 2) - log(sqrt(df / 2)) - lgamma((df - 1) / 2))
  d <- t * k; lo <- ncp(1 - a) * k; hi <- ncp(a) * k
  list(d = d, d_ci_low = lo, d_ci_high = hi, g = d * j, g_ci_low = lo * j, g_ci_high = hi * j)
}

opt_alt <- function(o) if (is.null(o$alternative)) "two-sided" else o$alternative
opt_level <- function(o) if (is.null(o$ci_level)) 0.95 else as.numeric(o$ci_level)

analysis_ttest_one <- function(data, options, roles) {
  mu <- if (is.null(options$test_value)) 0 else as.numeric(options$test_value)
  alt <- opt_alt(options); level <- opt_level(options)
  tests <- lapply(unlist(roles$variables), function(v) {
    col <- data[[v]]; x <- col[!is.na(col)]; n <- length(x)
    item <- list(name = v, n = n, missing = length(col) - n, test_value = mu)
    if (n >= 1) item$mean <- mean(x)
    if (n >= 2) {
      s <- sd(x); se <- s / sqrt(n)
      sw <- shapiro_or_na(x)
      item <- c(item, list(sd = s, se = se, mean_diff = mean(x) - mu, shapiro_w = sw$w, shapiro_p = sw$p))
      if (s > 0) {
        t <- (mean(x) - mu) / se; r <- t_p_ci(t, n - 1, mean(x) - mu, se, alt, level)
        item <- c(item, list(t = t, df = n - 1, p = r$p, ci_low = r$low, ci_high = r$high),
                  d_ci(t, n - 1, sqrt(1 / n), level))
      }
    }
    item
  })
  list(tests = tests)
}

levene2 <- function(x1, x2) {
  z1 <- abs(x1 - mean(x1)); z2 <- abs(x2 - mean(x2)); n1 <- length(z1); n2 <- length(z2)
  zall <- c(z1, z2)
  between <- n1 * (mean(z1) - mean(zall))^2 + n2 * (mean(z2) - mean(zall))^2
  within <- sum((z1 - mean(z1))^2) + sum((z2 - mean(z2))^2)
  df2 <- n1 + n2 - 2
  if (within <= 0) return(list(f = NA, df1 = 1, df2 = df2, p = NA))
  f <- between / (within / df2)
  list(f = f, df1 = 1, df2 = df2, p = pf(f, 1, df2, lower.tail = FALSE))
}

analysis_ttest_independent <- function(data, options, roles) {
  alt <- opt_alt(options); level <- opt_level(options)
  g <- data[[unlist(roles$group)[1]]]
  tests <- lapply(unlist(roles$outcomes), function(v) {
    y <- data[[v]]; ok <- !is.na(y) & !is.na(g)
    x1 <- y[ok & g == 1]; x2 <- y[ok & g == 2]; n1 <- length(x1); n2 <- length(x2)
    groups <- lapply(list(x1, x2), function(x) {
      gr <- list(n = length(x))
      if (length(x) >= 1) gr$mean <- mean(x)
      if (length(x) > 1) {
        sw <- shapiro_or_na(x)
        gr <- c(gr, list(sd = sd(x), se = sd(x) / sqrt(length(x)), shapiro_w = sw$w, shapiro_p = sw$p))
      }
      gr
    })
    item <- list(name = v, groups = groups, missing = sum(g %in% c(1, 2) & is.na(y)))
    if (n1 > 1 && n2 > 1) {
      m1 <- mean(x1); m2 <- mean(x2); v1 <- var(x1); v2 <- var(x2); diff <- m1 - m2
      se_w <- sqrt(v1 / n1 + v2 / n2)
      sp2 <- ((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2)
      se_s <- sqrt(sp2 * (1 / n1 + 1 / n2))
      if (se_w > 0) {
        df_w <- (v1 / n1 + v2 / n2)^2 / ((v1 / n1)^2 / (n1 - 1) + (v2 / n2)^2 / (n2 - 1))
        t_w <- diff / se_w; r <- t_p_ci(t_w, df_w, diff, se_w, alt, level)
        item$welch <- list(t = t_w, df = df_w, p = r$p, mean_diff = diff, se_diff = se_w,
                           ci_low = r$low, ci_high = r$high)
      }
      if (se_s > 0) {
        df_s <- n1 + n2 - 2; t_s <- diff / se_s; r <- t_p_ci(t_s, df_s, diff, se_s, alt, level)
        item$student <- list(t = t_s, df = df_s, p = r$p, mean_diff = diff, se_diff = se_s,
                             ci_low = r$low, ci_high = r$high)
        item <- c(item, d_ci(t_s, df_s, sqrt(1 / n1 + 1 / n2), level))
      }
      lv <- levene2(x1, x2)
      item <- c(item, list(levene_f = lv$f, levene_df1 = lv$df1, levene_df2 = lv$df2, levene_p = lv$p))
    }
    item
  })
  list(tests = tests)
}

analysis_ttest_paired <- function(data, options, roles) {
  alt <- opt_alt(options); level <- opt_level(options)
  firsts <- unlist(roles$first); seconds <- unlist(roles$second)
  tests <- lapply(seq_along(firsts), function(i) {
    a <- firsts[i]; b <- seconds[i]
    ok <- !is.na(data[[a]]) & !is.na(data[[b]])
    x <- data[[a]][ok]; y <- data[[b]][ok]; n <- length(x)
    item <- list(first = a, second = b, n = n, missing = sum(!ok))
    if (n >= 1) item <- c(item, list(mean1 = mean(x), mean2 = mean(y), mean_diff = mean(x - y)))
    if (n >= 2) {
      dl <- x - y; s <- sd(dl); sw <- shapiro_or_na(dl)
      r <- if (diff(range(x)) > 0 && diff(range(y)) > 0) cor(x, y) else NA
      item <- c(item, list(sd1 = sd(x), sd2 = sd(y), sd_diff = s, se_diff = s / sqrt(n), r = r,
                           shapiro_w = sw$w, shapiro_p = sw$p))
      if (s > 0) {
        t <- mean(dl) / (s / sqrt(n)); rr <- t_p_ci(t, n - 1, mean(dl), s / sqrt(n), alt, level)
        item <- c(item, list(t = t, df = n - 1, p = rr$p, ci_low = rr$low, ci_high = rr$high),
                  d_ci(t, n - 1, sqrt(1 / n), level))
      }
    }
    item
  })
  list(tests = tests)
}

# ---------------------------------------------------------------- categorical
analysis_frequencies <- function(data, options, roles) {
  vars <- lapply(unlist(roles$variables), function(v) {
    x <- data[[v]]; t <- table(x[!is.na(x)])
    list(name = v, n_total = length(x), system_missing = sum(is.na(x)),
         counts = lapply(seq_along(t), function(i) list(code = as.integer(names(t)[i]), n = as.integer(t[[i]]))))
  })
  list(variables = vars)
}

v_ci <- function(chi2, df, n, k, level) {
  a <- (1 - level) / 2
  cdf <- function(lam) if (lam == 0) pchisq(chi2, df) else pchisq(chi2, df, ncp = lam)
  lam_for <- function(p) {
    if (cdf(0) < p) return(0)
    hi <- max(10, chi2)
    while (cdf(hi) > p) hi <- hi * 2
    uniroot(function(lam) cdf(lam) - p, c(0, hi), tol = 1e-12, maxiter = 1000)$root
  }
  to_v <- function(lam) min(1, sqrt(lam / (n * (k - 1))))
  c(to_v(lam_for(1 - a)), to_v(lam_for(a)))
}

analysis_crosstab <- function(data, options, roles) {
  level <- opt_level(options)
  col <- unlist(roles$columns)[1]
  tabs <- lapply(unlist(roles$rows), function(row) {
    ok <- !is.na(data[[row]]) & !is.na(data[[col]])
    r <- as.integer(data[[row]][ok]); cc <- as.integer(data[[col]][ok])
    rc <- sort(unique(r)); ccs <- sort(unique(cc))
    obs <- outer(rc, ccs, Vectorize(function(i, j) sum(r == i & cc == j)))
    n <- sum(ok)
    item <- list(row = row, col = col, row_codes = as.list(rc), col_codes = as.list(ccs),
                 observed = lapply(seq_len(nrow(obs)), function(i) as.list(as.integer(obs[i, ]))),
                 n = n, missing = sum(!ok))
    if (length(rc) >= 2 && length(ccs) >= 2) {
      e <- outer(rowSums(obs), colSums(obs)) / n
      chi2 <- sum((obs - e)^2 / e); df <- (length(rc) - 1) * (length(ccs) - 1)
      k <- min(length(rc), length(ccs))
      needed <- mean(e < 5) > 0.2 || min(e) < 1
      fp <- if (needed) tryCatch(fisher.test(obs, workspace = 2e7)$p.value, error = function(err) NA) else NA
      ci <- v_ci(chi2, df, n, k, level)
      item <- c(item, list(expected = lapply(seq_len(nrow(e)), function(i) as.list(e[i, ])),
                           chi2 = chi2, df = df, p = pchisq(chi2, df, lower.tail = FALSE),
                           min_expected = min(e), pct_expected_lt5 = 100 * mean(e < 5),
                           fisher_needed = needed, fisher_p = fp, cramers_v = sqrt(chi2 / (n * (k - 1))),
                           v_ci_low = ci[1], v_ci_high = ci[2]))
    }
    item
  })
  list(tables = tabs)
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
