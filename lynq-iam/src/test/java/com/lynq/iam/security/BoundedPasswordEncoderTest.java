package com.lynq.iam.security;

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.is;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.springframework.security.crypto.password.PasswordEncoder;

class BoundedPasswordEncoderTest {

  private static final int MAX_CONCURRENT_HASHES = 2;
  private static final int CALLERS = 6;

  @Test
  void neverRunsMoreHashesAtOnceThanTheCap() throws Exception {
    AtomicInteger running = new AtomicInteger();
    AtomicInteger finished = new AtomicInteger();
    AtomicInteger peak = new AtomicInteger();
    CountDownLatch capReached = new CountDownLatch(MAX_CONCURRENT_HASHES);
    PasswordEncoder encoder = new BoundedPasswordEncoder(new StubEncoder(() -> {
      peak.accumulateAndGet(running.incrementAndGet(), Math::max);
      capReached.countDown();
      await(capReached);
      running.decrementAndGet();
      finished.incrementAndGet();
    }), MAX_CONCURRENT_HASHES);

    try (ExecutorService callers = Executors.newFixedThreadPool(CALLERS)) {
      for (int i = 0; i < CALLERS; i++) {
        callers.submit(() -> encoder.matches("raw", "hash"));
      }
    }

    assertThat(finished.get(), is(CALLERS));
    assertThat(peak.get(), is(MAX_CONCURRENT_HASHES));
  }

  @Test
  void releasesThePermitWhenHashingFails() {
    PasswordEncoder encoder = new BoundedPasswordEncoder(new StubEncoder(() -> {
      throw new IllegalStateException("boom");
    }), 1);

    assertThrows(IllegalStateException.class, () -> encoder.encode("raw"));
    assertThrows(IllegalStateException.class, () -> encoder.encode("raw"));
  }

  private static void await(CountDownLatch latch) {
    try {
      latch.await(5, TimeUnit.SECONDS);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
    }
  }

  private record StubEncoder(Runnable hashing) implements PasswordEncoder {

    @Override
    public String encode(CharSequence rawPassword) {
      hashing.run();
      return "hash";
    }

    @Override
    public boolean matches(CharSequence rawPassword, String encodedPassword) {
      hashing.run();
      return true;
    }
  }
}
