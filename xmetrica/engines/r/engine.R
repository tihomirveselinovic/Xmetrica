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

# ---------------------------------------------------------------- correlations
corr_pair <- function(x, y, method, level) {
  n <- length(x)
  item <- list(n = n)
  if (n < 3) return(item)
  if (method == "spearman") { x <- rank(x); y <- rank(y) }
  dx <- x - mean(x); dy <- y - mean(y)
  sxx <- sum(dx^2); syy <- sum(dy^2)
  if (sxx == 0 || syy == 0) return(item)
  r <- max(-1, min(1, sum(dx * dy) / sqrt(sxx * syy)))
  df <- n - 2
  item <- c(item, list(r = r, df = df))
  if (abs(r) < 1) {
    t <- r * sqrt(df / (1 - r^2))
    item <- c(item, list(t = t, p = 2 * pt(abs(t), df, lower.tail = FALSE)))
  } else item <- c(item, list(p = 0))
  if (n > 3) {
    q <- qnorm(0.5 + level / 2)
    if (abs(r) < 1) {
      se <- if (method == "spearman") sqrt((1 + r^2 / 2) / (n - 3)) else 1 / sqrt(n - 3)
      z <- atanh(r)
      item <- c(item, list(ci_low = tanh(z - q * se), ci_high = tanh(z + q * se)))
    } else item <- c(item, list(ci_low = r, ci_high = r))
  }
  item
}

analysis_correlation <- function(data, options, roles) {
  names <- unlist(roles$variables)
  level <- opt_level(options)
  d <- data[, names, drop = FALSE]
  if (identical(options$missing, "listwise")) d <- d[stats::complete.cases(d), , drop = FALSE]
  methods <- if (is.null(options$methods)) "pearson" else unlist(options$methods)
  adjust <- if (is.null(options$adjust)) "holm" else options$adjust
  out <- list()
  for (m in methods) {
    pairs <- list()
    for (i in seq_len(length(names) - 1)) for (j in (i + 1):length(names)) {
      ok <- !is.na(d[[names[i]]]) & !is.na(d[[names[j]]])
      pairs[[length(pairs) + 1]] <- c(list(method = m, x = names[i], y = names[j]),
                                      corr_pair(d[[names[i]]][ok], d[[names[j]]][ok], m, level))
    }
    p <- sapply(pairs, function(q) if (is.null(q$p)) NA else q$p)
    adj <- if (adjust == "none") p else stats::p.adjust(p, method = adjust)
    for (k in seq_along(pairs)) if (!is.na(adj[k])) pairs[[k]]$p_adj <- adj[k]
    out <- c(out, pairs)
  }
  list(pairs = out, n_listwise = sum(stats::complete.cases(data[, names, drop = FALSE])))
}

# ---------------------------------------------------------------- one-way ANOVA
qtukey_precise <- function(level, k, df) {
  # R's qtukey() stops at about 4 digits; the quantile is found by root finding on ptukey() instead
  f <- function(q) ptukey(q, k, df) - level
  hi <- 10
  while (f(hi) < 0) hi <- hi * 2
  uniroot(f, c(1e-8, hi), tol = 1e-13, maxiter = 1000)$root
}

# Upper tail of the studentized range. R's ptukey() where it is accurate; below 1e-3 (where
# 1 - cdf loses digits) direct integration: P(range >= w) = k int phi(z) Phi(z - w) sum_i Phi(z)^(k-2-i)
# (Phi(z) - Phi(z - w))^i dz, and P(Q >= q) = int f_S(s) P(range >= q s) ds, S = sqrt(chi2(df) / df).
prange_sf <- function(w, k) {
  if (w <= 0) return(1)
  f <- function(z) {
    a <- pnorm(z); b <- pnorm(z - w); d <- a - b
    s <- 0; for (i in 0:(k - 2)) s <- s + a^(k - 2 - i) * d^i
    dnorm(z) * b * s
  }
  lo <- min(-10, w / 2 - 15); hi <- max(10, w / 2 + 15)
  k * (integrate(f, lo, w / 2, rel.tol = 1e-13, abs.tol = 0, subdivisions = 500L)$value +
       integrate(f, w / 2, hi, rel.tol = 1e-13, abs.tol = 0, subdivisions = 500L)$value)
}

ptukey_direct <- function(q, k, df) {
  if (df > 1e7) return(prange_sf(q, k))
  cc <- log(2) + (df / 2) * log(df / 2) - lgamma(df / 2)
  g <- Vectorize(function(s) if (s <= 0) 0 else exp(cc + (df - 1) * log(s) - df * s^2 / 2) * prange_sf(q * s, k))
  # the integrand peaks near s* = sqrt((df - 1) / (df + q^2 / 2))
  peak <- sqrt((df - 1) / (df + q^2 / 2)); width <- 1 / sqrt(2 * (df + q^2 / 2))
  a <- max(0, peak - 12 * width); b <- peak + 12 * width
  v <- 0
  for (lim in list(c(0, a), c(a, peak), c(peak, b), c(b, Inf)))
    if (lim[2] > lim[1]) v <- v + integrate(g, lim[1], lim[2], rel.tol = 1e-12, abs.tol = 0, subdivisions = 500L)$value
  v
}

ptukey_sf <- function(q, k, df) {
  p <- ptukey(q, k, df, lower.tail = FALSE)
  if (p >= 1e-3) p else ptukey_direct(q, k, df)
}

ncf_lambda <- function(f, df1, df2, p) {
  cdf <- function(lam) if (lam == 0) pf(f, df1, df2) else pf(f, df1, df2, ncp = lam)
  if (cdf(0) < p) return(0)
  hi <- max(10, f * df1 * 2)
  while (cdf(hi) > p) hi <- hi * 2
  uniroot(function(lam) cdf(lam) - p, c(0, hi), tol = 1e-12, maxiter = 1000)$root
}

levene_k <- function(groups) {
  z <- lapply(groups, function(x) abs(x - mean(x)))
  zall <- unlist(z); n <- length(zall); k <- length(z)
  between <- sum(sapply(z, function(zi) length(zi) * (mean(zi) - mean(zall))^2))
  within <- sum(sapply(z, function(zi) sum((zi - mean(zi))^2)))
  df1 <- k - 1; df2 <- n - k
  if (within <= 0 || df2 <= 0) return(list(f = NA, df1 = df1, df2 = df2, p = NA))
  f <- (between / df1) / (within / df2)
  list(f = f, df1 = df1, df2 = df2, p = pf(f, df1, df2, lower.tail = FALSE))
}

