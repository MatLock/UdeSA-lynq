package com.lynq.iam.security;

import java.util.concurrent.Semaphore;
import java.util.function.Supplier;
import org.springframework.security.crypto.password.PasswordEncoder;

/**
 * Caps how many hashes are computed at once. Every Argon2id hash holds several
 * megabytes of heap while it runs, so without a cap a burst of logins could
 * exhaust the memory of the pod. Requests over the cap wait for their turn.
 */
public class BoundedPasswordEncoder implements PasswordEncoder {

  private final PasswordEncoder delegate;
  private final Semaphore permits;

  public BoundedPasswordEncoder(PasswordEncoder delegate, int maxConcurrentHashes) {
    this.delegate = delegate;
    this.permits = new Semaphore(maxConcurrentHashes, true);
  }

  @Override
  public String encode(CharSequence rawPassword) {
    return withPermit(() -> delegate.encode(rawPassword));
  }

  @Override
  public boolean matches(CharSequence rawPassword, String encodedPassword) {
    return withPermit(() -> delegate.matches(rawPassword, encodedPassword));
  }

  @Override
  public boolean upgradeEncoding(String encodedPassword) {
    return delegate.upgradeEncoding(encodedPassword);
  }

  private <T> T withPermit(Supplier<T> hashing) {
    permits.acquireUninterruptibly();
    try {
      return hashing.get();
    } finally {
      permits.release();
    }
  }
}
