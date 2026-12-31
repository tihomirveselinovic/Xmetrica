# Two-way and repeated-measures ANOVA, missing values, mediation and moderation.  Read by engine.R, whose functions
# (opt_level, ncf_lambda, levene_k, ptukey_sf ...) it uses.  The formulas are described in ../designs.py and ../mediation.py.
# Copyright (C) 2026 Tihomir Veselinovic - GPL-3.0-or-later

# ---------------------------------------------------------------- two-way and repeated-measures ANOVA
effects_code <- function(code, k) {                  # sum-to-zero coding: level k is -1 in every column
  X <- matrix(0, length(code), k - 1)
  for (j in 1:(k - 1)) X[code == j, j] <- 1
  X[code == k, ] <- -1
  X
}
sse_of <- function(X, y) sum(stats::lm.fit(X, y)$residuals^2)

analysis_anova_twoway <- function(data, options, roles) {
  level <- opt_level(options); tail <- (1 - level) / 2
  d <- data[, c(unlist(roles$outcome), unlist(roles$factor_a), unlist(roles$factor_b))]
  ok <- stats::complete.cases(d)
  n_all <- nrow(d); ka <- max(d[[2]], na.rm = TRUE); kb <- max(d[[3]], na.rm = TRUE); d <- d[ok, ]
  y <- d[[1]]; a <- d[[2]]; b <- d[[3]]
  n <- length(y)
  xs <- lapply(1:ka, function(i) lapply(1:kb, function(j) y[a == i & b == j]))
  ns <- t(vapply(xs, function(r) vapply(r, length, 1L), integer(kb)))
  if (any(ns == 0)) stop("a combination of the two factors has no cases; the interaction cannot be estimated")
  if (n <= ka * kb) stop("every combination of the two factors has only one case; the error cannot be estimated")
  m <- t(vapply(xs, function(r) vapply(r, mean, 1), numeric(kb)))
  cells <- list()
  for (i in 1:ka) for (j in 1:kb) {
    x <- xs[[i]][[j]]; s <- if (length(x) > 1) sd(x) else NA
    cells[[length(cells) + 1]] <- list(a = i, b = j, n = length(x), mean = m[i, j], sd = s, se = s / sqrt(length(x)))
  }
  resid <- y - m[cbind(a, b)]
  sse <- sum(resid^2); dfe <- n - ka * kb; sst <- sum((y - mean(y))^2)
  if (sse == 0 || sse <= 1e-12 * sst) stop("the outcome does not vary within the combinations of the two factors")
  mse <- sse / dfe
  A <- effects_code(a, ka); B <- effects_code(b, kb)
  AB <- do.call(cbind, lapply(1:(ka - 1), function(i) A[, i] * B))
  eff <- lapply(list(list("a", cbind(1, B, AB), ka - 1), list("b", cbind(1, A, AB), kb - 1),
                     list("ab", cbind(1, A, B), (ka - 1) * (kb - 1))), function(e) {
    ss <- sse_of(e[[2]], y) - sse; df <- e[[3]]; f <- ss / df / mse
    lo <- ncf_lambda(f, df, dfe, 1 - tail); hi <- ncf_lambda(f, df, dfe, tail)
    list(term = e[[1]], ss = ss, df = df, ms = ss / df, f = f, p = pf(f, df, dfe, lower.tail = FALSE),
         eta2p = ss / (ss + sse), eta2p_ci_low = lo / (lo + dfe), eta2p_ci_high = hi / (hi + dfe))
  })
  lev <- levene_k(unlist(xs, recursive = FALSE)); sw <- shapiro_or_na(resid)
  out <- list(n = n, missing = n_all - n, balanced = all(ns == ns[1, 1]), cells = cells, effects = eff,
              residual = list(ss = sse, df = dfe, ms = mse), total = list(ss = sst, df = n - 1), r2 = 1 - sse / sst,
              levene_f = lev$f, levene_df1 = lev$df1, levene_df2 = lev$df2, levene_p = lev$p,
              shapiro_w = sw$w, shapiro_p = sw$p)
  tq <- qt(0.5 + level / 2, dfe)
  for (key in c("a", "b")) {
    means <- if (key == "a") rowMeans(m) else colMeans(m)
    inv <- if (key == "a") rowSums(1 / ns) / kb^2 else colSums(1 / ns) / ka^2
    k <- length(means); se <- sqrt(mse * inv)
    out[[paste0("emm_", key)]] <- lapply(1:k, function(i)
      list(code = i, mean = means[i], se = se[i], ci_low = means[i] - tq * se[i], ci_high = means[i] + tq * se[i]))
    qc <- qtukey_precise(level, k, dfe); pairs <- list()
    for (i in 1:(k - 1)) for (j in (i + 1):k) {
      dd <- means[j] - means[i]; sd_ <- sqrt(mse * (inv[i] + inv[j])); h <- qc * sd_ / sqrt(2)
      pairs[[length(pairs) + 1]] <- list(g1 = i, g2 = j, diff = dd, se = sd_,
        p_adj = ptukey_sf(abs(dd) / sd_ * sqrt(2), k, dfe), ci_low = dd - h, ci_high = dd + h)
    }
    out[[paste0("pairs_", key)]] <- pairs
  }
  simple <- list()
  for (key in c("a", "b")) {                          # rows of M: the levels of the other factor
    M <- if (key == "a") t(m) else m; N <- if (key == "a") t(ns) else ns
    f <- vapply(seq_len(nrow(M)), function(j) {
      g <- sum(N[j, ] * M[j, ]) / sum(N[j, ]); sum(N[j, ] * (M[j, ] - g)^2) / (ncol(M) - 1) / mse }, 1)
    p <- pf(f, ncol(M) - 1, dfe, lower.tail = FALSE); adj <- stats::p.adjust(p, "holm")
    for (j in seq_along(f)) simple[[length(simple) + 1]] <-
      list(factor = key, at = j, f = f[j], df1 = ncol(M) - 1, df2 = dfe, p = p[j], p_adj = adj[j])
  }
  out$simple <- simple
  out
}