analysis_anova_oneway <- function(data, options, roles) {
  level <- opt_level(options); a <- (1 - level) / 2
  g <- data[[unlist(roles$group)[1]]]
  codes <- sort(unique(g[!is.na(g)]))
  tests <- lapply(unlist(roles$outcomes), function(v) {
    y <- data[[v]]; ok <- !is.na(y) & !is.na(g)
    xs <- lapply(codes, function(cd) y[ok & g == cd])
    groups <- lapply(seq_along(codes), function(i) {
      x <- xs[[i]]
      gr <- list(code = codes[i], n = length(x))
      if (length(x) >= 1) gr$mean <- mean(x)
      if (length(x) > 1) {
        sw <- shapiro_or_na(x)
        gr <- c(gr, list(sd = sd(x), se = sd(x) / sqrt(length(x)), shapiro_w = sw$w, shapiro_p = sw$p))
      }
      gr
    })
    usedi <- which(sapply(xs, length) > 0)
    used <- xs[usedi]
    k <- length(used); n <- sum(sapply(used, length))
    item <- list(name = v, groups = groups, k = k, n = n, missing = sum(!is.na(g) & is.na(y)))
    if (k >= 2 && n - k > 0) {
      grand <- mean(unlist(used))
      ssb <- sum(sapply(used, function(x) length(x) * (mean(x) - grand)^2))
      ssw <- sum(sapply(used, function(x) sum((x - mean(x))^2)))
      df1 <- k - 1; df2 <- n - k; msb <- ssb / df1; msw <- ssw / df2
      item$classic <- list(ss_between = ssb, ss_within = ssw, ss_total = ssb + ssw, df1 = df1, df2 = df2,
                           ms_between = msb, ms_within = msw)
      if (msw > 0) {
        f <- msb / msw
        item$classic <- c(item$classic, list(f = f, p = pf(f, df1, df2, lower.tail = FALSE)))
        lo <- ncf_lambda(f, df1, df2, 1 - a); hi <- ncf_lambda(f, df1, df2, a)
        item <- c(item, list(eta2 = ssb / (ssb + ssw), eta2_ci_low = lo / (lo + df2), eta2_ci_high = hi / (hi + df2),
                             omega2 = (ssb - df1 * msw) / (ssb + ssw + msw),
                             omega2_ci_low = max(0, (lo - df1) / (lo + df2 + 1)),
                             omega2_ci_high = max(0, (hi - df1) / (hi + df2 + 1))))
      }
      if (all(sapply(used, length) > 1) && all(sapply(used, var) > 0)) {
        ns <- sapply(used, length); ms <- sapply(used, mean); w <- ns / sapply(used, var)
        W <- sum(w); mstar <- sum(w * ms) / W
        lam <- sum((1 - w / W)^2 / (ns - 1))
        fw <- (sum(w * (ms - mstar)^2) / (k - 1)) / (1 + 2 * (k - 2) / (k^2 - 1) * lam)
        d2 <- (k^2 - 1) / (3 * lam)
        item$welch <- list(f = fw, df1 = k - 1, df2 = d2, p = pf(fw, k - 1, d2, lower.tail = FALSE))
      }
      lv <- levene_k(used)
      item <- c(item, list(levene_f = lv$f, levene_df1 = lv$df1, levene_df2 = lv$df2, levene_p = lv$p))
      tukey <- list(); gh <- list()
      q_t <- if (msw > 0) qtukey_precise(level, k, df2) else NA
      for (i in seq_len(k - 1)) for (j in (i + 1):k) {
        xi <- used[[i]]; xj <- used[[j]]; diff <- mean(xj) - mean(xi)
        ci <- codes[usedi[i]]; cj <- codes[usedi[j]]
        if (msw > 0) {
          se <- sqrt(msw / 2 * (1 / length(xi) + 1 / length(xj))); q <- abs(diff) / se
          tukey[[length(tukey) + 1]] <- list(g1 = ci, g2 = cj, diff = diff, se = se, q = q,
                                             p_adj = ptukey_sf(q, k, df2),
                                             ci_low = diff - q_t * se, ci_high = diff + q_t * se)
        }
        if (length(xi) > 1 && length(xj) > 1) {
          vi <- var(xi) / length(xi); vj <- var(xj) / length(xj)
          if (vi + vj > 0) {
            se <- sqrt((vi + vj) / 2)
            dfg <- (vi + vj)^2 / (vi^2 / (length(xi) - 1) + vj^2 / (length(xj) - 1))
            q <- abs(diff) / se; qc <- qtukey_precise(level, k, dfg)
            gh[[length(gh) + 1]] <- list(g1 = ci, g2 = cj, diff = diff, se = se, df = dfg, q = q,
                                         p_adj = ptukey_sf(q, k, dfg),
                                         ci_low = diff - qc * se, ci_high = diff + qc * se)
          }
        }
      }
      item$tukey <- tukey; item$games_howell <- gh
    }
    item
  })
  list(tests = tests)
}

# ---------------------------------------------------------------- linear regression (base R)
rank_sse <- function(X, y) {                         # rank and residual SS; columns scaled, so units do not matter
  size <- sqrt(colSums(X^2)); Q <- sweep(X[, size > 0, drop = FALSE], 2, size[size > 0], "/")
  s <- svd(Q, nv = 0); r <- sum(s$d > 1e-7 * s$d[1])
  U <- s$u[, 1:r, drop = FALSE]
  list(rank = r, sse = sum((y - U %*% crossprod(U, y))^2))
}

reset_white <- function(y, X, fitted, resid) {
  # Ramsey (1969): 2nd to 4th power of the predicted values; White (1980): N R2 of e^2 on predictors, squares, products
  out <- list(reset_f = NA, reset_df1 = NA, reset_df2 = NA, reset_p = NA, white_lm = NA, white_df = NA, white_p = NA)
  n <- length(y); std <- function(v) { s <- sqrt(mean((v - mean(v))^2)); (v - mean(v)) / (if (s > 0) s else 1) }
  z <- std(fitted)
  a <- rank_sse(X, y); b <- rank_sse(cbind(X, z^2, z^3, z^4), y); df1 <- b$rank - a$rank; df2 <- n - b$rank
  if (df1 > 0 && df2 > 0 && b$sse > 1e-12 * sum((y - mean(y))^2)) {
    f <- (a$sse - b$sse) / df1 / (b$sse / df2)
    out$reset_f <- f; out$reset_df1 <- df1; out$reset_df2 <- df2; out$reset_p <- pf(f, df1, df2, lower.tail = FALSE)
  }
  Z <- apply(X[, -1, drop = FALSE], 2, std); k <- ncol(Z)
  aux <- cbind(1, Z, do.call(cbind, lapply(1:k, function(i) Z[, i] * Z[, i:k, drop = FALSE])))
  e2 <- resid^2; sst <- sum((e2 - mean(e2))^2)
  if (ncol(aux) < n / 2 && sst > 0) {
    w <- rank_sse(aux, e2); lm <- n * (1 - w$sse / sst)
    out$white_lm <- lm; out$white_df <- w$rank - 1; out$white_p <- pchisq(lm, w$rank - 1, lower.tail = FALSE)
  }
  out
}

