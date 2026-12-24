package com.lynq.iam.service;

import com.lynq.iam.aspect.AuditLog;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.redis.core.Cursor;
import org.springframework.data.redis.core.RedisTemplate;
import org.springframework.data.redis.core.ScanOptions;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

@Service
public class RedisService {

  private static final String REFRESH_KEY_PREFIX = "refresh:";
  private static final String REVOKED_ACCESS_KEY_PREFIX = "revoked-access:";
  private static final String ACCESS_VALID_FROM_KEY_PREFIX = "access-valid-from:";
  private static final int SCAN_BATCH_SIZE = 500;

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

  /**
   * Refresh tokens are not indexed by user, so this walks all of them. It only runs on a password
   * change, and SCAN does not block Redis.
   */
  @AuditLog
  public void deleteRefreshTokensOfUser(String userId) {
    ScanOptions options = ScanOptions.scanOptions()
        .match(REFRESH_KEY_PREFIX + "*").count(SCAN_BATCH_SIZE).build();
    List<String> batch = new ArrayList<>(SCAN_BATCH_SIZE);
    try (Cursor<String> keys = redisTemplate.scan(options)) {
      while (keys.hasNext()) {
        batch.add(keys.next());
        if (batch.size() == SCAN_BATCH_SIZE || !keys.hasNext()) {
          deleteKeysHoldingUser(batch, userId);
          batch.clear();
        }
      }
    }
  }

  private void deleteKeysHoldingUser(List<String> keys, String userId) {
    List<String> owners = redisTemplate.opsForValue().multiGet(keys);
    List<String> owned = new ArrayList<>();
    for (int i = 0; i < keys.size(); i++) {
      if (userId.equals(owners.get(i))) {
        owned.add(keys.get(i));
      }
    }
    if (!owned.isEmpty()) {
      redisTemplate.delete(owned);
    }
  }

  /** Has to be kept for as long as an access token lives: older ones have expired by then. */
  @AuditLog
  public void revokeAccessTokensIssuedBefore(String userId, Instant validFrom, Duration tokenLifetime) {
    redisTemplate.opsForValue().set(ACCESS_VALID_FROM_KEY_PREFIX + userId,
        String.valueOf(validFrom.getEpochSecond()), tokenLifetime);
  }

  // A JWT carries its issue time in whole seconds, so a token issued within the same second as the
  // revocation is let through.
  public boolean isIssuedBeforeRevocation(String userId, Instant issuedAt) {
    String validFrom = redisTemplate.opsForValue().get(ACCESS_VALID_FROM_KEY_PREFIX + userId);
    return validFrom != null && issuedAt.getEpochSecond() < Long.parseLong(validFrom);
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
