package com.lynq.iam.service;

import com.lynq.iam.model.Role;
import com.lynq.iam.model.UserEntity;
import com.lynq.iam.service.JWTService;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Base64;
import java.util.List;
import java.util.Set;

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.contains;
import static org.hamcrest.Matchers.empty;
import static org.hamcrest.Matchers.is;
import static org.hamcrest.Matchers.not;
import static org.hamcrest.Matchers.notNullValue;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class JWTServiceTest {

  private static final String SECRET = "this-is-a-very-secret-key-for-hmac-sha256-tests";
  private static final String DIFFERENT_SECRET = "a-completely-different-secret-key-for-tampering";
  private static final long ACCESS_TOKEN_EXPIRATION_MINUTES = 15L;
  private static final String SAMPLE_USER_ID = "550e8400-e29b-41d4-a716-446655440000";
  private static final String SAMPLE_USERNAME = "johndoe";
  private static final String SAMPLE_EMAIL = "johndoe@example.com";
  private static final Set<Role> SAMPLE_ROLES = Set.of(Role.R_CANDIDATE);
  private static final String OTHER_USER_ID = "11111111-1111-1111-1111-111111111111";
  private static final String OTHER_USERNAME = "janedoe";
  private static final String OTHER_EMAIL = "janedoe@example.com";
  private static final String MALFORMED_TOKEN = "not.a.valid.token";
  private static final boolean EXPECTED_VALID = true;
  private static final boolean EXPECTED_INVALID = false;

  @Mock
  private RedisService redisService;

  private JWTService jwtService;
  private UserEntity user;

  @BeforeEach
  void setUp() {
    jwtService = new JWTService(SECRET, ACCESS_TOKEN_EXPIRATION_MINUTES, redisService);
    user = UserEntity.builder()
        .id(SAMPLE_USER_ID)
        .username(SAMPLE_USERNAME)
        .email(SAMPLE_EMAIL)
        .roles(SAMPLE_ROLES)
        .build();
  }

  @Test
  void generateAccessTokenReturnsNonNullNonBlankToken() {
    String token = jwtService.generateAccessToken(user);

    assertThat(token, is(notNullValue()));
    assertThat(token.isBlank(), is(false));
  }

  @Test
  void generateAccessTokenSignsWithHs256WhateverTheLengthOfTheSecret() {
    JWTService longSecretService = new JWTService(SECRET + SECRET, ACCESS_TOKEN_EXPIRATION_MINUTES, redisService);

    String header = longSecretService.generateAccessToken(user).split("\\.")[0];

    assertThat(new String(Base64.getUrlDecoder().decode(header), StandardCharsets.UTF_8),
        is("{\"alg\":\"HS256\"}"));
  }

  @Test
  void isAccessTokenValidRejectsAnotherAlgorithmEvenWithTheRightSecret() {
    String longSecret = SECRET + SECRET;
    String token = Jwts.builder().id("id").subject(SAMPLE_USER_ID)
        .signWith(Keys.hmacShaKeyFor(longSecret.getBytes(StandardCharsets.UTF_8)), Jwts.SIG.HS512)
        .compact();

    assertThat(new JWTService(longSecret, ACCESS_TOKEN_EXPIRATION_MINUTES, redisService).isAccessTokenValid(token),
        is(EXPECTED_INVALID));
  }

  @Test
  void isAccessTokenValidRejectsAnUnsignedToken() {
    String token = Jwts.builder().id("id").subject(SAMPLE_USER_ID).compact();

    assertThat(jwtService.isAccessTokenValid(token), is(EXPECTED_INVALID));
  }

  @Test
  void generateAccessTokenProducesTokenFromWhichSubjectMatchesUserId() {
    String token = jwtService.generateAccessToken(user);

    assertThat(jwtService.extractUserId(token), is(SAMPLE_USER_ID));
  }

  @Test
  void generateAccessTokenProducesTokenFromWhichUsernameClaimMatchesUser() {
    String token = jwtService.generateAccessToken(user);

    assertThat(jwtService.extractUsername(token), is(SAMPLE_USERNAME));
  }

  @Test
  void generateAccessTokenProducesTokenFromWhichEmailClaimMatchesUser() {
    String token = jwtService.generateAccessToken(user);

    assertThat(jwtService.extractEmail(token), is(SAMPLE_EMAIL));
  }

  @Test
  void generateAccessTokenProducesTokenFromWhichRolesClaimMatchesUser() {
    String token = jwtService.generateAccessToken(user);

    assertThat(jwtService.extractRoles(token), contains(Role.R_CANDIDATE.name()));
  }

  @Test
  void generateAccessTokenProducesTokenWithEveryRoleOfTheUser() {
    UserEntity multiRoleUser = UserEntity.builder()
        .id(SAMPLE_USER_ID)
        .username(SAMPLE_USERNAME)
        .email(SAMPLE_EMAIL)
        .roles(Set.of(Role.R_CANDIDATE, Role.R_COMPANY))
        .build();

    String token = jwtService.generateAccessToken(multiRoleUser);

    assertThat(jwtService.extractRoles(token),
        is(List.of(Role.R_CANDIDATE.name(), Role.R_COMPANY.name())));
  }

  @Test
  void extractRolesReturnsEmptyListForTokenMintedWithoutRoles() {
    UserEntity roleLessUser = UserEntity.builder()
        .id(SAMPLE_USER_ID)
        .username(SAMPLE_USERNAME)
        .email(SAMPLE_EMAIL)
        .roles(Set.of())
        .build();

    String token = jwtService.generateAccessToken(roleLessUser);

    assertThat(jwtService.extractRoles(token), is(empty()));
  }

  @Test
  void generateAccessTokenProducesDifferentTokensForDifferentUsers() {
    UserEntity otherUser = UserEntity.builder()
        .id(OTHER_USER_ID)
        .username(OTHER_USERNAME)
        .email(OTHER_EMAIL)
        .roles(SAMPLE_ROLES)
        .build();

    String firstToken = jwtService.generateAccessToken(user);
    String secondToken = jwtService.generateAccessToken(otherUser);

    assertThat(firstToken, is(not(secondToken)));
  }

  @Test
  void isAccessTokenValidReturnsTrueForFreshlyGeneratedToken() {
    String token = jwtService.generateAccessToken(user);

    assertThat(jwtService.isAccessTokenValid(token), is(EXPECTED_VALID));
  }

  @Test
  void isAccessTokenValidReturnsFalseForMalformedToken() {
    assertThat(jwtService.isAccessTokenValid(MALFORMED_TOKEN), is(EXPECTED_INVALID));
  }

  @Test
  void isAccessTokenValidReturnsFalseForTokenSignedWithDifferentSecret() {
    JWTService otherService = new JWTService(DIFFERENT_SECRET, ACCESS_TOKEN_EXPIRATION_MINUTES, redisService);
    String foreignToken = otherService.generateAccessToken(user);

    assertThat(jwtService.isAccessTokenValid(foreignToken), is(EXPECTED_INVALID));
  }

  @Test
  void isAccessTokenValidReturnsFalseWhenTokenIsRevoked() {
    String token = jwtService.generateAccessToken(user);
    when(redisService.isAccessTokenRevoked(anyString())).thenReturn(true);

    assertThat(jwtService.isAccessTokenValid(token), is(EXPECTED_INVALID));
  }

  @Test
  void isAccessTokenValidFailsInsteadOfRejectingTheTokenWhenRedisIsDown() {
    String token = jwtService.generateAccessToken(user);
    when(redisService.isAccessTokenRevoked(anyString())).thenThrow(new IllegalStateException("redis down"));

    assertThrows(IllegalStateException.class, () -> jwtService.isAccessTokenValid(token));
  }

  @Test
  void revokeAccessTokenStoresItsIdForNoLongerThanItsLifetime() {
    ArgumentCaptor<Duration> lifetime = ArgumentCaptor.forClass(Duration.class);

    jwtService.revokeAccessToken(jwtService.generateAccessToken(user));

    verify(redisService).revokeAccessToken(any(), lifetime.capture());
    assertThat(lifetime.getValue().isPositive(), is(true));
    assertThat(lifetime.getValue().compareTo(Duration.ofMinutes(ACCESS_TOKEN_EXPIRATION_MINUTES)) <= 0, is(true));
  }

  @Test
  void revokeAccessTokenIgnoresMalformedAndExpiredTokens() {
    String expired = new JWTService(SECRET, -1, redisService).generateAccessToken(user);

    jwtService.revokeAccessToken(MALFORMED_TOKEN);
    jwtService.revokeAccessToken(expired);

    verifyNoInteractions(redisService);
  }
}