analysis_regression_linear <- function(data, options, roles) {
  level <- opt_level(options)
  robust <- isTRUE(options$robust)
  ycol <- unlist(roles$outcome)[1]
  blocks <- lapply(roles$blocks, unlist)
  allx <- unlist(blocks)
  d <- data[stats::complete.cases(data[, c(ycol, allx), drop = FALSE]), c(ycol, allx), drop = FALSE]
  n <- nrow(d); y <- d[[ycol]]
  if (n < length(allx) + 2) stop(sprintf("only %d complete cases for %d predictors; at least %d are needed",
                                         n, length(allx), length(allx) + 2))
  if (sum((y - mean(y))^2) == 0) stop("the outcome has the same value for every case")
  out <- list(n = n, excluded = nrow(data) - n, blocks = list())
  prev_r2 <- 0; prev_k <- 0; cols <- character(0)
  for (b in blocks) {
    cols <- c(cols, b)
    X <- cbind(1, as.matrix(d[, cols, drop = FALSE]))
    if (qr(X)$rank < ncol(X)) stop("the predictors are perfectly collinear (one is a combination of the others)")
    fit <- stats::lm.fit(X, y)
    k <- length(cols); df2 <- n - k - 1
    e <- fit$residuals; sse <- sum(e^2); sst <- sum((y - mean(y))^2)
    r2 <- 1 - sse / sst; mse <- sse / df2
    XtXi <- chol2inv(qr.R(fit$qr))[order(fit$qr$pivot), order(fit$qr$pivot)]
    bhat <- fit$coefficients
    se <- sqrt(diag(XtXi) * mse)
    q <- qt(0.5 + level / 2, df2)
    h <- rowSums((X %*% XtXi) * X)
    if (robust) {
      if (any(h > 1 - 1e-10)) stop("HC3 standard errors cannot be computed: a case is fitted exactly (for example, it is alone in its category); merge the category or turn HC3 off")
      meat <- t(X) %*% (X * (e^2 / (1 - h)^2))
      se3 <- sqrt(diag(XtXi %*% meat %*% XtXi))
    }
    R <- if (k > 1) stats::cor(d[, cols, drop = FALSE]) else NULL
    vif <- if (k > 1) diag(solve(R)) else 1
    terms <- c("(Intercept)", cols)
    coefs <- lapply(seq_along(terms), function(j) {
      c0 <- list(term = terms[j], b = unname(bhat[j]), se = se[j], t = bhat[j] / se[j],
                 p = 2 * pt(abs(bhat[j] / se[j]), df2, lower.tail = FALSE),
                 ci_low = bhat[j] - q * se[j], ci_high = bhat[j] + q * se[j])
      if (j > 1) c0 <- c(c0, list(beta = unname(bhat[j]) * sd(X[, j]) / sd(y), vif = unname(vif[j - 1])))
      if (robust) c0 <- c(c0, list(se_hc3 = se3[j], t_hc3 = bhat[j] / se3[j],
                                   p_hc3 = 2 * pt(abs(bhat[j] / se3[j]), df2, lower.tail = FALSE),
                                   ci_low_hc3 = bhat[j] - q * se3[j], ci_high_hc3 = bhat[j] + q * se3[j]))
      lapply(c0, unname)
    })
    f <- (r2 / k) / ((1 - r2) / df2)
    dr2 <- r2 - prev_r2
    fch <- if (r2 < 1) (dr2 / (k - prev_k)) / ((1 - r2) / df2) else NA
    out$blocks[[length(out$blocks) + 1]] <- list(
      k = k, r2 = r2, adj_r2 = 1 - (1 - r2) * (n - 1) / df2, f = f, df1 = k, df2 = df2,
      p = pf(f, k, df2, lower.tail = FALSE), se_estimate = sqrt(mse), r2_change = dr2, f_change = fch,
      df1_change = k - prev_k, df2_change = df2,
      p_change = if (is.na(fch)) NA else pf(fch, k - prev_k, df2, lower.tail = FALSE), coefficients = coefs)
    prev_r2 <- r2; prev_k <- k
  }
  # diagnostics of the final model
  std <- e / sqrt(mse * (1 - h))
  cooks <- std^2 * h / ((k + 1) * (1 - h))
  # a case with leverage 1 is fitted exactly: its standardized residual and Cook's distance are 0/0
  exact <- h > 1 - 1e-10
  std[exact] <- NA; cooks[exact] <- NA; h[exact] <- 1
  sw <- shapiro_or_na(e)
  e2 <- e^2
  aux <- stats::lm.fit(X, e2)
  r2a <- 1 - sum(aux$residuals^2) / sum((e2 - mean(e2))^2)
  out$diagnostics <- list(shapiro_w = sw$w, shapiro_p = sw$p, bp_lm = n * r2a, bp_df = k,
                          bp_p = pchisq(n * r2a, k, lower.tail = FALSE),
                          dw = sum(diff(e)^2) / sum(e^2), cooks_max = if (all(exact)) NA else max(cooks, na.rm = TRUE),
                          n_cooks_large = sum(cooks > 4 / n, na.rm = TRUE),
                          n_std_resid_large = sum(abs(std) > 3, na.rm = TRUE), leverage_max = max(h))
  if (any(exact)) out$diagnostics$n_exact <- sum(exact)
  out$diagnostics <- c(out$diagnostics, reset_white(y, X, fit$fitted.values, e))
  out$cases <- list(fitted = unname(fit$fitted.values), resid = unname(e), std_resid = unname(std),
                    cooks = unname(cooks), leverage = unname(h))
  out
}

# ---------------------------------------------------------------- binary logistic regression (base R)
hosmer_lemeshow <- function(y, p, g = 10) {
  # groups cut at the deciles of the fitted probabilities, as ResourceSelection::hoslem.test
  br <- unique(quantile(p, probs = seq(0, 1, 1 / g), type = 7, names = FALSE))
  if (length(br) < 3) return(list(chi2 = NA, df = NA, p = NA, groups = 0))
  grp <- cut(p, breaks = br, include.lowest = TRUE)
  o1 <- tapply(y, grp, sum); e1 <- tapply(p, grp, sum); nn <- tapply(y, grp, length)
  keep <- !is.na(nn)
  o1 <- o1[keep]; e1 <- e1[keep]; nn <- nn[keep]
  stat <- sum((o1 - e1)^2 / e1 + ((nn - o1) - (nn - e1))^2 / (nn - e1))
  df <- length(nn) - 2
  list(chi2 = stat, df = df, p = if (df > 0) pchisq(stat, df, lower.tail = FALSE) else NA, groups = length(nn))
}

