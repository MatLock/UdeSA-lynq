package com.lynq.iam.service;

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.is;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.lynq.iam.exceptions.TooManyLoginAttemptsException;
import java.time.Duration;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.data.redis.core.RedisTemplate;
import org.springframework.data.redis.core.ValueOperations;

@ExtendWith(MockitoExtension.class)
class LoginAttemptServiceTest {

  private static final String USER_ID = "550e8400-e29b-41d4-a716-446655440000";
  private static final String KEY = "login-attempts:" + USER_ID;

  @Mock
  private RedisTemplate<String, String> redisTemplate;

  @Mock
  private ValueOperations<String, String> valueOperations;

  private LoginAttemptService loginAttemptService;

  @BeforeEach
  void setUp() {
    loginAttemptService = new LoginAttemptService(redisTemplate, 5, 15);
  }

  @Test
  void allowsTheLastAttemptAndStartsTheLockPeriod() {
    when(redisTemplate.opsForValue()).thenReturn(valueOperations);
    when(valueOperations.increment(KEY)).thenReturn(5L);

    loginAttemptService.registerAttempt(USER_ID);

    verify(redisTemplate).expire(KEY, Duration.ofMinutes(15));
  }

  @Test
  void rejectsFurtherAttemptsWithoutExtendingTheLock() {
    when(redisTemplate.opsForValue()).thenReturn(valueOperations);
    when(valueOperations.increment(KEY)).thenReturn(6L);
    when(redisTemplate.getExpire(KEY)).thenReturn(600L);

    TooManyLoginAttemptsException thrown = assertThrows(TooManyLoginAttemptsException.class,
        () -> loginAttemptService.registerAttempt(USER_ID));

    assertThat(thrown.getRetryAfterSeconds(), is(600L));
    verify(redisTemplate, never()).expire(anyString(), any(Duration.class));
  }

  @Test
  void clearAttemptsDeletesTheCount() {
    loginAttemptService.clearAttempts(USER_ID);

    verify(redisTemplate).delete(KEY);
  }
}