analysis_anova_rm <- function(data, options, roles) {
  level <- opt_level(options); names <- unlist(roles$measures)
  d <- as.matrix(data[stats::complete.cases(data[, names, drop = FALSE]), names, drop = FALSE])
  n <- nrow(d); k <- ncol(d)
  if (n < 2 || n <= k - 1) stop("too few cases with all measurements; there must be at least as many cases as measurements")
  grand <- mean(d); cm <- colMeans(d); rm <- rowMeans(d)
  ssm <- n * sum((cm - grand)^2); sss <- k * sum((rm - grand)^2)
  R <- sweep(d - rm, 2, cm) + grand
  sse <- sum(R^2)
  if (sse <= 1e-14 * max(sum((d - grand)^2), 1e-300))
    stop("all cases change in exactly the same way; the error cannot be estimated")
  q <- qt(0.5 + level / 2, n - 1)
  measures <- lapply(1:k, function(i) {
    x <- d[, i]; se <- sd(x) / sqrt(n); sw <- shapiro_or_na(unname(R[, i]))
    list(name = names[i], mean = mean(x), sd = sd(x), se = se, ci_low = mean(x) - q * se, ci_high = mean(x) + q * se,
         shapiro_w = sw$w, shapiro_p = sw$p)
  })
  p_ <- k - 1; df1 <- k - 1; df2 <- (k - 1) * (n - 1)
  f <- (ssm / df1) / (sse / df2)
  H <- t(vapply(1:p_, function(i) c(rep(1 / sqrt(i * (i + 1)), i), -i / sqrt(i * (i + 1)), rep(0, k - i - 1)), numeric(k)))
  S <- H %*% stats::cov(d) %*% t(H)                   # covariance of orthonormal (Helmert) contrasts
  gg <- min(1, sum(diag(S))^2 / (p_ * sum(S^2)))
  den <- p_ * (n - 1 - p_ * gg)
  hf <- max(gg, if (den > 0) min(1, (n * p_ * gg - 2) / den) else 1)
  up <- function(e) pf(f, e * df1, e * df2, lower.tail = FALSE)
  out <- list(n = n, k = k, missing = nrow(data) - n, measures = measures,
              effect = list(ss = ssm, df1 = df1, ms = ssm / df1, f = f, df2 = df2, p = up(1),
                            gg = gg, gg_df1 = gg * df1, gg_df2 = gg * df2, gg_p = up(gg),
                            hf = hf, hf_df1 = hf * df1, hf_df2 = hf * df2, hf_p = up(hf),
                            eta2p = ssm / (ssm + sse), eta2g = ssm / (ssm + sss + sse)),
              residual = list(ss = sse, df = df2, ms = sse / df2), subjects = list(ss = sss, df = n - 1))
  if (k > 2) {
    W <- exp(as.numeric(determinant(S)$modulus) - p_ * log(sum(diag(S)) / p_))
    nu <- n - 1; df <- p_ * (p_ + 1) / 2 - 1
    rho <- 1 - (2 * p_^2 + p_ + 2) / (6 * p_ * nu)
    w2 <- (p_ + 2) * (p_ - 1) * (p_ - 2) * (2 * p_^3 + 6 * p_^2 + 3 * p_ + 2) / (288 * (nu * p_ * rho)^2)
    z <- -nu * rho * log(W)
    p1 <- pchisq(z, df, lower.tail = FALSE); p2 <- pchisq(z, df + 4, lower.tail = FALSE)
    out$mauchly <- list(w = W, chi2 = z, df = df, p = min(1, max(0, p1 + w2 * (p2 - p1))))
  }
  pairs <- list()
  for (i in 1:(k - 1)) for (j in (i + 1):k) {
    x <- d[, j] - d[, i]; s <- sd(x); m <- mean(x); se <- s / sqrt(n); t <- if (s == 0) NA else m / se
    pairs[[length(pairs) + 1]] <- list(m1 = i, m2 = j, diff = m, se = se, t = t, df = n - 1,
      p = 2 * pt(abs(t), n - 1, lower.tail = FALSE), dz = if (s == 0) NA else m / s, ci_low = m - q * se, ci_high = m + q * se)
  }
  adj <- stats::p.adjust(vapply(pairs, function(r) as.numeric(r$p), 1), "holm")
  out$pairs <- lapply(seq_along(pairs), function(i) c(pairs[[i]], list(p_adj = adj[i])))
  out
}