analysis_regression_logistic <- function(data, options, roles) {
  level <- opt_level(options)
  cutoff <- if (is.null(options$cutoff)) 0.5 else options$cutoff
  ycol <- unlist(roles$outcome)[1]
  blocks <- lapply(roles$blocks, unlist)
  allx <- unlist(blocks)
  d <- data[stats::complete.cases(data[, c(ycol, allx), drop = FALSE]), c(ycol, allx), drop = FALSE]
  n <- nrow(d); y <- d[[ycol]]; events <- sum(y)
  if (n < length(allx) + 2) stop(sprintf("only %d complete cases for %d predictors; at least %d are needed",
                                         n, length(allx), length(allx) + 2))
  if (events == 0 || events == n) stop("all analysed cases are in the same outcome category")
  p0 <- events / n
  null_dev <- -2 * (events * log(p0) + (n - events) * log(1 - p0))
  q <- qnorm(0.5 + level / 2)
  out <- list(n = n, excluded = nrow(data) - n, events = events, null_deviance = null_dev, blocks = list())
  prev_dev <- null_dev; prev_k <- 0; cols <- character(0)
  for (b in blocks) {
    cols <- c(cols, b)
    X <- cbind(1, as.matrix(d[, cols, drop = FALSE]))
    if (qr(X)$rank < ncol(X)) stop("the predictors are perfectly collinear (one is a combination of the others)")
    k <- length(cols)
    fit <- suppressWarnings(stats::glm.fit(X, y, family = stats::binomial(),
                                           control = stats::glm.control(epsilon = 1e-14, maxit = 100)))
    pf <- fit$fitted.values
    sep <- !fit$converged || any(pf < 1e-8) || any(pf > 1 - 1e-8)
    blk <- list(k = k, separation = sep)
    if (!sep) {
      dev <- fit$deviance; chi <- null_dev - dev; ch <- prev_dev - dev
      cs <- 1 - exp((dev - null_dev) / n)
      V <- chol2inv(qr.R(fit$qr))[order(fit$qr$pivot), order(fit$qr$pivot)]
      se <- sqrt(diag(V)); bb <- fit$coefficients
      terms <- c("(Intercept)", cols)
      blk <- c(blk, list(deviance = dev, chi2 = chi, df = k, p = pchisq(chi, k, lower.tail = FALSE),
                         chi2_change = ch, df_change = k - prev_k, p_change = pchisq(ch, k - prev_k, lower.tail = FALSE),
                         cox_snell_r2 = cs, nagelkerke_r2 = cs / (1 - exp(-null_dev / n)),
                         mcfadden_r2 = 1 - dev / null_dev,
                         coefficients = lapply(seq_along(terms), function(j) list(
                           term = terms[j], b = unname(bb[j]), se = se[j], z = unname(bb[j]) / se[j],
                           p = 2 * pnorm(-abs(unname(bb[j]) / se[j])), or = exp(unname(bb[j])),
                           or_ci_low = exp(unname(bb[j]) - q * se[j]), or_ci_high = exp(unname(bb[j]) + q * se[j])))))
      prev_dev <- dev; prev_k <- k
    }
    out$blocks[[length(out$blocks) + 1]] <- blk
    if (sep) break
  }
  if (!out$blocks[[length(out$blocks)]]$separation) {
    hl <- hosmer_lemeshow(y, pf)
    pred <- as.integer(pf >= cutoff)
    out$hosmer_lemeshow <- hl
    out$classification <- list(obs0_pred0 = sum(y == 0 & pred == 0), obs0_pred1 = sum(y == 0 & pred == 1),
                               obs1_pred0 = sum(y == 1 & pred == 0), obs1_pred1 = sum(y == 1 & pred == 1),
                               cutoff = cutoff)
  }
  out
}

# ---------------------------------------------------------------- nonparametric tests (normal approximation)
ties_sum <- function(r) { t <- table(r); sum(t^3 - t) }

z_p <- function(z, alt) {
  if (identical(alt, "greater")) pnorm(z, lower.tail = FALSE)
  else if (identical(alt, "less")) pnorm(z) else 2 * pnorm(-abs(z))
}

rb_ci <- function(r, se, level) {
  if (abs(r) >= 1) return(c(r, r))
  q <- qnorm(0.5 + level / 2)
  tanh(atanh(r) + c(-1, 1) * q * se)
}

opt_alt <- function(options) if (is.null(options$alternative)) "two-sided" else options$alternative

analysis_mannwhitney <- function(data, options, roles) {
  alt <- opt_alt(options); level <- opt_level(options)
  g <- data[[unlist(roles$group)[1]]]
  tests <- lapply(unlist(roles$outcomes), function(v) {
    y <- data[[v]]; ingrp <- !is.na(g) & g %in% c(1, 2); ok <- !is.na(y) & ingrp
    x1 <- y[ok & g == 1]; x2 <- y[ok & g == 2]; n1 <- length(x1); n2 <- length(x2)
    item <- list(name = v, n1 = n1, n2 = n2, missing = sum(ingrp & is.na(y)))
    if (n1) item$median1 <- median(x1)
    if (n2) item$median2 <- median(x2)
    if (n1 && n2) {
      r <- rank(c(x1, x2)); n <- n1 + n2; r1 <- sum(r[seq_len(n1)]); u1 <- r1 - n1 * (n1 + 1) / 2
      vr <- if (n > 1) n1 * n2 / 12 * ((n + 1) - ties_sum(r) / (n * (n - 1))) else 0
      rbs <- 2 * u1 / (n1 * n2) - 1
      item <- c(item, list(mean_rank1 = r1 / n1, mean_rank2 = mean(r[-seq_len(n1)]), sum_rank1 = r1, u = u1,
                           u2 = n1 * n2 - u1, rank_biserial = rbs))
      if (vr > 0) {
        z <- (u1 - n1 * n2 / 2) / sqrt(vr); ci <- rb_ci(rbs, sqrt((n1 + n2 + 1) / (3 * n1 * n2)), level)
        item <- c(item, list(z = z, p = z_p(z, alt), r = z / sqrt(n), rb_ci_low = ci[1], rb_ci_high = ci[2]))
      }
    }
    item
  })
  list(tests = tests)
}

