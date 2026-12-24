package com.lynq.iam.service;

import com.lynq.iam.exceptions.TooManyLoginAttemptsException;
import java.time.Duration;
import lombok.extern.log4j.Log4j2;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.redis.core.RedisTemplate;
import org.springframework.stereotype.Service;

/**
 * Locks an account for a while after too many failed logins in a row. The count is
 * kept by user id, so the username and the email share it.
 */
@Service
@Log4j2
public class LoginAttemptService {

  private static final String KEY_PREFIX = "login-attempts:";
  private static final String ACCOUNT_LOCKED = "Too many failed login attempts, try again in %d seconds";

  private final RedisTemplate<String, String> redisTemplate;
  private final int maxAttempts;
  private final Duration lockDuration;

  public LoginAttemptService(
      RedisTemplate<String, String> redisTemplate,
      @Value("${lynq.security.login.max-attempts}") int maxAttempts,
      @Value("${lynq.security.login.lock-minutes}") long lockMinutes) {
    this.redisTemplate = redisTemplate;
    this.maxAttempts = maxAttempts;
    this.lockDuration = Duration.ofMinutes(lockMinutes);
  }

  /**
   * Counts the attempt before the password is checked, and a successful login clears
   * the count. Counting only afterwards would let a burst of parallel requests all
   * get through before the first failure is recorded.
   */
  public void registerAttempt(String userId) {
    String key = KEY_PREFIX + userId;
    Long attempts = redisTemplate.opsForValue().increment(key);

    if (attempts != null && attempts > maxAttempts) {
      // The expiry is left alone, so insisting does not extend the lock.
      long retryAfterSeconds = Math.max(1, redisTemplate.getExpire(key));
      log.warn("message= Login rejected, account locked, userId={}, retryAfter={}", userId, retryAfterSeconds);
      throw new TooManyLoginAttemptsException(
          String.format(ACCOUNT_LOCKED, retryAfterSeconds), retryAfterSeconds);
    }
    redisTemplate.expire(key, lockDuration);
  }

  public void clearAttempts(String userId) {
    redisTemplate.delete(KEY_PREFIX + userId);
  }
}