# ---------------------------------------------------------------- overview of missing values
analysis_missing_overview <- function(data, options, roles) {
  names <- unlist(roles$variables)
  M <- is.na(as.matrix(data[, names, drop = FALSE])); n <- nrow(M); k <- ncol(M)
  per <- rowSums(M)
  key <- if (n) apply(M, 1, function(r) paste(as.integer(r), collapse = "")) else character(0)
  tab <- table(key); o <- order(-as.integer(tab), base::names(tab), method = "radix")
  list(n = n, k = k,
       variables = lapply(1:k, function(i) list(name = names[i], missing = sum(M[, i]), share = if (n) mean(M[, i]) else 0)),
       complete = sum(per == 0), empty = sum(per == k), cells_missing = sum(M),
       cases = lapply(sort(unique(per)), function(c) list(missing = c, n = sum(per == c))),
       n_patterns = length(tab),
       patterns = lapply(utils::head(o, 15), function(i) list(pattern = base::names(tab)[i], n = as.integer(tab[i]))))
}

# ---------------------------------------------------------------- mediation and moderation
sample_counts <- function(n, sets, seed) {
  # how often each case is in each bootstrap sample (n x sets); every sample has its own stream of MRG32k3a
  m1 <- 4294967087; m2 <- 4294944443
  advance <- function(s) {
    p1 <- (1403580 * s[[2]] - 810728 * s[[1]]) %% m1
    p2 <- (527612 * s[[6]] - 1370589 * s[[4]]) %% m2
    list(s = list(s[[2]], s[[3]], p1, s[[5]], s[[6]], p2), u = (p1 - p2) %% m1)
  }
  s <- as.list(rep(seed, 6)); u <- numeric(sets * 6)
  for (i in seq_along(u)) { r <- advance(s); s <- r$s; u[i] <- 1 + r$u %% (m2 - 1) }
  u <- matrix(u, sets, 6, byrow = TRUE)
  s <- lapply(1:6, function(j) u[, j])
  W <- matrix(0, n, sets); at <- cbind(0, seq_len(sets))
  for (i in seq_len(n)) {
    r <- advance(s); s <- r$s
    at[, 1] <- floor(ifelse(r$u == 0, m1, r$u) / (m1 + 1) * n) + 1
    W[at] <- W[at] + 1
  }
  W
}