signed_rank <- function(d, alt, level) {
  d <- d[d != 0]; n <- length(d)
  item <- list(n_nonzero = n)
  if (n == 0) return(item)
  r <- rank(abs(d)); wp <- sum(r[d > 0]); wm <- sum(r[d < 0])
  vr <- n * (n + 1) * (2 * n + 1) / 24 - ties_sum(r) / 48
  rbs <- (wp - wm) / (wp + wm)
  item <- c(item, list(w_plus = wp, w_minus = wm, rank_biserial = rbs))
  if (vr > 0) {
    z <- (wp - n * (n + 1) / 4) / sqrt(vr)
    ci <- rb_ci(rbs, sqrt((2 * n^3 + 3 * n^2 + n) / 6) / ((n^2 + n) / 2), level)
    item <- c(item, list(z = z, p = z_p(z, alt), r = z / sqrt(n), rb_ci_low = ci[1], rb_ci_high = ci[2]))
  }
  item
}

analysis_wilcoxon_paired <- function(data, options, roles) {
  alt <- opt_alt(options); level <- opt_level(options)
  tests <- mapply(function(a, b) {
    ok <- !is.na(data[[a]]) & !is.na(data[[b]]); x <- data[[a]][ok]; y <- data[[b]][ok]
    item <- list(first = a, second = b, n = length(x), missing = sum(!ok))
    if (length(x)) item <- c(item, list(median1 = median(x), median2 = median(y), median_diff = median(x - y)),
                             signed_rank(x - y, alt, level))
    item
  }, unlist(roles$first), unlist(roles$second), SIMPLIFY = FALSE, USE.NAMES = FALSE)
  list(tests = tests)
}

analysis_wilcoxon_one <- function(data, options, roles) {
  alt <- opt_alt(options); level <- opt_level(options)
  mu <- if (is.null(options$test_value)) 0 else options$test_value
  tests <- lapply(unlist(roles$variables), function(v) {
    x <- data[[v]][!is.na(data[[v]])]
    item <- list(name = v, n = length(x), missing = sum(is.na(data[[v]])))
    if (length(x)) item <- c(item, list(median = median(x)), signed_rank(x - mu, alt, level))
    item
  })
  list(tests = tests)
}

analysis_kruskal <- function(data, options, roles) {
  g <- data[[unlist(roles$group)[1]]]
  codes <- sort(unique(g[!is.na(g)]))
  tests <- lapply(unlist(roles$outcomes), function(v) {
    y <- data[[v]]; ok <- !is.na(y) & !is.na(g)
    xs <- lapply(codes, function(cd) y[ok & g == cd])
    usedi <- which(sapply(xs, length) > 0)
    allx <- unlist(xs[usedi]); n <- length(allx); k <- length(usedi)
    r <- rank(allx)
    grp <- rep(usedi, sapply(xs[usedi], length))
    groups <- lapply(seq_along(codes), function(i) {
      gr <- list(code = codes[i], n = length(xs[[i]]))
      if (length(xs[[i]])) gr <- c(gr, list(median = median(xs[[i]]), mean_rank = mean(r[grp == i])))
      gr
    })
    item <- list(name = v, groups = groups, n = n, k = k, missing = sum(!is.na(g) & is.na(y)))
    tie <- if (n) ties_sum(r) else 0
    corr <- if (n > 1) 1 - tie / (n^3 - n) else 0
    if (k >= 2 && corr > 0) {
      h <- (12 / (n * (n + 1)) * sum(sapply(usedi, function(i) sum(r[grp == i])^2 / sum(grp == i))) - 3 * (n + 1)) / corr
      item <- c(item, list(h = h, df = k - 1, p = pchisq(h, k - 1, lower.tail = FALSE), epsilon2 = h * (n + 1) / (n^2 - 1)))
      s2 <- n * (n + 1) / 12 - tie / (12 * (n - 1))
      pairs <- list()
      for (a in seq_len(k - 1)) for (b in (a + 1):k) {
        i <- usedi[a]; j <- usedi[b]
        diff <- mean(r[grp == j]) - mean(r[grp == i])
        z <- diff / sqrt(s2 * (1 / sum(grp == i) + 1 / sum(grp == j)))
        pairs[[length(pairs) + 1]] <- list(g1 = codes[i], g2 = codes[j], diff = diff, z = z, p = 2 * pnorm(-abs(z)))
      }
      adj <- p.adjust(sapply(pairs, function(q) q$p), method = "holm")
      for (m in seq_along(pairs)) pairs[[m]]$p_adj <- adj[m]
      item$dunn <- pairs
    }
    item
  })
  list(tests = tests)
}

analysis_friedman <- function(data, options, roles) {
  names <- unlist(roles$measures)
  d <- data[stats::complete.cases(data[, names, drop = FALSE]), names, drop = FALSE]
  n <- nrow(d); k <- ncol(d)
  out <- list(n = n, k = k, missing = nrow(data) - n,
              measures = lapply(names, function(v) list(name = v, median = if (n) median(d[[v]]) else NA)))
  if (n >= 1 && k >= 2) {
    r <- t(apply(as.matrix(d), 1, rank))
    rs <- colSums(r)
    tie <- sum(apply(r, 1, ties_sum))
    corr <- 1 - tie / (n * k * (k^2 - 1))
    for (j in seq_len(k)) out$measures[[j]]$mean_rank <- rs[j] / n
    if (corr > 0) {
      q <- (12 / (n * k * (k + 1)) * sum(rs^2) - 3 * n * (k + 1)) / corr
      out <- c(out, list(chi2 = q, df = k - 1, p = pchisq(q, k - 1, lower.tail = FALSE), kendall_w = q / (n * (k - 1))))
    }
  }
  out
}

# ---------------------------------------------------------------- scale reliability
# One-factor maximum likelihood model of a correlation matrix. stats::factanal() finds the solution (its
# optimiser stops at about 6 digits); Fisher scoring then takes it to full precision.
one_factor <- function(R) {
  k <- nrow(R)
  e <- eigen(R, symmetric = TRUE)
  if (e$values[k] < 1e-10) return(list(status = "failed"))
  start <- tryCatch(stats::factanal(covmat = R, factors = 1, rotation = "none"), error = function(e) NULL)
  if (!is.null(start)) {
    if (min(start$uniquenesses) < 0.00501) return(list(status = "heywood"))
    lam <- as.numeric(start$loadings); psi <- as.numeric(start$uniquenesses)
  } else {
    lam <- e$vectors[, 1] * sqrt(e$values[1]) * 0.9; psi <- pmax(1 - lam^2, 0.1)
  }
  if (sum(lam) < 0) lam <- -lam
  fit <- function(l, p) { S <- tcrossprod(l) + diag(p); as.numeric(determinant(S)$modulus) + sum(diag(solve(S, R))) }
  f <- fit(lam, psi)
  for (iter in 1:2000) {
    S <- tcrossprod(lam) + diag(psi)
    W <- solve(S)
    G <- W %*% (S - R) %*% W
    g <- c(2 * G %*% lam, diag(G))
    wl <- as.numeric(W %*% lam)
    ll <- 2 * (tcrossprod(wl) + W * sum(lam * wl))
    lp <- 2 * sweep(W, 2, wl, "*")
    step <- tryCatch(-solve(rbind(cbind(ll, lp), cbind(t(lp), W^2)), g), error = function(e) NULL)
    if (is.null(step)) return(list(status = "failed"))
    t <- 1
    repeat {
      l2 <- lam + t * step[1:k]; p2 <- psi + t * step[(k + 1):(2 * k)]
      if (min(p2) > 0) { f2 <- fit(l2, p2); if (f2 <= f + 1e-12) break }
      t <- t / 2
      if (t < 1e-10) return(list(status = if (min(psi) < 0.005) "heywood" else "failed"))
    }
    lam <- l2; psi <- p2; f <- f2
    if (min(psi) < 0.0005) return(list(status = "heywood"))
    if (max(abs(step)) < 1e-13) break
  }
  if (max(abs(step)) > 1e-9) return(list(status = "failed"))
  if (min(psi) < 0.005) return(list(status = "heywood"))
  list(status = "ok", loadings = if (sum(lam) < 0) -lam else lam)
}

