package com.lynq.iam.service;

import com.lynq.iam.aspect.AuditLog;
import com.lynq.iam.model.Role;
import com.lynq.iam.model.UserEntity;
import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import io.jsonwebtoken.security.MacAlgorithm;
import lombok.extern.log4j.Log4j2;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Date;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import javax.crypto.SecretKey;

@Service
@Log4j2
@SuppressWarnings("java:S2143")
public class JWTService {

  /**
   * The only algorithm accepted. Left to itself, jjwt picks one by the length of the secret when
   * signing and takes whichever HMAC the token's header names when verifying.
   */
  private static final MacAlgorithm ALGORITHM = Jwts.SIG.HS256;

  private static final String USERNAME_CLAIM = "username";
  private static final String EMAIL_CLAIM = "email";
  private static final String ROLES_CLAIM = "roles";

  private final String secret;
  private final long accessTokenExpirationMinutes;
  private final RedisService redisService;

  public JWTService(
      @Value("${lynq.security.jwt.secret}") String secret,
      @Value("${lynq.security.jwt.access-token-expiration-minutes}") long accessTokenExpirationMinutes,
      RedisService redisService) {
    this.secret = secret;
    this.accessTokenExpirationMinutes = accessTokenExpirationMinutes;
    this.redisService = redisService;
  }

  private SecretKey getSigningKey() {
    return Keys.hmacShaKeyFor(secret.getBytes(StandardCharsets.UTF_8));
  }


  @AuditLog
  public String generateAccessToken(UserEntity user) {
    Instant now = Instant.now();
    return Jwts.builder()
      .id(UUID.randomUUID().toString())
      .subject(user.getId())
      .claim(USERNAME_CLAIM, user.getUsername())
      .claim(EMAIL_CLAIM, user.getEmail())
      .claim(ROLES_CLAIM, roleNames(user.getRoles()))
      .issuedAt(Date.from(now))
      .expiration(Date.from(now.plus(accessTokenExpirationMinutes, ChronoUnit.MINUTES)))
      .signWith(getSigningKey(), ALGORITHM)
      .compact();
  }

  @AuditLog
  public String extractUserId(String token) {
    return parseClaims(token).getSubject();
  }

  @AuditLog
  public String extractUsername(String token) {
    return parseClaims(token).get(USERNAME_CLAIM, String.class);
  }

  @AuditLog
  public String extractEmail(String token) {
    return parseClaims(token).get(EMAIL_CLAIM, String.class);
  }

  @AuditLog
  @SuppressWarnings("unchecked")
  public List<String> extractRoles(String token) {
    Object roles = parseClaims(token).get(ROLES_CLAIM);
    return roles instanceof List<?> ? List.copyOf((List<String>) roles) : List.of();
  }

  private static List<String> roleNames(Set<Role> roles) {
    return roles == null ? List.of() : roles.stream()
        .map(Role::name)
        .sorted()
        .toList();
  }

  @AuditLog
  public boolean isAccessTokenValid(String token) {
    Claims claims;
    try {
      claims = parseClaims(token);
    } catch (Exception e) {
      log.error("message= Access token validation failed", e);
      return false;
    }
    // Outside the try on purpose: if Redis is down the request fails, instead of
    // every valid token being reported as invalid and every user logged out.
    return !redisService.isAccessTokenRevoked(claims.getId())
        && !redisService.isIssuedBeforeRevocation(claims.getSubject(), claims.getIssuedAt().toInstant());
  }

  /** Rejects the token from now on. An expired or malformed one is already rejected. */
  @AuditLog
  public void revokeAccessToken(String accessToken) {
    Claims claims;
    try {
      claims = parseClaims(accessToken);
    } catch (JwtException | IllegalArgumentException e) {
      log.info("message= Access token already unusable, nothing to revoke");
      return;
    }
    Duration remainingLifetime = Duration.between(Instant.now(), claims.getExpiration().toInstant());
    if (remainingLifetime.isPositive()) {
      redisService.revokeAccessToken(claims.getId(), remainingLifetime);
    }
  }

  /** Rejects every access token the user holds right now. The ones issued afterwards are valid. */
  @AuditLog
  public void revokeAccessTokensOfUser(String userId) {
    redisService.revokeAccessTokensIssuedBefore(userId, Instant.now(),
        Duration.ofMinutes(accessTokenExpirationMinutes));
  }

  private Claims parseClaims(String token) {
    return Jwts.parser()
        .verifyWith(getSigningKey())
        .sig().clear().add(ALGORITHM).and()
        .build()
        .parseSignedClaims(token)
        .getPayload();
  }

}