ols <- function(y, X, names, level) {
  n <- length(y); p <- ncol(X)
  if (n <= p) stop(sprintf("only %d complete cases for %d predictors; at least %d are needed", n, p - 1, p + 1))
  if (qr(X)$rank < p) stop("the predictors are perfectly collinear (one is a combination of the others)")
  sst <- sum((y - mean(y))^2)
  if (sst == 0) stop("the outcome has the same value for every case")
  fit <- stats::lm.fit(X, y); b <- unname(fit$coefficients); e <- unname(fit$residuals)
  V <- chol2inv(qr.R(fit$qr))[order(fit$qr$pivot), order(fit$qr$pivot)]
  df <- n - p; mse <- sum(e^2) / df; r2 <- 1 - sum(e^2) / sst
  se <- sqrt(diag(V) * mse); q <- qt(0.5 + level / 2, df)
  f <- r2 / (p - 1) / ((1 - r2) / df)
  list(b = b, V = V * mse, df = df, e = e,
       model = list(r2 = r2, adj_r2 = 1 - (1 - r2) * (n - 1) / df, f = f, df1 = p - 1, df2 = df,
                    p = pf(f, p - 1, df, lower.tail = FALSE),
                    coefficients = lapply(seq_len(p), function(j) list(term = names[j], b = b[j], se = se[j], t = b[j] / se[j],
                      p = 2 * pt(abs(b[j] / se[j]), df, lower.tail = FALSE), ci_low = b[j] - q * se[j],
                      ci_high = b[j] + q * se[j]))))
}

analysis_mediation <- function(data, options, roles) {
  level <- opt_level(options)
  sets <- if (is.null(options$samples)) 5000 else as.integer(options$samples)
  seed <- if (is.null(options$seed)) 12345 else as.numeric(options$seed)
  y <- unlist(roles$outcome); x <- unlist(roles$predictor); m <- unlist(roles$mediator); cov <- unlist(roles$covariates)
  use <- c(y, x, m, cov)
  d <- as.matrix(data[stats::complete.cases(data[, use]), use]); dimnames(d) <- NULL
  n <- nrow(d); Y <- d[, 1]; X <- d[, 2]; M <- d[, 3]; C <- d[, -(1:3), drop = FALSE]
  a <- ols(M, cbind(1, X, C), c("(Intercept)", x, cov), level)
  b <- ols(Y, cbind(1, X, M, C), c("(Intercept)", x, m, cov), level)
  t <- ols(Y, cbind(1, X, C), c("(Intercept)", x, cov), level)
  ab <- a$b[2] * b$b[3]
  Z <- cbind(1, X, C, M, Y); q <- ncol(Z); r <- q - 2
  iu <- which(upper.tri(diag(q), diag = TRUE), arr.ind = TRUE)
  P <- Z[, iu[, 1]] * Z[, iu[, 2]]
  T <- crossprod(P, sample_counts(n, sets, seed))     # sums of products of every sample
  est <- vapply(seq_len(sets), function(i) {
    S <- matrix(0, q, q); S[iu] <- T[, i]; S[iu[, 2:1]] <- T[, i]
    F <- S[1:(r + 1), 1:(r + 1)]; sc <- sqrt(diag(F))
    if (any(sc == 0) || det(F / tcrossprod(sc)) < 1e-12) return(NA_real_)
    solve(S[1:r, 1:r], S[1:r, r + 1], tol = 0)[2] * solve(F, S[1:(r + 1), q], tol = 0)[r + 1]
  }, 1)
  good <- est[is.finite(est)]
  if (length(good) < 0.9 * sets)
    stop("too many bootstrap samples cannot be computed; there are too few cases or a category is too rare")
  tail <- (1 - level) / 2; sw <- shapiro_or_na(b$e)
  list(n = n, excluded = nrow(data) - n, model_m = a$model, model_y = b$model, model_total = t$model,
       indirect = list(effect = ab, se = sd(good), ci_low = quantile(good, tail, names = FALSE),
                       ci_high = quantile(good, 1 - tail, names = FALSE), standardized = ab * sd(X) / sd(Y),
                       samples = length(good), failed = sets - length(good)),
       diagnostics = list(shapiro_w = sw$w, shapiro_p = sw$p))
}