alpha_of <- function(C) {
  k <- nrow(C); total <- sum(C)
  if (k > 1 && total > 0) k / (k - 1) * (1 - sum(diag(C)) / total) else NA
}

analysis_reliability <- function(data, options, roles) {
  names <- unlist(roles$items)
  level <- opt_level(options)
  d <- data[stats::complete.cases(data[, names, drop = FALSE]), names, drop = FALSE]
  n <- nrow(d); k <- ncol(d)
  if (n < 3) stop("fewer than 3 cases answered all items")
  for (v in names) if (max(d[[v]]) == min(d[[v]])) stop("'", v, "' has the same value in all cases used; leave it out")
  C <- unname(cov(d)); s <- sqrt(diag(C)); R <- unname(cor(d))
  off <- R[upper.tri(R)]
  total <- rowSums(d)
  a <- alpha_of(C)
  out <- list(n = n, k = k, n_missing = nrow(data) - n, alpha = num_or_na(a),
              alpha_std = num_or_na(k * mean(off) / (1 + (k - 1) * mean(off))),
              mean_r = mean(off), min_r = min(off), max_r = max(off), scale_mean = mean(total), scale_sd = sd(total))
  if (!is.na(a)) {
    df1 <- n - 1; df2 <- (n - 1) * (k - 1)
    out$alpha_ci_low <- 1 - (1 - a) * qf((1 - level) / 2, df1, df2, lower.tail = FALSE)
    out$alpha_ci_high <- 1 - (1 - a) * qf((1 - level) / 2, df1, df2)
  }
  lam <- NULL
  if (k == 2) {
    out$spearman_brown <- num_or_na(2 * off[1] / (1 + off[1]))
    status <- "two_items"
  } else {
    m <- one_factor(R)
    status <- m$status; lam <- m$loadings
  }
  if (status == "ok") {
    s1 <- sum(lam * s)^2
    out$omega <- s1 / (s1 + sum((1 - lam^2) * s^2))
  }
  out$omega_status <- status
  out$items <- lapply(seq_len(k), function(i) {
    vr <- sum(C[-i, -i])
    list(name = names[i], mean = mean(d[[i]]), sd = s[i],
         r_drop = if (vr > 0) sum(C[i, -i]) / (s[i] * sqrt(vr)) else NA,
         alpha_drop = if (k > 2) num_or_na(alpha_of(C[-i, -i, drop = FALSE])) else NA,
         loading = if (is.null(lam)) NA else lam[i])
  })
  out
}

# ---------------------------------------------------------------- factor analysis
# The same methods as engines/factor.py: see there for the formulas. Checked against psych, GPArotation, polycor and
# stats::factanal in the tests; none of these packages is needed here.
gauss_legendre <- function(n) {                      # Golub & Welsch (1969), then two Newton steps
  i <- 1:(n - 1); b <- i / sqrt(4 * i^2 - 1)
  J <- matrix(0, n, n); J[cbind(i, i + 1)] <- b; J[cbind(i + 1, i)] <- b
  x <- rev(eigen(J, symmetric = TRUE, only.values = TRUE)$values)
  for (s in 1:3) {
    p0 <- rep(1, n); p1 <- x
    for (j in 2:n) { p2 <- ((2 * j - 1) * x * p1 - (j - 1) * p0) / j; p0 <- p1; p1 <- p2 }
    dp <- n * (x * p1 - p0) / (x^2 - 1)
    x <- x - p1 / dp
  }
  list(x = x, w = 2 / ((1 - x^2) * dp^2))
}

bvn_cdf <- function(a, b, r, nodes) {
  a <- pmin(pmax(a, -40), 40); b <- pmin(pmax(b, -40), 40)
  t <- asin(r) * (nodes$x + 1) / 2
  s <- sin(t); c2 <- cos(t)^2
  total <- 0 * a
  for (i in seq_along(t)) total <- total + nodes$w[i] * exp(-(a^2 + b^2 - 2 * a * b * s[i]) / (2 * c2[i]))
  pnorm(a) * pnorm(b) + asin(r) / 2 * total / (2 * pi)
}

bvn_pdf <- function(a, b, r) {
  a <- pmin(pmax(a, -40), 40); b <- pmin(pmax(b, -40), 40)
  q <- 1 - r^2
  exp(-(a^2 + b^2 - 2 * r * a * b) / (2 * q)) / (2 * pi * sqrt(q))
}

polychoric_pair <- function(x, y, nodes) {
  tab <- unclass(table(x, y)); n <- sum(tab)
  cut <- function(m) c(-Inf, qnorm(cumsum(m)[-length(m)] / n), Inf)
  ta <- cut(rowSums(tab)); tb <- cut(colSums(tab))
  A <- matrix(ta, length(ta), length(tb)); B <- matrix(tb, length(ta), length(tb), byrow = TRUE)
  cells <- function(g) { i <- nrow(g); j <- ncol(g)
    g[-1, -1, drop = FALSE] - g[-i, -1, drop = FALSE] - g[-1, -j, drop = FALSE] + g[-i, -j, drop = FALSE] }
  used <- tab > 0
  score <- function(r) {
    p <- pmax(cells(bvn_cdf(A, B, r, nodes)), 1e-300); d <- cells(bvn_pdf(A, B, r))
    c(sum(tab[used] * d[used] / p[used]), sum(n * d^2 / p))
  }
  lo <- -0.999; hi <- 0.999
  if (score(lo)[1] <= 0 || score(hi)[1] >= 0) return(NA)
  r <- 0
  for (iter in 1:200) {
    s <- score(r)
    if (s[1] > 0) lo <- r else hi <- r
    new <- r + s[1] / s[2]
    if (!(new > lo && new < hi)) new <- (lo + hi) / 2
    done <- abs(new - r) < 1e-14
    r <- new
    if (done) break
  }
  r
}

