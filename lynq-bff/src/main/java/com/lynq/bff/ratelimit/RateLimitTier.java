package com.lynq.bff.ratelimit;

public enum RateLimitTier {
  LIGHT,
  STANDARD,
  HEAVY,
  /** Counted by client address, because there is no user yet. */
  LOGIN
}