analysis_moderation <- function(data, options, roles) {
  level <- opt_level(options)
  y <- unlist(roles$outcome); x <- unlist(roles$predictor); w <- unlist(roles$moderator); cov <- unlist(roles$covariates)
  use <- c(y, x, w, cov)
  d <- as.matrix(data[stats::complete.cases(data[, use]), use]); dimnames(d) <- NULL
  n <- nrow(d)
  if (n == 0) stop("no case has a value for all variables")
  Y <- d[, 1]; X <- d[, 2]; V <- d[, 3]; C <- d[, -(1:3), drop = FALSE]
  bx <- all(X %in% 0:1); bw <- all(V %in% 0:1)        # two categories: 0 and 1, not centred
  mx <- if (bx) 0 else mean(X); mw <- if (bw) 0 else mean(V)
  xc <- X - mx; wc <- V - mw
  D <- cbind(1, xc, wc, xc * wc, C)
  full <- ols(Y, D, c("(Intercept)", x, w, "interaction", cov), level)
  small <- ols(Y, cbind(1, xc, wc, C), c("(Intercept)", x, w, cov), level)
  b <- full$b; cb <- full$V; q <- qt(0.5 + level / 2, full$df); sw <- sd(V)
  slopes <- lapply(if (bw) c(0, 1) else c(-sw, 0, sw), function(v) {
    s <- b[2] + b[4] * v; se <- sqrt(cb[2, 2] + 2 * v * cb[2, 4] + v^2 * cb[4, 4])
    list(at = v + mw, b = s, se = se, t = s / se, p = 2 * pt(abs(s / se), full$df, lower.tail = FALSE),
         ci_low = s - q * se, ci_high = s + q * se)
  })
  out <- list(n = n, excluded = nrow(data) - n, binary_x = bx, binary_w = bw, mean_x = mx, mean_w = mw, sd_x = sd(X), sd_w = sw, min_w = min(V),
              max_w = max(V), model = full$model, r2_change = full$model$r2 - small$model$r2,
              f_change = b[4]^2 / cb[4, 4], slopes = slopes, jn = list(), jn_share = NA)
  if (!bw) {                                          # Johnson-Neyman: where the slope is just significant
    A <- b[4]^2 - q^2 * cb[4, 4]; B <- 2 * (b[2] * b[4] - q^2 * cb[2, 4]); D0 <- b[2]^2 - q^2 * cb[2, 2]
    disc <- B^2 - 4 * A * D0
    if (disc > 0 && A != 0) {
      t <- -0.5 * (B + (if (B >= 0) 1 else -1) * sqrt(disc))
      roots <- sort(if (t != 0) c(t / A, D0 / t) else 0) + mw
      out$jn <- as.list(roots[roots >= min(V) & roots <= max(V)])
    }
    se <- sqrt(cb[2, 2] + 2 * wc * cb[2, 4] + wc^2 * cb[4, 4])
    out$jn_share <- mean(abs((b[2] + b[4] * wc) / se) > q)
  }
  sh <- shapiro_or_na(full$e); e2 <- full$e^2
  lm <- n * (1 - sse_of(D, e2) / sum((e2 - mean(e2))^2))
  out$diagnostics <- list(shapiro_w = sh$w, shapiro_p = sh$p, bp_lm = lm, bp_df = ncol(D) - 1,
                          bp_p = pchisq(lm, ncol(D) - 1, lower.tail = FALSE))
  out
}