polychoric <- function(d, names) {
  nodes <- gauss_legendre(96); k <- ncol(d); R <- diag(k)
  for (i in 2:k) for (j in 1:(i - 1)) {
    r <- polychoric_pair(d[, i], d[, j], nodes)
    if (is.na(r)) stop("the polychoric correlation of '", names[j], "' and '", names[i], "' cannot be estimated ",
                       "(some combinations of answers do not occur, or the items are almost copies); use ",
                       "Pearson correlations")
    R[i, j] <- R[j, i] <- r
  }
  R
}

mrg32k3a <- function(m, seed) {                      # L'Ecuyer (1999); exact in double precision
  m1 <- 4294967087; m2 <- 4294944443
  a0 <- a1 <- a2 <- b0 <- b1 <- b2 <- seed
  out <- numeric(m)
  for (i in seq_len(m)) {
    p1 <- (1403580 * a1 - 810728 * a0) %% m1
    a0 <- a1; a1 <- a2; a2 <- p1
    p2 <- (527612 * b2 - 1370589 * b0) %% m2
    b0 <- b1; b1 <- b2; b2 <- p2
    u <- (p1 - p2) %% m1
    out[i] <- (if (u == 0) m1 else u) / (m1 + 1)
  }
  out
}

parallel_analysis <- function(n, k, seed = 12345, sets = 500, percentile = 0.95) {
  m <- k * (k + 1) / 2
  u <- matrix(mrg32k3a(m * sets, seed), m, sets)
  at <- which(lower.tri(diag(k)), arr.ind = TRUE)    # below the diagonal, row by row as in Python
  at <- at[order(at[, 1], at[, 2]), , drop = FALSE]
  dg <- matrix(sqrt(qchisq(u[1:k, ], n - 1 - (0:(k - 1)))), k, sets)
  lo <- matrix(qnorm(u[-(1:k), ]), m - k, sets)
  ev <- vapply(seq_len(sets), function(s) {
    T <- matrix(0, k, k); T[at] <- lo[, s]; diag(T) <- dg[, s]
    eigen(cov2cor(tcrossprod(T)), symmetric = TRUE, only.values = TRUE)$values
  }, numeric(k))
  list(mean = rowMeans(ev), high = apply(ev, 1, quantile, probs = percentile, names = FALSE))
}

fa_newton <- function(point, x, lower) {
  p <- point(x); size <- Inf
  for (iter in 1:500) {
    e <- eigen(p$H, symmetric = TRUE); w <- abs(e$values)
    step <- -as.numeric(e$vectors %*% (crossprod(e$vectors, p$g) / pmax(w, 1e-6 * max(w))))
    size <- max(abs(step)); t <- if (size > 0.5) 0.5 / size else 1
    repeat {
      new <- x + t * step
      p2 <- point(new)
      if (isTRUE(p2$f <= p$f + 1e-13) || t < 1e-8) break
      t <- t / 2
    }
    x <- new; p <- p2
    if (min(x) < lower) return(list(status = "heywood"))
    if (size < 1e-13) break
  }
  list(status = if (size < 1e-7) "ok" else "failed", x = x)
}

fa_extract <- function(R, q, method) {
  k <- nrow(R); rest <- (q + 1):k; top <- 1:q
  start <- pmin(pmax((1 - 0.5 * q / k) / diag(solve(R)), 0.02), 0.98)
  hessian <- function(V, C) {
    H <- matrix(0, k, k)
    for (m in seq_along(rest)) H <- H + tcrossprod(V[, rest[m]]) * (V %*% (C[m, ] * t(V)))
    H
  }
  if (method == "paf") {
    point <- function(psi) {
      e <- eigen(R - diag(psi), symmetric = TRUE); g <- e$values; V <- e$vectors
      C <- matrix(1, k - q, k); C[, top] <- 2 * g[rest] / outer(g[rest], g[top], "-")
      list(f = sum(g[rest]^2) / 2, g = -as.numeric(V[, rest, drop = FALSE]^2 %*% g[rest]), H = hessian(V, C))
    }
    a <- fa_newton(point, start, 0.005)
    if (a$status != "ok") return(a)
    e <- eigen(R - diag(a$x), symmetric = TRUE)
    if (e$values[q] <= 1e-8) return(list(status = "failed"))
    return(list(status = "ok", L = e$vectors[, top, drop = FALSE] %*% diag(sqrt(e$values[top]), q),
                f = sum(e$values[rest]^2) / 2))
  }
  point <- function(x) {
    s <- exp(-x / 2)
    e <- eigen(R * tcrossprod(s), symmetric = TRUE); th <- e$values; V <- e$vectors
    C <- outer(th[rest], th, "+") / 2
    C[, top] <- (th[rest] - 1) * outer(th[rest], th[top], "+") / outer(th[rest], th[top], "-")
    list(f = sum(th[rest] - log(th[rest]) - 1), g = as.numeric(V[, rest, drop = FALSE]^2 %*% (1 - th[rest])),
         H = hessian(V, C))
  }
  a <- fa_newton(point, log(start), log(0.005))
  if (a$status != "ok") return(a)
  s <- exp(-a$x / 2)
  e <- eigen(R * tcrossprod(s), symmetric = TRUE)
  if (e$values[q] <= 1 + 1e-8) return(list(status = "failed"))
  list(status = "ok", L = (e$vectors[, top, drop = FALSE] %*% diag(sqrt(e$values[top] - 1), q)) / s,
       f = sum(e$values[rest] - log(e$values[rest]) - 1))
}

fa_varimax <- function(A) {
  T <- diag(ncol(A))
  for (iter in 1:20000) {
    L <- A %*% T
    v <- svd(crossprod(A, L^3 - sweep(L, 2, colMeans(L^2), "*")))
    new <- tcrossprod(v$u, v$v)
    done <- max(abs(new - T)) < 1e-14
    T <- new
    if (done) break
  }
  T
}

fa_oblimin <- function(A, T) {                       # direct quartimin by gradient projection (Jennrich, 2002)
  q <- ncol(A); N <- 1 - diag(q)
  crit <- function(T) {
    Ti <- solve(T); L <- A %*% t(Ti); X <- L^2 %*% N
    list(f = sum(L^2 * X) / 4, L = L, G = -t(crossprod(L, L * X) %*% Ti))
  }
  project <- function(G, T) G - sweep(T, 2, colSums(T * G), "*")
  a <- crit(T); al <- 1
  for (iter in 1:20000) {
    Gp <- project(a$G, T); s <- sqrt(sum(Gp^2))
    if (s < 1e-12) break
    fine <- s < 1e-5
    if (!fine) al <- al * 2
    repeat {
      X <- T - al * Gp
      X <- sweep(X, 2, sqrt(colSums(X^2)), "/")
      b <- crit(X)
      if (fine || b$f < a$f - 0.5 * s^2 * al || al < 1e-10) break
      al <- al / 2
    }
    if (fine && sqrt(sum(project(b$G, X)^2)) > s) {
      if (al < 1e-3) break
      al <- al / 2
      next
    }
    T <- X; a <- b
  }
  list(f = a$f, L = a$L, phi = crossprod(T))
}

