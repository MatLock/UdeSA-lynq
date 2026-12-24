package com.lynq.iam.service;

import com.lynq.iam.aspect.AuditLog;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.redis.core.RedisTemplate;
import org.springframework.stereotype.Service;

import java.time.Duration;

@Service
public class RedisService {

  private static final String REFRESH_KEY_PREFIX = "refresh:";
  private static final String REVOKED_ACCESS_KEY_PREFIX = "revoked-access:";

  private final RedisTemplate<String, String> redisTemplate;
  private final long refreshTokenExpirationDays;

  public RedisService(
      RedisTemplate<String, String> redisTemplate,
      @Value("${lynq.security.jwt.refresh-token-expiration-days}") long refreshTokenExpirationDays) {
    this.redisTemplate = redisTemplate;
    this.refreshTokenExpirationDays = refreshTokenExpirationDays;
  }


  @AuditLog
  public void saveRefreshTokenForUser(String userId, String refreshToken) {
    redisTemplate.opsForValue().set(
        REFRESH_KEY_PREFIX + refreshToken,
        userId,
        Duration.ofDays(refreshTokenExpirationDays)
    );
  }

  public String findUserIdByRefreshToken(String refreshToken) {
    return redisTemplate.opsForValue().get(REFRESH_KEY_PREFIX + refreshToken);
  }

  @AuditLog
  public void deleteRefreshToken(String refreshToken) {
    redisTemplate.delete(REFRESH_KEY_PREFIX + refreshToken);
  }

  // Kept only until the token would have expired anyway, so the list cleans itself.
  @AuditLog
  public void revokeAccessToken(String tokenId, Duration remainingLifetime) {
    redisTemplate.opsForValue().set(REVOKED_ACCESS_KEY_PREFIX + tokenId, "", remainingLifetime);
  }

  public boolean isAccessTokenRevoked(String tokenId) {
    return Boolean.TRUE.equals(redisTemplate.hasKey(REVOKED_ACCESS_KEY_PREFIX + tokenId));
  }
}