fa_rotate <- function(L, how) {
  q <- ncol(L)
  if (q == 1 || how == "none") return(list(L = L, phi = NULL))
  h <- sqrt(rowSums(L^2)); A <- L / h
  T <- fa_varimax(A)
  if (how == "varimax") return(list(L = L %*% T, phi = NULL))
  best <- fa_oblimin(A, diag(q)); other <- fa_oblimin(A, T)
  if (other$f < best$f - 1e-9) best <- other
  list(L = best$L * h, phi = best$phi)
}

analysis_factor <- function(data, options, roles) {
  names <- unlist(roles$items)
  d <- as.matrix(data[stats::complete.cases(data[, names, drop = FALSE]), names, drop = FALSE])
  n <- nrow(d); k <- ncol(d)
  if (n < 3 || n <= k) stop(n, " cases answered all items; factor analysis needs more cases than items")
  for (v in names) if (max(d[, v]) == min(d[, v])) stop("'", v, "' has the same value in all cases used; leave it out")
  poly <- identical(options$correlation, "polychoric")
  pearson <- unname(cor(d))
  R <- if (poly) polychoric(d, names) else pearson
  if (min(eigen(R, symmetric = TRUE, only.values = TRUE)$values) < 1e-8)
    stop(if (poly) paste("the polychoric correlations are not consistent with each other (the matrix is not positive",
                         "definite); use Pearson correlations") else
         paste("the correlations are not consistent with each other (the matrix is not positive definite):",
               "an item is a copy or a sum of others"))
  inv <- solve(R)
  part <- -inv / sqrt(tcrossprod(diag(inv)))
  r2 <- R^2; p2 <- part^2; diag(r2) <- diag(p2) <- 0
  ldet <- as.numeric(determinant(R)$modulus)
  chi <- -(n - 1 - (2 * k + 5) / 6) * ldet; df <- k * (k - 1) / 2
  ev <- eigen(pearson, symmetric = TRUE, only.values = TRUE)$values
  pa <- parallel_analysis(n, k)
  above <- ev > pa$high
  suggested <- if (all(above)) k else which(!above)[1] - 1
  qs <- 0:(k - 1); most <- max(qs[(k - qs)^2 - (k + qs) >= 0])
  out <- list(n = n, k = k, n_missing = nrow(data) - n, kmo = sum(r2) / (sum(r2) + sum(p2)), bartlett_chi2 = chi,
              bartlett_df = df, bartlett_p = pchisq(chi, df, lower.tail = FALSE), determinant = exp(ldet),
              eigen = lapply(1:k, function(i) list(value = ev[i], random_mean = pa$mean[i], random_high = pa$high[i])),
              suggested = suggested, most = most)
  wanted <- options$n_factors
  has <- !is.null(wanted) && length(wanted) == 1 && !is.na(wanted)
  q <- if (has) as.integer(wanted) else min(max(suggested, 1), most)
  method <- if (is.null(options$extraction)) "paf" else options$extraction
  repeat {
    a <- fa_extract(R, q, method)
    if (a$status == "ok" || has || q == 1) break
    q <- q - 1
  }
  out$n_factors <- q; out$status <- a$status
  msa <- rowSums(r2) / (rowSums(r2) + rowSums(p2))
  items <- lapply(1:k, function(i) list(name = names[i], mean = mean(d[, i]), sd = sd(d[, i]), msa = msa[i]))
  if (a$status != "ok") { out$items <- items; return(out) }
  res <- (R - tcrossprod(a$L))[upper.tri(R)]
  out$rmsr <- sqrt(mean(res^2)); out$large_residuals <- sum(abs(res) > 0.05); out$n_residuals <- length(res)
  mdf <- ((k - q)^2 - (k + q)) / 2
  out$df <- mdf
  if (method == "ml" && !poly && mdf > 0) {
    x <- (n - 1 - (2 * k + 5) / 6 - 2 * q / 3) * a$f
    out$chi2 <- x; out$p <- pchisq(x, mdf, lower.tail = FALSE)
    out$rmsea <- sqrt(max(0, (x / mdf - 1) / (n - 1)))
    out$tli <- num_or_na((chi / df - x / mdf) / (chi / df - 1))
  }
  how <- if (is.null(options$rotation)) "oblimin" else options$rotation
  ro <- fa_rotate(a$L, how); P <- ro$L; phi <- ro$phi
  if (how != "none") {                               # by the variance explained
    o <- order(-colSums(P * (if (is.null(phi)) P else P %*% phi)))
    P <- P[, o, drop = FALSE]
    if (!is.null(phi)) phi <- phi[o, o]
  }
  sg <- ifelse(colSums(P) < 0, -1, 1)
  P <- sweep(P, 2, sg, "*")
  if (!is.null(phi)) { phi <- phi * tcrossprod(sg); diag(phi) <- 1 }
  S <- if (is.null(phi)) P else P %*% phi
  ss <- colSums(P * S); W <- inv %*% S
  out$factors <- lapply(1:q, function(j) list(ss = ss[j], share = ss[j] / k))
  out["phi"] <- list(if (is.null(phi)) NULL else lapply(1:q, function(i) as.list(phi[i, ])))
  out$score_r2 <- as.list(colSums(W * S))
  h2 <- rowSums(a$L^2)
  out$items <- lapply(1:k, function(i) c(items[[i]], list(h2 = h2[i], loadings = as.list(P[i, ]),
                                                         structure = as.list(S[i, ]), weights = as.list(W[i, ]))))
  out
}

# ---------------------------------------------------------------- run
result <- tryCatch({
  # the data file is written by Xmetrica: numbers only, missing values as NA
  data <- utils::read.csv(job$data, check.names = FALSE, colClasses = "numeric",
                          na.strings = "NA", encoding = "UTF-8")
  if (!is.null(job$code)) sys.source(job$code, envir = globalenv())    # designs.R
  fn <- get(paste0("analysis_", job$analysis))
  raw <- fn(data, job$options, job$roles)
  raw$`_engine` <- list(r_version = R.version.string)
  raw
}, error = function(e) list(error = conditionMessage(e)))
write_out(result)
